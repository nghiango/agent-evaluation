"""Read completed evidence, check pairing and summarize retrospective equivalence."""
import sys
from pathlib import Path
from dataset import ev,ROOT,revision
from replay import reconstruct


def audit(root,out):
    case=root/'case'
    plan=ev.plan(case)
    meta=ev.load(root/'ready.json')
    folder=root/'pair'
    manifest=ev.load(folder/'manifest.json')
    ev.require(meta['order']==manifest['order']==plan['order'] and len(plan['order'])==2,'order drift')
    ev.require(meta['git']==revision(ROOT/'source') and meta['runner']==manifest['runner']==plan['runner'],'starter or code drift')
    ev.require(meta['planDigest']==ev.digest(ev.dump(plan).encode()),'prepared case changed')
    ev.require(ev.digest(ev.dump({k:v for k,v in manifest.items() if k!='inputDigest'}).encode())==manifest['inputDigest'],'manifest integrity')
    rows=[]
    for i,key in enumerate(plan['order'],1):
        source=folder/str(i)
        retained,r,files,seal=reconstruct(source,plan)
        ev.require(retained['runKey']==key and retained['task']==plan['task'] and retained['project']==plan['project']
                   and retained['experiment']==plan['experiment'] and retained['runner']==plan['runner'],'attempt drift')
        ev.require(retained['guidance']==(None if i==1 else plan['guidance']),'guidance mismatch')
        checks={f['criterionId']:f['status'] for f in r['findings']}
        replay=folder/f'replay-{i}'
        for name,sha in ev.load(replay/'integrity.json').items():
            ev.require(ev.digest((replay/ev.relative(name)).read_bytes())==sha,'replay tampering')
        rescored=ev.load(replay/'result.json')
        ev.require(rescored['kind']=='retrospective' and rescored['originalResultDigest']==seal['result.json']
                   and rescored['originalRunKey']==key and rescored['snapshotDigest']==retained['snapshotDigest']
                   and not (replay/'agent.json').exists(),'unlinked replay')
        diff={f['criterionId']:f['status'] for f in rescored['findings']}
        def count(keys):
            return dict(passed=sum(checks.get(k)=='pass' for k in keys),
                        observed=sum(checks.get(k) in ('pass','fail') for k in keys))
        rows.append(dict(arm=key[2],runKey=key,acceptance=r['acceptance'],checks=checks,
            critical=r['criticalFailures'],scope=r['prohibited'],files=r['changedFiles'],metrics=r['metrics'],
            totalSeconds=r['totalSeconds'],promptHash=ev.digest(retained['effectivePrompt'].encode()),
            snapshotDigest=retained['snapshotDigest'],integrityFiles=len(seal),originalDigest=seal['result.json'],
            functional=count(['ok','missing','id','name','price','publicFields']),
            architecture=count(['noDirect','noEntity','layer','injection','record','restAdvice']),
            replay=rescored['acceptance'],matched=rescored['matchesOriginal'] and rescored['sameVerifier'] and diff==checks))
    ev.require(rows[0]['promptHash']==rows[1]['promptHash'],'different prompts')
    out.mkdir(mode=0o700)
    ev.save(out/'pair.json',dict(config=meta,results=rows,limitations=['One pair','No historical pooling','No cost data']))
    lines=['# Product details · real pair and replay','',
        'One scheduled baseline followed by one guided implementation. Both used the same public request, starter, v4 image and limits. The guided workspace received the repository file. No historical implementations are included.',
        '', '| Arm | Decision | API | Central 404 | Conventions | Existing tests | Added tests | Files | Agent seconds | Tokens | Replay matched |',
        '|---|---|---|---|---|---|---|---:|---:|---:|---|']
    for i,r in enumerate(rows,1):
        def ratio(k):return str(r[k]['passed'])+'/'+str(r[k]['observed'])
        checks=r['checks']
        metrics={x['name']:x['value'] for x in r['metrics']}
        lines.append('| '+' | '.join(map(str,[r['arm'],r['acceptance'],ratio('functional'),checks.get('central404','—'),
            ratio('architecture'),checks.get('existing','—'),checks.get('newTests','—'),len(r['files']),
            round(metrics['durationSeconds'],2),metrics['tokens'] if metrics['tokens'] is not None else '—',r['matched']]))+' |')
    lines+=['','API and convention denominators include observed verdicts only. Centralized handling is reported separately. Retrospective verification reuses the same evaluator with no agent invocation. The comparisons cover findings, scope, critical gates and acceptance. Duration, temporary paths and container identities are expected to vary. Cost is unavailable. One pair cannot establish a general benefit.']
    for i,r in enumerate(rows,1):
        lines+=['',f"## {r['arm'].title()}",'',f"[Original](../pair/{i}/result.json) · [Replay](../pair/replay-{i}/result.json) · [Integrity](../pair/{i}/integrity.json)",
                '', 'Checks without a pass — '+(', '.join(k+' '+v for k,v in r['checks'].items() if v!='pass') or 'none'),
                '', 'Critical failures — '+(', '.join(r['critical']) or 'none'),
                '', 'Scope violations — '+(', '.join(r['scope']) or 'none')]
    (out/'pair.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    audit(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
