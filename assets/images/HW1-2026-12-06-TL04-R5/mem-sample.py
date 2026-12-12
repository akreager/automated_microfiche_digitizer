"""Detached, read-only sampler. Memory quantities in KiB except used/avail (whole MiB)."""
from pathlib import Path
import subprocess
import sys
import time

def fields(path):
    return {k.rstrip(':'):v for line in Path(path).read_text().splitlines()
            if len(pair:=line.split())>=2 for k,v in [pair[:2]]}

pid=int(subprocess.check_output(['pgrep','-f','^python3 -m agent serve']))
end=time.monotonic()+int(sys.argv[2])
with open(sys.argv[1],'x') as f:
    while time.monotonic()<end:
        m=fields('/proc/meminfo')
        vm=fields('/proc/vmstat')
        r=fields(f'/proc/{pid}/status')
        avail=int(m['MemAvailable'])
        print(time.time(),f"used={(int(m['MemTotal'])-avail)//1024} avail={avail//1024}",
              f"cached={m['Cached']} cmafree={m['CmaFree']} rss={r['VmRSS']}",
              *(f'{k}={vm[k]}' for k in ('cma_alloc_success','cma_alloc_fail','oom_kill')),file=f,flush=True)
        time.sleep(.3)
