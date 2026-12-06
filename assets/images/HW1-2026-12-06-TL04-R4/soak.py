"""Attended HW1 CS-15 run. Usage: python3 soak.py V1 serve-TL04R4-1.log
Starts with relay off. Never retries motion. Watch the bench and console.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import signal
import statistics
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "capture-node/tools"))
from mfdig_client import Client, focus_score, parabola_peak, to_array

PI = 'pi_3bplus_01'
ROOT = 'mfdig-hw1-transfer'
SSH = ['ssh', '-oBatchMode=yes', '-oConnectTimeout=3', PI]
CENTRE = dict(x=54.5, y=95.1)
TEMP = re.compile(r'RX C:(-?\d+(?:\.\d+)?) /')
ERROR = r'out of memory|oom.kill|cannot allocate|failed to allocate|allocation (error|fail)|not enough buffers'
# /proc/meminfo reports KiB. The criterion uses decimal MB for the frame margin.
MIN_CMA = 20_000_000


def remote(cmd):
    return subprocess.check_output(SSH + [f'cd {ROOT} && {cmd}'], timeout=7, text=True)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def grid():
    for r in range(20):
        for c in (range(9,-1,-1) if r % 2 else range(10)):
            yield f'r{r:02}c{c:02}', dict(x=round(20 + 6.6*c, 1), y=40 + 5*r)


def samples(text, start, end):
    rows = []
    for line in text.splitlines():
        fields = line.split()
        t = float(fields[0])
        if start-1 <= t <= end+1:
            row = dict(pair.split('=') for pair in fields[1:])
            rows.append(dict(t=t, **{k:int(row[k]) for k in ('used','avail','cmafree','rss')}))
    require(rows and rows[0]['t'] <= start and rows[-1]['t'] >= end, 'sampler does not bracket captures')
    require(all(0 < b['t']-a['t'] < 2 for a,b in zip(rows,rows[1:])), 'memory sample gap')
    return rows


def screen(rows, tiles, errors):
    require(len(tiles)==20, 'incomplete screen')
    cma = min(r['cmafree'] for r in rows)
    full = statistics.median(t['full_s'] for t in tiles)
    step = statistics.median(t['step_s'] for t in tiles)
    return dict(cma_kib=cma, full_s=full, step_s=step, errors=errors,
                passed=cma*1024>=MIN_CMA and full<=2.6 and step<=1.2 and not errors)


class Monitor(threading.Thread):
    """Read fresh DEBUG reports independently of socket calls. Interrupt on trip."""
    def __init__(self, log):
        super().__init__(daemon=True)
        self.log = log
        self.done = threading.Event()
        self.readings = []
        self.error = ''
        self.start_time = time.time()

    def run(self):
        try:
            while not self.done.is_set():
                lines = remote(f"grep 'RX C:' {self.log} | tail -3")
                for line in lines.splitlines():
                    match = TEMP.search(line)
                    if match:
                        t = datetime.fromisoformat(line.split()[0]+'+00:00').timestamp()
                        if t > (self.readings[-1][0] if self.readings else self.start_time):
                            v = float(match[1])
                            self.readings.append((t,v))
                            require(0 < v < 45, f'TH0 cutoff {v} C')
                last = self.readings[-1][0] if self.readings else self.start_time
                require(-2 <= time.time()-last <= 45, 'TH0 report missing or stale')
                self.done.wait(1)
        except Exception as exc:
            self.error = str(exc)
            if not self.done.is_set():
                os.kill(os.getpid(), signal.SIGUSR1)

    def stable(self, lit):
        t,v = self.readings[-1]
        for a,b in reversed(self.readings[:-1]):
            if a >= lit and t-a >= 59.9:
                return (v-b)*60/(t-a) < 0.2
        return False


def run(variant, log):
    require(re.fullmatch(r'serve-TL04R4-\d+\.log',log),'invalid log')
    name = 'tl04r4-'+variant.lower()
    mem = f'logs/{name}-grid-mem.txt'
    log = 'logs/'+log
    count,cma = (1,256) if variant=='V1' else (2,384)
    pre = remote(f'test -r {log} && test ! -e {mem} && df -Pk captures && grep Cma /proc/meminfo && sha256sum node.yaml && date +%s.%N')
    require(int(pre.splitlines()[1].split()[3])*1024 >= 5_000_000_000,'insufficient staging space')
    require(int(re.search(r'CmaTotal:\s+(\d+)',pre)[1]) == cma*1024,'wrong host CMA')
    require(abs(time.time()-float(pre.splitlines()[-1]))<1,'clock offset too large')
    import hashlib
    expected = HERE / f'node-TL04R4-{variant}.yaml'
    require(hashlib.sha256(expected.read_bytes()).hexdigest() in pre,'wrong config')
    script = HERE.parent/'HW1-2026-12-05-TL04-R3/mem-sample.sh'
    subprocess.run(['scp',str(script),f'{PI}:{ROOT}/mem-sample-r4.sh'],check=True)
    with Client('192.168.0.150',timeout=60) as client, (HERE/f'{variant}.jsonl').open('x') as f:
        def record(kind, **data):
            print(json.dumps(dict(kind=kind,t=time.time(),**data)),file=f,flush=True)
            if kind!='call':
                print(kind,data,flush=True)

        def call(cmd, **args):
            start, tick = time.time(), time.monotonic()
            try:
                result, payload = client.call(cmd,**args)
            except BaseException as exc:
                record('error',cmd=cmd,start=start,args=args,error=str(exc))
                raise
            elapsed=time.monotonic()-tick
            record('call',cmd=cmd,start=start,args=args,elapsed=elapsed)
            return result,payload,elapsed

        def sweep(tag, zs):
            scores=[]
            for z in zs:
                require(38 <= z < 40.3,'outside sweep bounds')
                r,p,_=call('focus.step',z=z,roi=[1516,1008,1024,1024])
                scores.append(focus_score(to_array(r,p)))
            i=scores.index(max(scores))
            peak=parabola_peak(zs,scores)
            record('sweep',tag=tag,zs=zs,scores=scores,peak=peak,best=zs[i])
            require(0<i<len(zs)-1,'peak not bracketed')
            if tag=='coarse':
                return zs[i]
            require(peak is not None,'invalid fit')
            return peak

        def fan(level):
            call('io.output',name='led_fan',level=level)

        def light(level):
            call('io.backlight',level=level)

        def report(state):
            call('io.output',name='temp_report',state=state)

        client.claim()
        s=call('system.status')[0]
        record('preflight',host=pre,status=s,log=log)
        require(s['node_id']=='hw1' and not s['relay']['on'] and not s['motion']['fault']
                and s['camera'].get('buffer_count')==count and s['camera']['backend']=='picamera2','unexpected node status')
        remote(f'{{ nohup sh mem-sample-r4.sh {mem} 2400 </dev/null >/dev/null 2>&1 & }}; sleep 1; test -s {mem}')
        monitor=Monitor(log)
        def interrupt(signum, frame):
            raise RuntimeError(monitor.error or 'terminated')
        signal.signal(signal.SIGUSR1,interrupt)
        signal.signal(signal.SIGTERM,interrupt)
        try:
            call('relay.on')
            monitor.start_time=time.time()
            report('on')
            monitor.start()
            call('motion.home')
            call('motion.move',**CENTRE)
            while not monitor.readings:
                time.sleep(.25)
            record('baseline',th0=monitor.readings[-1])
            fan(255)
            light(128)
            lit=time.time()
            while time.time()-lit<600 and not monitor.stable(lit):
                time.sleep(1)
            first=time.time()
            record('warm',th0=monitor.readings[-1],stable=monitor.stable(lit))
            best=sweep('coarse',[i/10 for i in range(380,403)])
            fine=[round(best+i*.02,3) for i in range(-10,11)]
            peak=sweep('fine',fine)
            rois=[call('still.roi',roi=[1772,1264,512,512],format='y8')[0]['timing']['capture_ms'] for _ in range(10)]
            record('roi',ms=rois,median_ms=statistics.median(rois))
            light(0)
            fan(0)
            call('motion.move',x=17.,y=37.)
            fan(255)
            light(128)
            tiles=[]
            for label,xy in grid():
                start=time.time()
                if tiles:
                    require(start-tiles[-1]['end']<=20,'gap over 20 s')
                move=call('motion.move',**xy)[2]
                step=call('focus.step',z=round(peak,3),roi=[1900,1392,256,256])[2]
                full=call('still.full',path=f'{name}-{label}.raw')[2]
                tile=dict(label=label,start=start,end=time.time(),move_s=move,step_s=step,full_s=full,th0=monitor.readings[-1],blower=255)
                tiles.append(tile)
                record('tile',**tile)
                if len(tiles)==20:
                    time.sleep(.5)
                    rows=samples(remote(f'cat {mem}'),first,tile['end'])
                    errors=remote(f"grep -Ei '{ERROR}' {log} || test $? -eq 1")
                    result=screen(rows,tiles,errors)
                    record('screen',**result)
                    if not result['passed']:
                        return False
            light(0)
            fan(0)
            call('motion.move',**CENTRE)
            fan(255)
            light(128)
            drift=sweep('drift',fine)
            record('drift',um=(drift-peak)*1000)
            return True
        finally:
            monitor.done.set()
            signal.signal(signal.SIGUSR1,signal.SIG_IGN)
            client.sock.settimeout(4)
            try:
                light(0)
                fan(0)
                report('off')
            finally:
                try:
                    call('relay.off')
                    require(not call('relay.status')[0]['on'],'relay still on')
                except BaseException:
                    # Interrupted reads can leave a partial frame on this socket.
                    client.close()
                    try:
                        with Client('192.168.0.150', timeout=4) as rescue:
                            rescue.claim()
                            rescue.call('relay.off')
                            require(not rescue.call('relay.status')[0]['on'], 'relay still on')
                        record('relay_off_reconnected')
                    except BaseException:
                        print('Relay shutdown unconfirmed. Check bench power immediately.', file=sys.stderr, flush=True)
                        raise
                    raise


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant',choices=['V1','V2'])
    parser.add_argument('log')
    args=parser.parse_args()
    sys.exit(0 if run(args.variant,args.log) else 2)
