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


class Procedure(unittest.TestCase):
    def test_grid(self):
        g=list(soak.grid())
        self.assertEqual(len(set(k for k,_ in g)),200)
        self.assertEqual(g[10],('r01c09',dict(x=79.4,y=45)))
        self.assertEqual(g[-1],('r19c00',dict(x=20,y=135)))

    def test_sampling(self):
        def text(times):
            return ''.join(f'{t} used=400 avail=380 cmafree=20000 rss=204800\n' for t in times)
        self.assertEqual(len(soak.samples(text([0,1,2]),0,2)),3)
        for times in ([1,2],[0,1],[0,2],[]):
            with self.assertRaises(RuntimeError):
                soak.samples(text(times),0,2)

    def test_screen(self):
        for cma,full,step,errors,expected in [
            (19532,2.6,1.2,'',True),(19531,2.6,1.2,'',False),
            (30000,2.61,1,'',False),(30000,2.5,1.21,'',False),
            (30000,2,1,'allocation failed',False),
        ]:
            self.assertEqual(soak.screen([dict(cmafree=cma)],[dict(full_s=full,step_s=step)]*20,errors)['passed'],expected)

    def test_memory(self):
        tiles=[dict(start=n-1,end=n,full_s=2,step_s=1,move_s=.1) for n in range(1,201)]
        rows=[dict(t=n,rss=200000,cmafree=25000,avail=300,used=500) for n in range(201)]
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

    def simulate(self, cma, failure=False):
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
            here=Path(d)
            config=b'camera: {buffer_count: 1}'
            (here/'node-TL04R4-V1.yaml').write_bytes(config)
            def remote(cmd):
                t=soak.time.time()
                if 'df -Pk' in cmd:
                    return f'df\n/dev/sda 1 1 20000000\nCmaTotal: 262144\n{hashlib.sha256(config).hexdigest()}\n{t}'
                if cmd.startswith('cat'):
                    return ''.join(f'{t+i/10} used=450 avail=455 cmafree={cma} rss=200000\n' for i in range(-100,2))
                return ''
            results={'system.status':dict(node_id='hw1',relay=dict(on=False),motion=dict(fault=None),camera=dict(backend='picamera2',buffer_count=1)),
                     'relay.status':dict(on=False),'still.roi':dict(timing=dict(capture_ms=100))}
            calls=[]
            def call(cmd,**params):
                calls.append((cmd,params))
                if failure and cmd=='still.full':
                    raise RuntimeError('test capture error')
                return results.get(cmd,params),b''
            client=MagicMock()
            client.return_value.__enter__.return_value.call.side_effect=call
            monitor=MagicMock()
            monitor.return_value.readings=[(0,32)]
            monitor.return_value.stable.return_value=True
            stack.enter_context(patch.multiple(soak,Client=client,HERE=here,remote=remote,Monitor=monitor,
                                               to_array=lambda r,p:r['z'],focus_score=lambda z:5-(z-39.2)**2))
            stack.enter_context(patch.object(soak.subprocess,'run'))
            stack.enter_context(patch.object(signal,'signal'))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            if failure:
                with self.assertRaisesRegex(RuntimeError,'test capture error'):
                    soak.run('V1','serve-TL04R4-1.log')
            else:
                self.assertEqual(soak.run('V1','serve-TL04R4-1.log'),cma>20000)
            self.assertEqual(calls[-5:],[('io.backlight',dict(level=0)),('io.output',dict(name='led_fan',level=0)),
                                        ('io.output',dict(name='temp_report',state='off')),('relay.off',{}),('relay.status',{})])
            self.assertEqual(sum(c=='motion.home' for c,p in calls),1)
            return sum(c=='still.full' for c,p in calls)

    def test_continue(self):
        self.assertEqual(self.simulate(30000),200)

    def test_stop(self):
        self.assertEqual(self.simulate(1000),20)

    def test_capture_failure(self):
        self.assertEqual(self.simulate(30000,True),1)


if __name__=='__main__':
    unittest.main()
