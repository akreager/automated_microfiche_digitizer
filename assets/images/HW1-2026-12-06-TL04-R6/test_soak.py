"""Workstation-only procedure checks. No connections or bench evidence."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import analyse
import soak
from mfdig_client import NodeError

SHUTDOWN = [('io.backlight',dict(level=0)),('io.output',dict(name='led_fan',level=0)),
            ('io.output',dict(name='temp_report',state='off')),('relay.off',{}),('relay.status',{})]


class Procedure(unittest.TestCase):
    def test_grid(self):
        g=list(soak.grid())
        self.assertEqual(len(set(k for k,_ in g)),200)
        self.assertEqual(g[10],('r01c09',dict(x=79.4,y=45)))
        self.assertEqual(g[-1],('r19c00',dict(x=20,y=135)))

    def test_sampling(self):
        def text(times):
            return ''.join(f'{t} used=400 avail=380 cmafree=20000 rss=204800 cached=500 cma_alloc_success=1 cma_alloc_fail=0 oom_kill=0\n' for t in times)
        self.assertEqual(len(soak.samples(text([0,1,2]),0,2)),3)
        for times in ([1,2],[0,1],[0,2],[]):
            with self.assertRaises(RuntimeError):
                soak.samples(text(times),0,2)

    def test_counters(self):
        start=dict.fromkeys(soak.COUNTERS,0)
        for k in soak.COUNTERS:
            self.assertEqual(analyse.counters_ok([start,{**start,k:1}]),k=='cma_alloc_success')
        with self.assertRaises(KeyError):
            soak.samples('1 used=1 avail=1 cmafree=1 rss=1 cached=1',1,1)

    def test_verdict(self):
        e=[dict(n=n,since_tile200_s=60) for n in range(1,11)]
        r=dict(memory_pass=True,possible_errors=[],call_errors=[],reopens=e,session_open_lines=[1]*11)
        self.assertTrue(analyse.verdict(r))
        for k,v in [('possible_errors',['allocation failed']),('call_errors',[1]),('reopens',e[:-1]),('memory_pass',False)]:
            self.assertFalse(analyse.verdict({**r,k:v}))
        e[0]['since_tile200_s']=60.01
        self.assertFalse(analyse.verdict(r))

    def test_memory(self):
        tiles=[dict(start=n-1,end=n,full_s=2,step_s=1,move_s=.1) for n in range(1,201)]
        rows=[dict(t=n,rss=200000,cmafree=0,cma_alloc_success=1,cma_alloc_fail=0,oom_kill=0,avail=300,used=500) for n in range(201)]
        rows[200]['rss']+=16384
        self.assertTrue(analyse.summary(tiles,rows)['memory_pass'])
        self.assertFalse(analyse.summary(tiles[:20],rows)['memory_pass'])
        rows[200]['rss']+=1
        self.assertFalse(analyse.summary(tiles,rows)['memory_pass'])
        rows[200]['rss']=200000
        rows[3]['avail']=299
        self.assertFalse(analyse.summary(tiles,rows)['memory_pass'])

    def test_cutoff(self):
        monitor=soak.Monitor('test')
        monitor.start_time=0
        with patch.object(soak,'remote',return_value='2026-12-06T01:14:52.000 DEBUG RX C:45.00 /0.00'), patch.object(soak.os,'kill') as kill:
            monitor.run()
            kill.assert_called_once()
            self.assertIn('cutoff',monitor.error)

    def test_limits(self):
        # V2 config: motion 120 s, home 180 s, command 10 s; reply silence and
        # light-off at their defaults of 5 s and 10 s.
        self.assertEqual(soak.limits(Path(soak.__file__).parent/'node-TL04R4-V2.yaml'),
                         dict(call=130,home=310,shutdown=20))

    def simulate(self, cma, failure=False, on_call=None, m118=True):
        """Run soak.run against mocks. failure: an exception still.full raises
        once, at tile 5. on_call(cmd, params, conn) may inject events or raise.
        Returns (calls as (connection number, cmd, params), jsonl records)."""
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
            here=Path(d)
            config=(Path(soak.__file__).parent/'node-TL04R4-V2.yaml').read_bytes()
            (here/'node-TL04R4-V2.yaml').write_bytes(config)
            (here/'mem-sample.py').write_text('')
            def remote(cmd):
                t=soak.time.time()
                if 'df -Pk' in cmd:
                    return f'df\n/dev/sda 1 1 20000000\nCmaTotal: 393216\n{hashlib.sha256(config).hexdigest()}\n{t}'
                if 'MFDIGSYNC0' in cmd:
                    return ('DEBUG mfdig.motion: TX M118 MFDIGSYNC0\nDEBUG mfdig.motion: RX MFDIGSYNC0\n' if m118
                            else 'DEBUG mfdig.motion: TX M118 MFDIGSYNC0\n')
                if cmd.startswith('cat'):
                    return 'CmaFree: 0 kB\nCached: 400 kB' if cmd.startswith('grep') else '0'.join(f'{t+i/10} used=450 avail=455 cmafree={cma} rss=200000\n' for i in range(-100,2))
                return 'CmaFree: 0 kB\nCached: 400 kB' if cmd.startswith('grep') else '0'
            results={'system.status':dict(node_id='hw1',relay=dict(on=False),motion=dict(fault=None,lost_replies=0),
                                          camera=dict(backend='picamera2',buffer_count=2)),
                     'relay.status':dict(on=False),'still.roi':dict(timing=dict(capture_ms=100))}
            calls=[]
            conns=[]
            fail=[failure]
            def connect(*args,**kwargs):
                conn=MagicMock()
                conn.__enter__.return_value=conn
                conn.events=[]
                n=conn.number=len(conns)
                conns.append(conn)
                def call(cmd,**params):
                    calls.append((n,cmd,params))
                    if on_call:
                        on_call(cmd,params,conn)
                    if fail[0] and cmd=='still.full' and sum(c=='still.full' for _,c,_ in calls)==5:
                        error,fail[0]=fail[0],None
                        raise error
                    if cmd=='camera.status':
                        return dict(mode='active' if sum(c==cmd for _,c,_ in calls)%2 else 'idle'),b''
                    return results.get(cmd,params),bytes(512**2) if cmd=='still.roi' else b''
                conn.call.side_effect=call
                return conn
            client=MagicMock(side_effect=connect)
            monitor=MagicMock()
            monitor.return_value.readings=[(0,32)]
            monitor.return_value.stable.return_value=True
            stack.enter_context(patch.multiple(soak,Client=client,HERE=here,remote=remote,Monitor=monitor,
                                               to_array=lambda r,p:r['z'],focus_score=lambda z:5-(z-39.2)**2))
            stack.enter_context(patch.object(soak.subprocess,'run'))
            stack.enter_context(patch.object(soak.time,'sleep'))
            stack.enter_context(patch.object(signal,'signal'))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            try:
                self.assertEqual(soak.run('V2','serve-TL04R6-1.log'),True)
            finally:
                self.calls,self.conns=calls,conns
                self.records=[json.loads(l) for l in (here/'V2.jsonl').read_text().splitlines()]
            return calls,self.records

    def run_failing(self, error, **options):
        with self.assertRaises(type(error)):
            self.simulate(30000,failure=error,**options)
        return self.calls,self.records

    def shutdown_calls(self, calls):
        """From motion.stop, which only a failure's shutdown sends, to the end."""
        return calls[[c for _,c,_ in calls].index('motion.stop'):]

    def test_continue(self):
        calls,records=self.simulate(30000)
        self.assertEqual(sum(c=='still.full' for _,c,_ in calls),200)
        self.assertEqual(sum(c=='camera.status' for _,c,_ in calls),20)
        self.assertEqual(sum(c=='still.roi' for _,c,_ in calls),20)
        self.assertEqual(sum(c=='motion.home' for _,c,_ in calls),1)
        # Success: no stop, shutdown on the run's own connection, then the end counters.
        self.assertEqual([(n,c,p) for n,c,p in calls[-6:]],
                         [(0,c,p) for c,p in SHUTDOWN]+[(1,'system.status',{})])
        self.assertNotIn('motion.stop',[c for _,c,_ in calls])
        self.assertTrue(analyse.relay_confirmed_off(records))
        self.assertEqual(next(r for r in records if r['kind']=='m118')['lines'],
                         ['DEBUG mfdig.motion: TX M118 MFDIGSYNC0','DEBUG mfdig.motion: RX MFDIGSYNC0'])
        self.assertEqual(records[-1]['kind'],'final_status')

    def test_no_gate(self):
        calls,_=self.simulate(1000)
        self.assertEqual(sum(c=='still.full' for _,c,_ in calls),200)

    def assertStopFirst(self, calls):
        tail=self.shutdown_calls(calls)
        self.assertEqual([(c,p) for _,c,p in tail],[('motion.stop',{})]+SHUTDOWN+[('system.status',{})])
        # On a fresh connection, after the run's own was closed.
        self.assertTrue(all(n>0 for n,_,_ in tail))
        self.conns[0].close.assert_called()

    def test_capture_failure_stops_first(self):
        calls,records=self.run_failing(RuntimeError('test capture error'))
        self.assertEqual(sum(c=='still.full' for _,c,_ in calls),5)
        self.assertStopFirst(calls)
        self.assertTrue(analyse.relay_confirmed_off(records))

    def test_lost_reply_fault_stops_first(self):
        calls,records=self.run_failing(NodeError(dict(code='LOST_REPLY',message="reply to 'G1' lost")))
        self.assertStopFirst(calls)
        [error]=[r for r in records if r['kind']=='error']
        self.assertEqual((error['code'],error['where'],error['cmd']),('LOST_REPLY','r00c04','still.full'))

    def test_socket_timeout_stops_first(self):
        calls,_=self.run_failing(TimeoutError('timed out'))
        self.assertStopFirst(calls)

    def test_shutdown_goes_on_past_a_broken_step(self):
        broken=[True]
        def on_call(cmd,params,conn):
            if cmd=='io.backlight' and params==dict(level=0) and broken[0] and conn.number>0:
                broken[0]=False
                raise OSError('connection reset')
        calls,records=self.run_failing(RuntimeError('test capture error'),on_call=on_call)
        tail=[(c,p) for _,c,p in self.shutdown_calls(calls)]
        self.assertEqual(tail,[('motion.stop',{})]+SHUTDOWN[:1]+SHUTDOWN+[('system.status',{})])
        self.assertTrue(any(r['kind']=='shutdown_connect' and r['cmd']=='io.backlight' for r in records))
        self.assertTrue(analyse.relay_confirmed_off(records))

    def test_relay_off_unconfirmed_is_an_error(self):
        def on_call(cmd,params,conn):
            if cmd=='relay.status':
                raise NodeError(dict(code='INTERNAL',message='test'))
        with self.assertRaisesRegex(RuntimeError,'relay off not confirmed'):
            self.simulate(30000,on_call=on_call)
        self.assertFalse(analyse.relay_confirmed_off(self.records))

    def test_recovery_is_recorded_and_not_a_failure(self):
        event=dict(kind='lost_reply',line='M400',resent=True,surplus_oks=0,ms=5531.2,recovered=True)
        fulls=[0]
        def on_call(cmd,params,conn):
            fulls[0]+=cmd=='still.full'
            if cmd=='focus.step' and fulls[0]==7:
                conn.events.append(dict(event='controller',data=event,t=1.0))
        calls,records=self.simulate(30000,on_call=on_call)
        self.assertEqual(sum(c=='still.full' for _,c,_ in calls),200)
        [lost]=[r for r in records if r['kind']=='lost_reply']
        self.assertEqual((lost['where'],lost['line'],lost['recovered']),('r00c07','M400',True))
        self.assertEqual(analyse.recoveries(records),
                         [dict(where='r00c07',line='M400',resent=True,surplus_oks=0,ms=5531.2,recovered=True)])
        self.assertNotIn('motion.stop',[c for _,c,_ in calls])

    def test_missing_m118_echo_stops_the_run(self):
        with self.assertRaisesRegex(RuntimeError,'M118'):
            self.simulate(30000,m118=False)
        self.assertFalse(any(r['kind']=='tile' for r in self.records))
        self.assertTrue(analyse.relay_confirmed_off(self.records))


if __name__=='__main__':
    unittest.main()
