"""After soak.py, collect and analyse a soak.
Usage: python3 analyse.py V2. Reads Pi files only. Inspect logs and kernel
OOM evidence separately before issuing a CS-15 disposition.
"""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import tarfile

import numpy as np
from soak import HERE, SSH, ROOT, ERROR, COUNTERS, grid, require, samples
import raw2png


def counters_ok(rows):
    return all(a[k]<=b[k] for a,b in zip(rows,rows[1:]) for k in COUNTERS) and all(
        rows[0][k]==rows[-1][k] for k in COUNTERS[1:])


def verdict(r):
    events=r['reopens']
    return (r['memory_pass'] and not r['possible_errors'] and not r['call_errors']
            and [e['n'] for e in events]==list(range(1,11))
            and 0<events[0]['since_tile200_s']<=60 and len(r['session_open_lines'])>=11)


def summary(tiles, rows):
    low=min(rows,key=lambda r:r['cmafree'])
    rss={}
    for n in (20,100,200):
        if len(tiles)>=n:
            row=min(rows,key=lambda r:abs(r['t']-tiles[n-1]['end']))
            rss[n]=row['rss']
    seconds=tiles[-1]['end']-tiles[0]['start']
    avail=min(r['avail'] for r in rows)
    return dict(tiles=len(tiles),seconds=seconds,tiles_per_minute=len(tiles)*60/seconds,
                cma_min_kib=low['cmafree'],cma_min_epoch=low['t'],rss_kib=rss,
                used_mib=[min(r['used'] for r in rows),max(r['used'] for r in rows)],
                available_min_mib=avail,
                memory_pass=len(tiles)==200 and avail>=300 and counters_ok(rows)
                and abs(rss[200]-rss[20])<=16384,
                median_p95={k:np.percentile([t[k] for t in tiles],[50,95]).tolist()
                            for k in ('move_s','step_s','full_s')})


def relay_confirmed_off(records):
    return any(r['kind']=='shutdown' and r['cmd']=='relay.status' and r.get('result',{}).get('on') is False
               for r in records)


def recoveries(records):
    """R6: every lost-reply recovery, with the tile or phase it came in."""
    keys=('where','line','resent','surplus_oks','ms','recovered')
    return [{k:r.get(k) for k in keys} for r in records if r['kind']=='lost_reply']


def collect(variant):
    name='tl04r6'
    records=[json.loads(l) for l in (HERE/f'{variant}.jsonl').read_text().splitlines()]
    preflight=next(e for e in records if e['kind']=='preflight')
    log=preflight['log']
    require(re.fullmatch(r'logs/serve-TL04R6-\d+\.log',log),'bad log')
    tiles=[t for t in records if t['kind']=='tile']
    evidence=HERE.parents[3]/'evidence'/HERE.name
    evidence.mkdir(exist_ok=True)
    def fetch(path,offset=0):
        data=subprocess.check_output(SSH+[f'tail -c +{offset+1} {ROOT}/{path}'])
        ((HERE if len(data)<=1000000 else evidence)/path.split('/')[-1]).write_bytes(data)
        return data.decode()
    serve=fetch(log,preflight["offset"])
    mem=fetch(f'logs/{name}-grid-mem.txt')
    labels=[label for label,_ in grid()][:len(tiles)]
    require(labels and labels==[t['label'] for t in tiles],'empty or unordered grid')
    names=[f'{name}-{label}' for label in labels]
    selected={names[i] for i in np.linspace(0,len(names)-1,5,dtype=int)}
    calls=[r for r in records if r['kind']=='call' and r['cmd'] in ('still.full','focus.step','still.roi')]
    rows=samples(mem,next(r['start'] for r in records if r.get('cmd')=='relay.on'),records[-1]['t'])
    result=summary(tiles,rows)
    result.update(start=rows[0],end=rows[-1],samples_count=len(rows))
    result['session_open_lines']=[l for l in serve.splitlines() if 'camera session opened' in l]
    result['possible_errors']=[l for l in serve.splitlines() if re.search(ERROR,l,re.I)]
    result['call_errors']=[e for e in records if e['kind']=='error']
    result['reopens']=[e for e in records if e['kind']=='reopen']
    result['recoveries']=recoveries(records)
    result['alarms']=[e for e in records if e['kind']=='alarm']
    result['m118']=next((e['lines'] for e in records if e['kind']=='m118'),None)
    final=next((e.get('status') for e in records if e['kind']=='final_status'),None)
    result['lost_replies']=dict(start=preflight['status']['motion'].get('lost_replies'),
                                end=final['motion'].get('lost_replies') if final else None)
    result['shutdown']=[e for e in records if e['kind'] in ('shutdown','shutdown_connect')]
    result['passed']=verdict(result) and any(e['kind']=='drift' for e in records) and relay_confirmed_off(records)
    cd=f'cd {ROOT}/captures && '
    sums=subprocess.check_output(SSH+[cd+f'sha256sum {name}-r??c??.raw'])
    (evidence/f'{variant}-pi.sha256').write_bytes(sums)
    hashes={file:digest for digest,file in (line.split() for line in sums.decode().splitlines())}
    require(set(hashes)=={n+'.raw' for n in names},'Pi tile list differs from call log')
    scan = subprocess.check_output(SSH+[cd+'(set -e; exe=$(mktemp); '
        + 'gcc -x c -O2 -o "$exe" -; "$exe" '+name+'-r??c??.raw; rm "$exe")'],
        input=(HERE/'pixels.c').read_bytes())
    stats={file:(int(high),int(count)) for file,high,count in (l.split() for l in scan.decode().splitlines())}
    require(set(stats)==set(hashes),'pixel scan incomplete')
    files=[n+'.json' for n in names]+[n+'.raw' for n in sorted(selected)]
    seen=set()
    maxima=[]
    proc=subprocess.Popen(SSH+[cd+'tar -cf - '+' '.join(files)],stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=proc.stdout,mode='r|') as tar:
            for member in tar:
                file=member.name
                require(member.isfile() and file in files and file not in seen,'unexpected file')
                seen.add(file)
                data=tar.extractfile(member).read()
                path=evidence/file
                if path.suffix=='.json':
                    path.write_bytes(data)
                    rec=json.loads(data)
                    fmt=rec['format']
                    raw=path.with_suffix('.raw').name
                    require(rec['file']==raw and rec['sha256']==hashes[raw],file)
                    require((fmt['width'],fmt['height'],fmt['fourcc'],fmt['stride'],fmt['bit_depth'],fmt['packing'])==
                            (4056,3040,'SBGGR12_CSI2P',6112,12,'CSI2P')
                            and rec['bytes']==18580480 and rec['exposure']['buffer_count']==(1 if variant=='V1' else 2),file)
                    maxima.append((raw,*stats[raw]))
                else:
                    require(hashes[file]==hashlib.sha256(data).hexdigest(),file)
                    path.write_bytes(data)
                    pixels,_,_=raw2png.load(path)
                    require((int(pixels.max()),int((pixels==4095).sum()))==stats[file],file)
        require(proc.wait()==0 and seen==set(files),'incomplete transfer')
    finally:
        proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
    with (HERE/f'{variant}-pixels.csv').open('w') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['file','max_dn','clipped_pixels'])
        writer.writerows(maxima)
    result.update(max_dn=max(r[1] for r in maxima),clipped=sum(r[2] for r in maxima),samples=sorted(selected))
    (HERE/f'{variant}-summary.json').write_text(json.dumps(result,indent=2)+'\n')
    manifest=''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n'
                     for p in sorted(evidence.iterdir()) if p.is_file() and p.name!='SHA256SUMS')
    (evidence/'SHA256SUMS').write_text(manifest)
    (HERE/'SHA256SUMS.evidence').write_text(manifest)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant',choices=['V1','V2'])
    collect(parser.parse_args().variant)
