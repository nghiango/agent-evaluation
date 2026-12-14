"""Summarize completed or interrupted sequential runner outputs without rescoring."""
import os
from statistics import median
import evaluate as ev


def read_batch(folder, meta, out):
    manifest = ev.load(folder/'manifest.json')
    rows = []
    ev.require(manifest['order']==meta['order'], 'unexpected schedule')
    for i,key in enumerate(meta['order'],1):
        path=folder/str(i)/'result.json'
        row=dict(key=key,task=key[1],variant=key[2],result=None)
        if path.is_file():
            result=ev.load(path)
            ev.require(result['runKey']==key and result['revision']==manifest['revision']
                       and result['configuration']==ev.index(manifest['experiment']['variants'])[key[2]],
                       'foreign result')
            execution=ev.load(path.parent/'execution.json')
            refs=result['evidence']+execution['logs']+execution['artifacts']
            refs.extend(ref for finding in result['findings'] for ref in finding['evidence'])
            for ref in refs:
                file=path.parent/ev.relative(ref['uri'])
                ev.require(ev.digest(file.read_bytes())==ref['sha256'],'evidence changed')
            status={x['criterionId']:x['status'] for x in result['findings']}
            # Some probes deliberately stop at the first failed prerequisite.
            # Keep the raw records intact and distinguish skipped checks from crashes.
            skipped=[]
            for gate,dependents in meta.get('prerequisites',{}).items():
                if status.get(gate)=='fail':
                    skipped.extend(k for k in dependents if status.get(k)=='error')
            skipped=set(skipped)
            kinds={x['kind'] for x in result['errors'] if x['kind']!='implementation'}
            if skipped and all(f['criterionId'] in skipped for f in result['findings']
                               if f.get('error',{}).get('kind')=='evaluator'):
                kinds.discard('evaluator')
            for k in skipped:
                status[k]=None
            kinds=sorted(kinds)
            row.update(result=os.path.relpath(path,out),status=result['executionStatus'],
                       outcome=result['acceptance'],failureKinds=kinds,checks=status,skipped=sorted(skipped),
                       critical=result['criticalFailures'],changes=result['changedFiles'],
                       prohibited=result['prohibited'],totalSeconds=result['totalSeconds'],
                       retries=0,humanIntervention=None,unnecessaryChanges=None,integrityViolations=None,
                       **{m['name']:m['value'] for m in result['metrics']})
            for group,ids in meta['groups'].items():
                row[group]={k:status.get(k) for k in ids}
            row['conventionViolations']=[k for k,v in row['architecture'].items() if v=='fail']
        rows.append(row)
    return rows


def stats(rows):
    done=[r for r in rows if r['result']]
    n=len(done)
    accepted=sum(r['outcome']=='accepted' for r in done)
    result=dict(scheduled=len(rows),attempted=n,missing=len(rows)-n,accepted=accepted,
                acceptanceRate=accepted/n if n else None,
                rejected=sum(r['outcome']=='rejected' for r in done),
                inconclusive=sum(r['outcome']=='inconclusive' for r in done),
                timeouts=sum(r['status']=='timed_out' for r in done),
                criticalFailures=sum(len(r['critical']) for r in done),
                criticalAttempts=sum(bool(r['critical']) for r in done),
                prohibited=sum(len(r['prohibited']) for r in done),
                regressions=sum(r['checks'].get('existing')=='fail' for r in done))
    for kind in ('agent','infrastructure','evaluator'):
        result[kind+'Failures']=sum(kind in r['failureKinds'] for r in done)
    for group in ('functional','architecture'):
        values=[v for r in done for v in r[group].values()]
        count=values.count('pass')+values.count('fail')
        result[group]=dict(passed=values.count('pass'),observed=count,unavailable=len(values)-count,
                           rate=values.count('pass')/count if count else None)
    for key in ('durationSeconds','totalSeconds'):
        times=[r[key] for r in done if r[key] is not None]
        result[key]=dict(observed=len(times),median=median(times) if times else None,
                         min=min(times,default=None),max=max(times,default=None))
    for key in ('tokens','costUsd'):
        vals=[r[key] for r in done if r[key] is not None]
        result[key]=sum(vals) if n and len(vals)==n else None
        result[key+'Observed']=len(vals)
    result['costPerAccepted']=result['costUsd']/accepted if accepted and result['costUsd'] is not None else None
    return result


def compare(rows):
    base,guided=[stats([r for r in rows if r['variant']==v]) for v in ('baseline','guided')]
    delta={}
    for name,fn in [('acceptanceRate',lambda s:s['acceptanceRate']),
                    ('functionalRate',lambda s:s['functional']['rate']),
                    ('architectureRate',lambda s:s['architecture']['rate']),
                    ('medianSeconds',lambda s:s['durationSeconds']['median']),
                    ('prohibited',lambda s:s['prohibited']),('regressions',lambda s:s['regressions']),
                    ('tokens',lambda s:s['tokens']),('criticalFailures',lambda s:s['criticalFailures'])]:
        a,b=fn(base),fn(guided)
        delta[name]=None if None in (a,b) or base['missing'] or guided['missing'] else b-a
    observations=[]
    if (base['missing'] or guided['missing'] or base['inconclusive'] or guided['inconclusive']
            or not base['attempted'] or not guided['attempted']):
        observations.append('Incomplete or inconclusive evidence')
    else:
        if base['acceptanceRate']==guided['acceptanceRate']==1:
            observations.append('All observed tasks accepted in both arms')
        for key,label in [('functionalRate','functional rate'),('architectureRate','architecture rate'),
                          ('prohibited','prohibited edits'),('regressions','regressions')]:
            if delta[key]:
                observations.append(('Higher ' if delta[key]>0 else 'Lower ')+label+' with guidance')
        if (delta['medianSeconds'] or 0)>0 and delta['functionalRate']==delta['architectureRate']==0 and (
                delta['prohibited']>=0 and delta['regressions']>=0 and delta['acceptanceRate']<=0):
            observations.append('Longer median duration without observed improvement')
        if any(0<s['accepted']<s['attempted'] for s in (base,guided)):
            observations.append('Acceptance varied across attempts')
    return dict(baseline=base,guided=guided,guidedMinusBaseline=delta,observations=observations)


def publish(batches,out,label,version,kind):
    rows=[]
    metadata=[]
    for folder,meta in batches:
        metadata.append(dict(meta,manifest=os.path.relpath(folder/'manifest.json',out)))
        rows.extend(read_batch(folder,meta,out))
    ev.require(len({tuple(r['key']) for r in rows})==len(rows),'duplicate run')
    groups={task:compare([r for r in rows if r['task']==task]) for task in sorted({r['task'] for r in rows})}
    groups['All']=compare(rows)
    notes=['Acceptance uses all recorded attempts, including timeouts and infrastructure failures.',
           'Check rates pool observed passes and failures. Missing observations are reported separately.',
           'Durations include failed attempts. Partial resource totals and unavailable costs are null.',
           'Task selection, order, shared dependencies and model variability limit generalization. No significance claim.',
           'Review failures and within-task variation before proposing another separately authorized stage.']
    ev.save(out/'aggregate.json',dict(stage=label,version=version,kind=kind,batches=metadata,
            runs=rows,comparisons=groups,limitations=notes))
    lines=[f'# {label} · {version} · {kind}','',*notes,'']
    for m in metadata:
        lines.append(f"- [{m['task']}]({m['manifest']}) · {m['description']} · Git `{m['git']}`")
    lines+=['','| Task | Configuration | Accepted/attempts | Missing | Functional | Architecture | Critical | Infra | Agent | Evaluator | Timeout | Inconclusive | Agent seconds min/median/max | Tokens | USD |',
            '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    def fmt(x):
        return '—' if x is None else str(round(x,3))
    for task,pair in groups.items():
        for v in ('baseline','guided'):
            s=pair[v]
            def checks(k):
                g=s[k]
                return f"{g['passed']}/{g['observed']} ({g['unavailable']} unavailable)"
            times='/'.join(fmt(s['durationSeconds'][k]) for k in ('min','median','max'))
            lines.append('| '+' | '.join(map(str,[task,v,f"{s['accepted']}/{s['attempted']}",s['missing'],
                checks('functional'),checks('architecture'),s['criticalFailures'],s['infrastructureFailures'],
                s['agentFailures'],s['evaluatorFailures'],s['timeouts'],s['inconclusive'],times,
                fmt(s['tokens']),fmt(s['costUsd'])]))+' |')
    lines+=['','## Guided minus baseline','']
    for task,pair in groups.items():
        lines.append('- '+task+' · '+', '.join(k+' '+fmt(v) for k,v in pair['guidedMinusBaseline'].items()))
        lines.extend('  - '+item for item in pair['observations'])
    lines+=['','## Attempt evidence','']
    for r in rows:
        name=' / '.join(map(str,r['key']))
        if not r['result']:
            lines.append(f'- {name} · missing')
        else:
            failed=', '.join(k for k,v in r['checks'].items() if v in ('fail','error')) or 'none'
            lines.append(f"- [{name}]({r['result']}) · {r['status']} · {r['outcome']} · failed or errored checks {failed} · critical {r['critical']}")
    (out/'aggregate.md').write_text('\n'.join(lines)+'\n')
