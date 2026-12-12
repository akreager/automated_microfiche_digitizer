"""Attended HW1 CS-15 run R6. Usage: python3 soak.py V2 serve-TL04R6-1.log
Starts with relay off. Never retries motion. Watch the bench and console.

R6 changes from R5 (handoff-lost-reply-r6.md, Part 2):
- every lost_reply event is recorded with the phase or tile it came in.
  A recovery that completes is not a failure. A LOST_REPLY or
  LIGHT_OFF_TIMEOUT fault fails its call, which ends the run;
- after any failure the shutdown is motion.stop first, then light off,
  blower off, temp_report off, relay.off and a confirmed relay.status,
  on a fresh connection, because a failed or interrupted read can leave a
  partial frame on the old one. A step that fails still lets the next run;
- socket timeouts exceed the node's own limits, so the node decides;
- relay.on must show the M118 MFDIGSYNC0 sync marker echoed in the DEBUG log.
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
from mfdig_client import Client, NodeError, focus_score, parabola_peak, to_array
import yaml

PI = 'pi_3bplus_01'
HOST = '192.168.0.150'
ROOT = 'mfdig-hw1-transfer'
CONFIG = 'node-TL04R4-V2.yaml'
SSH = ['ssh', '-oBatchMode=yes', '-oConnectTimeout=3', PI]
CENTRE = dict(x=54.5, y=95.1)
TEMP = re.compile(r'RX C:(-?\d+(?:\.\d+)?) /')
ERROR = r'CAMERA_ERROR|allocation failed|out of memory|oom.kill|cannot allocate|failed to allocate|allocation (error|fail)|not enough buffers'
COUNTERS = ('cma_alloc_success','cma_alloc_fail','oom_kill')


def limits(path):
    """Socket timeouts above the node's limits in its config (defaults as in nodeconfig)."""
    c = yaml.safe_load(Path(path).read_text())['controller']
    motion = c.get('motion_timeout_s', 120)
    # Every capture and move call may wait on a completion barrier.
    call_s = motion + 10
    # motion.home: G28 within home_timeout_s, then its barrier.
    home_s = c.get('home_timeout_s', 180) + motion + 10
    # Shutdown: a light-off may take light_off_timeout_s before the relay
    # drops, and a line stalled ahead of the blower-off ends within
    # reply_silence_s + command_timeout_s.
    shutdown_s = max(c.get('light_off_timeout_s', 10),
                     c.get('reply_silence_s', 5) + c.get('command_timeout_s', 10)) + 5
    return dict(call=call_s, home=home_s, shutdown=shutdown_s)


SHUTDOWN = [('io.backlight', dict(level=0)), ('io.output', dict(name='led_fan', level=0)),
            ('io.output', dict(name='temp_report', state='off')), ('relay.off', {}), ('relay.status', {})]


def shutdown(client, record, failed, timeout_s):
    """After a failure: motion.stop first, all on a fresh connection. Every
    step is tried even if one before it failed. Returns once relay.status
    confirms the relay off, else raises."""
    steps = ([('motion.stop', {})] + SHUTDOWN) if failed else SHUTDOWN
    conn, claimed = (None, False) if failed else (client, True)
    if failed:
        client.close()
    status = None
    for cmd, params in steps:
        for attempt in (1, 2):
            try:
                if conn is None:
                    conn, claimed = Client(HOST, timeout=timeout_s), False
                    record('shutdown_connect', cmd=cmd)
                if not claimed and cmd not in ('motion.stop', 'relay.status'):
                    # The old session ends when the node sees its connection close.
                    deadline = time.monotonic() + 5
                    while True:
                        try:
                            conn.claim()
                            break
                        except NodeError as exc:
                            if exc.code != 'SESSION_HELD' or time.monotonic() > deadline:
                                raise
                            time.sleep(.2)
                    claimed = True
                conn.sock.settimeout(timeout_s)
                result, _ = conn.call(cmd, **params)
                record('shutdown', cmd=cmd, args=params, result=result)
                if cmd == 'relay.status':
                    status = result
                break
            except NodeError as exc:
                # The node answered, for example RELAY_OFF after a light-off
                # timeout dropped the relay. Go on to the next step.
                record('shutdown', cmd=cmd, args=params, error=f'{exc.code}: {exc.message}')
                break
            except Exception as exc:
                record('shutdown', cmd=cmd, args=params, error=repr(exc), attempt=attempt)
                if conn is not None:
                    conn.close()
                conn = None
    if conn is not None and conn is not client:
        conn.close()
    if status is None or status['on']:
        print('Relay shutdown unconfirmed. Check bench power immediately.', file=sys.stderr, flush=True)
        raise RuntimeError('relay off not confirmed')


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
            rows.append(dict(t=t, **{k:int(row[k]) for k in ('used','avail','cmafree','rss','cached',*COUNTERS)}))
    require(rows and rows[0]['t'] <= start and rows[-1]['t'] >= end, 'sampler does not bracket captures')
    require(all(0 < b['t']-a['t'] < 2 for a,b in zip(rows,rows[1:])), 'memory sample gap')
    return rows


def reopen(call, fan, light, record, last):
    for n in range(1,11):
        deadline=time.monotonic()+60
        while call('camera.status')[0]['mode']!='idle':
            require(time.monotonic()<deadline,'camera did not close')
            time.sleep(1)
        info=remote("grep -E '^(CmaFree|Cached):' /proc/meminfo")
        before={k.rstrip(':'):int(v) for k,v,_ in map(str.split,info.splitlines())}
        fan(255)
        light(128)
        r,p,elapsed=call('still.roi',roi=[1772,1264,512,512],format='y8')
        since=time.time()-last
        light(0)
        fan(0)
        require(len(p)==512*512,'short ROI')
        record('reopen',n=n,cmafree=before['CmaFree'],cached=before['Cached'],
               reply_s=elapsed,capture_ms=r['timing']['capture_ms'],since_tile200_s=since)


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
    require(re.fullmatch(r'serve-TL04R6-\d+\.log',log),'invalid log')
    name = 'tl04r6'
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
    timeouts = limits(expected)
    script = HERE/'mem-sample.py'
    subprocess.run(['scp',str(script),f'{PI}:{ROOT}/mem-sample-r6.py'],check=True)
    with Client(HOST,timeout=timeouts['call']) as client, (HERE/f'{variant}.jsonl').open('x') as f:
        where = ['preflight']

        def record(kind, **data):
            print(json.dumps(dict(kind=kind,t=time.time(),**data)),file=f,flush=True)
            if kind!='call':
                print(kind,data,flush=True)

        def events():
            """Lost-reply recoveries and alarms, with the phase or tile they came in."""
            for event in client.events:
                data = event['data']
                if event['event'] == 'controller' and data.get('kind') == 'lost_reply':
                    record('lost_reply', where=where[0], t_event=event['t'],
                           **{k: v for k, v in data.items() if k != 'kind'})
                elif event['event'] == 'alarm':
                    record('alarm', where=where[0], t_event=event['t'], **data)
            client.events.clear()

        def call(cmd, **args):
            start, tick = time.time(), time.monotonic()
            client.sock.settimeout(timeouts['home'] if cmd == 'motion.home' else timeouts['call'])
            try:
                result, payload = client.call(cmd,**args)
            except BaseException as exc:
                events()
                record('error',cmd=cmd,start=start,args=args,error=str(exc),
                       code=getattr(exc,'code',None),where=where[0])
                raise
            elapsed=time.monotonic()-tick
            events()
            record('call',cmd=cmd,start=start,args=args,elapsed=elapsed)
            return result,payload,elapsed

        def sweep(tag, zs):
            where[0]=tag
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
        offset=int(remote(f'wc -c < {log}'))
        record('preflight',host=pre,status=s,log=log,offset=offset,timeouts=timeouts)
        require(s['node_id']=='hw1' and not s['relay']['on'] and not s['motion']['fault']
                and s['camera'].get('buffer_count')==count and s['camera']['backend']=='picamera2'
                and s['motion'].get('lost_replies')==0,'unexpected node status')
        remote(f'{{ nohup python3 mem-sample-r6.py {mem} 3600 </dev/null >/dev/null 2>&1 & }}; sleep 1; test -s {mem}')
        monitor=Monitor(log)
        def interrupt(signum, frame):
            raise RuntimeError(monitor.error or 'terminated')
        signal.signal(signal.SIGUSR1,interrupt)
        signal.signal(signal.SIGTERM,interrupt)
        ok=False
        try:
            where[0]='relay.on'
            call('relay.on')
            monitor.start_time=time.time()
            # The sync marker that lost-reply recovery depends on (Part 2 step 2).
            sync=remote(f"tail -c +{offset+1} {log} | grep -E 'M118 MFDIGSYNC0|RX MFDIGSYNC0|sync marker' | tail -n 5")
            record('m118',lines=sync.splitlines())
            require('TX M118 MFDIGSYNC0' in sync and 'RX MFDIGSYNC0' in sync,'M118 MFDIGSYNC0 not echoed in the log')
            where[0]='warm-up'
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
            where[0]='roi'
            rois=[call('still.roi',roi=[1772,1264,512,512],format='y8')[0]['timing']['capture_ms'] for _ in range(10)]
            record('roi',ms=rois,median_ms=statistics.median(rois))
            light(0)
            fan(0)
            call('motion.move',x=17.,y=37.)
            fan(255)
            light(128)
            tiles=[]
            for label,xy in grid():
                where[0]=label
                start=time.time()
                move=call('motion.move',**xy)[2]
                step=call('focus.step',z=round(peak,3),roi=[1900,1392,256,256])[2]
                full=call('still.full',path=f'{name}-{label}.raw')[2]
                tile=dict(label=label,start=start,end=time.time(),move_s=move,step_s=step,full_s=full,th0=monitor.readings[-1],blower=255)
                tiles.append(tile)
                record('tile',**tile)
            where[0]='reopen'
            light(0)
            fan(0)
            reopen(call,fan,light,record,tiles[-1]['end'])
            where[0]='drift'
            call('motion.move',**CENTRE)
            fan(255)
            light(128)
            drift=sweep('drift',fine)
            record('drift',um=(drift-peak)*1000)
            ok=True
            return True
        finally:
            monitor.done.set()
            signal.signal(signal.SIGUSR1,signal.SIG_IGN)
            where[0]='shutdown'
            shutdown(client,record,failed=not ok,timeout_s=timeouts['shutdown'])
            # Counters at the end: lost_replies survives relay.off.
            try:
                with Client(HOST,timeout=10) as status:
                    record('final_status',status=status.call('system.status')[0])
            except Exception as exc:
                record('final_status',error=repr(exc))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant',choices=['V2'])
    parser.add_argument('log')
    args=parser.parse_args()
    sys.exit(0 if run(args.variant,args.log) else 2)
