"""Read-only reconciliation of the spring-v2.0 cohort. No submission is executed."""
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from random import Random
from statistics import mean,median
import tempfile
import sys
from dataset import ROOT, CFG, DATA, configure, ev
import aggregate

SMOKE=ROOT.parent/'smoke'
ARMS=['baseline','guided']


def audit():
    records=[]
    pilots=[]
    keys=set()
    workspaces=set()
    hashes=0
    versions={}
    saved=ev.load(SMOKE/'real-C/final-comparison.json')
    prior={tuple(x['key']):x['sha256'] for x in saved['verification']['records']}
    pins=ev.load(DATA/'revisions.json')
    compat=ev.load(SMOKE/'real-C/compatibility.json')
    for stage,nums in [('A',[1]),('B',[2,3,4,5]),('C',[2,3,4,5])]:
        base=SMOKE/('real-'+stage)
        scheduled=ev.load(base/'schedule.json')
        observed=[]
        for n in nums:
            batch=base/str(n)
            meta=ev.load(batch/'batch.json')
            m=ev.load(batch/'manifest.json')
            with tempfile.TemporaryDirectory() as tmp:
                case=Path(tmp)/'case'
                configure(case,n,stage,{'A':5,'B':1,'C':4}[stage],int(stage=='C'))
                ref=ev.plan(case)
            assert ev.digest(ev.dump({k:v for k,v in m.items() if k!='inputDigest'}).encode())==m['inputDigest']
            for k in ('task','source','guidance','experiment','revision','order'):
                assert m[k]==ref[k],(n,k)
            assert m['project']|{'environment':ref['project']['environment']}==ref['project']
            assert m['mock'] is None and m['runner']==meta['runner']
            assert meta['version']==CFG['version'] and meta['git']==pins[str(n)]['git']
            assert meta['revision']==pins[str(n)]['text'] and meta['order']==m['order']
            assert meta['criteria']==m['task']['private']['criteria'] and meta['prompt']==m['task']['public']
            assert meta['guidanceDigest']==ev.digest(m['guidance'].encode())
            assert meta['evaluators']=={b['id']:b['version'] for b in m['task']['private']['evaluators']}
            assert m['experiment']['budget']['seconds']==m['project']['budget']['seconds']==meta['timeoutSeconds']==600
            sig={k:v for k,v in meta.items() if k not in ('runner','order')}
            assert versions.setdefault(n,sig)==sig
            assert meta['runner']==(compat['currentRunner'] if stage=='C' else compat['prior'][n-1]['runner'])
            rows=aggregate.read_batch(batch,meta,SMOKE)
            for i,row in enumerate(rows,1):
                d=batch/str(i)
                r,x,a=[ev.load(d/f) for f in ['result.json','execution.json','agent.json']]
                key=tuple(row['key'])
                assert key not in keys and prior[key]==ev.digest((d/'result.json').read_bytes())
                keys.add(key)
                observed.append(list(key))
                assert x['runKey']==row['key'] and x['status']==r['executionStatus']==a['status']=='completed'
                assert a['exitCode']==x['exitCode']==0 and a['events'].count('turn.started')==a['events'].count('turn.completed')==1
                cmd=a['command']
                workspace=cmd[cmd.index('--cd')+1]
                assert workspace not in workspaces
                workspaces.add(workspace)
                assert r['agent']=='codex@0.175.0' and r['model']==cmd[cmd.index('--model')+1]=='gpt-6.2-sol'
                assert cmd[-len(meta['flags'])-1:-1]==meta['flags'] and 'model_reasoning_effort="medium"' in cmd
                assert '--ephemeral' in cmd and 'read-only' in cmd and a['durationSeconds']<=600
                assert r['configuration']['contextFiles']==(['guidance/AGENTS.md'] if key[2]=='guided' else [])
                delta=ev.load(d/'changes.json')
                assert sorted(delta)==r['changedFiles'] and ev.scope_violations(m['project']['permissions'],m['source'],delta)==r['prohibited']
                facts={}
                for f in r['findings']:
                    raw=ev.load(d/f['evidence'][0]['uri'])
                    cid=f['criterionId']
                    if cid=='scope':
                        val=not r['prohibited']
                    else:
                        c=raw['command']
                        assert c[c.index('--network')+1]=='none' and c.count('--mount')==1 and '--read-only' in c
                        assert '--cap-drop=ALL' in c and '--security-opt=no-new-privileges' in c and not c[c.index('--user')+1].startswith('0:')
                        assert m['project']['environment']['image'] in c
                        val=raw['observation']
                    assert raw['exitCode']==0 and f['status']=={True:'pass',False:'fail',None:'error'}[val]
                    facts[cid]=val
                spec=m['task']['private']
                assert set(facts)==set(meta['evaluators'])
                assert sorted(c for c in spec['criticalFailures'] if facts[c] is False)==r['criticalFailures']
                assert r['acceptance']==('accepted' if all(facts[c['id']] for c in spec['criteria'] if c['mandatory']) else 'rejected')
                hashes+=len(r['evidence'])+len(x['logs'])+len(x['artifacts'])+sum(len(f['evidence']) for f in r['findings'])
                wall=(datetime.fromisoformat(x['endedAt'])-datetime.fromisoformat(x['startedAt'])).total_seconds()
                row.update(classification='comparable',wallSeconds=wall,wallComparable=abs(wall-x['durationSeconds'])<3,
                           stage=stage,image=m['project']['environment']['image'],manifest=str((batch/'manifest.json').relative_to(SMOKE)),
                           first=i%2==1,diagnostics=ev.load(d/'diagnostics.json') if (d/'diagnostics.json').exists() else None)
                records.append(row)
        assert scheduled['order']==observed and scheduled['planned']==len(observed)
    assert len(keys)==len(prior)==50 and hashes==saved['verification']['matchedReferences']
    for p in sorted(SMOKE.glob('EXP-SPRING-001*')):
        m=ev.load(p/'manifest.json')
        for i,key in enumerate(m['order'],1):
            d=p/str(i)
            r=ev.load(d/'result.json')
            x=ev.load(d/'execution.json')
            for ref in r['evidence']+x['artifacts']+x['logs']+[v for f in r['findings'] for v in f['evidence']]:
                assert ev.digest((d/ev.relative(ref['uri'])).read_bytes())==ref['sha256']
            assert r['runKey']==key==x['runKey']
            pilots.append(dict(folder=str(d.relative_to(SMOKE)),key=key,model=r['model'],status=r['executionStatus'],
                    outcome=r['acceptance'],classification='inconclusive' if r['acceptance']=='inconclusive' else 'non-comparable',
                    reason='Separate pilot outside the prespecified schedule; model turn failed' if r['acceptance']=='inconclusive'
                    else 'Earlier fixed-order pilot outside the prespecified fresh cohort'))
    return dict(rows=records,pilots=pilots,references=hashes,conditions=versions)


def fraction(a,b):
    return a/b if b else None


def metrics(rows):
    s=aggregate.stats(rows)
    s.update(valid=len(rows),planned=len(rows),conventionViolations=sum(len(r['conventionViolations']) for r in rows),
             observedExisting=sum(r['checks']['existing'] in ('pass','fail') for r in rows),
             retries=sum(r['retries'] for r in rows),humanIntervention=None,integrityViolations=None,unnecessaryModifications=None)
    for key in ['criticalAttempts','timeouts','agentFailures','infrastructureFailures','evaluatorFailures','inconclusive']:
        s[key+'Rate']=fraction(s[key],s['attempted'])
    s['regressionRate']=fraction(s['regressions'],s['observedExisting'])
    s['rules']={}
    for rule in sorted({k for r in rows for k in r['checks']}):
        vals=[r['checks'][rule] for r in rows if rule in r['checks']]
        obs=vals.count('pass')+vals.count('fail')
        s['rules'][rule]=dict(passed=vals.count('pass'),failed=vals.count('fail'),unavailable=len(vals)-obs,
                              rate=fraction(vals.count('pass'),obs))
    s['architectureByRun']=[fraction(list(r['architecture'].values()).count('pass'),
                                    sum(v in ('pass','fail') for v in r['architecture'].values())) for r in rows]
    return s


def analyze(records):
    groups={}
    pairs=defaultdict(dict)
    for r in records:
        pairs[(r['key'][0],r['key'][3])][r['variant']]=r
    assert len(pairs)==25 and all(len(p)==2 for p in pairs.values())
    for task in sorted({r['task'] for r in records})+['All']:
        subset=[r for r in records if task=='All' or r['task']==task]
        group={v:metrics([r for r in subset if r['variant']==v]) for v in ARMS}
        def values(s):
            return dict(acceptancePP=s['acceptanceRate']*100,functionalPP=s['functional']['rate']*100,
                        architecturePP=s['architecture']['rate']*100,criticalPP=s['criticalAttemptsRate']*100,
                        regressionsPP=s['regressionRate']*100,medianSeconds=s['durationSeconds']['median'],
                        minSeconds=s['durationSeconds']['min'],maxSeconds=s['durationSeconds']['max'],
                        medianTotalSeconds=s['totalSeconds']['median'],tokens=s['tokens'],prohibited=s['prohibited'],
                        rejected=s['rejected'],accepted=s['accepted'],critical=s['criticalAttempts'],cost=s['costUsd'])
        a,b=[values(group[v]) for v in ARMS]
        group['delta']={k:None if None in (a[k],b[k]) else b[k]-a[k] for k in a}
        groups[task]=group
    bytask=defaultdict(list)
    for pair in pairs.values():
        a,b=[pair[v] for v in ARMS]
        bytask[a['task']].append(int(b['outcome']=='accepted')-int(a['outcome']=='accepted'))
    rng=Random(20261214)
    estimates=sorted(100*mean(mean(rng.choices(vals,k=len(vals))) for vals in bytask.values()) for _ in range(10000))
    macro={v:mean(groups[k][v]['architecture']['rate'] for k in bytask) for v in ARMS}
    return dict(groups=groups,taskWeightedArchitecture=macro,pairedDifferences=bytask,
                bootstrap95PP=[estimates[249],estimates[9749]],seed=20261214,
                method='Percentile bootstrap of 10000 resamples of matched repetitions within each fixed task; equal task weights')
