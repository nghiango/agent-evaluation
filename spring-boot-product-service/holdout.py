"""Synthetic validation only. No model adapter or account is needed."""
import argparse
from pathlib import Path
import tempfile
from dataset import ROOT,ev,configure,build
from private.revised import split_rubric,split_revision,inventory_revision
from review_packet import digest
from private.holdout import details,inventory


def run(out,n,examples,prior=None):
    old=ev.load(ROOT.parent/'smoke/assessment-human/analysis.json')['original']['cases']
    known={c['sha256'] for c in old}
    dest=out/str(n)
    dest.mkdir(mode=0o700,parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        case=Path(tmp)/'case'
        configure(case,n,'HOLDOUT',1)
        task=ev.load(case/'task.json')
        if n==1:split_rubric(task)
        else:
            for b in task['private']['evaluators']:
                if b['source']=='probe': b['version']='3.2-calibration'
        ev.save(case/'task.json',task)
        exp=ev.load(case/'experiment.json')
        exp['objective']='Validate frozen checks against held-out private synthetic implementations'
        for v in exp['variants']:
            v.update(agent='mock@1',model='fixture@1',settings={})
        ev.save(case/'experiment.json',exp)
        ev.save(case/'mock.json',{})
        project=ev.load(case/'project.json')
        project['commands']['probe']=['@observations','sh','/check.sh',str(n)]
        ev.save(case/'project.json',project)
        m=ev.plan(case)
        ids={c['id'] for c in task['private']['criteria']}
        schedule=[]
        for name,delta,failed,repeats in examples:
            sha=digest(n,delta)
            ev.require(sha not in known and set(failed)<=ids,'overlap or unknown criterion')
            known.add(sha)
            folder=dest/name
            folder.mkdir()
            ev.save(folder/'input.json',dict(delta=delta,targets={k:k in failed for k in sorted(ids)},repetitions=repeats))
            schedule.append(dict(case=name,digest=sha,failed=failed,repetitions=repeats))
        ev.save(dest/'freeze.json',dict(schedule=schedule,task=task,revision=m['revision'],experiment=exp,
            hashes={str(p.relative_to(ROOT.parent)):ev.digest(p.read_bytes()) for p in
                [ROOT.parent/'evaluate.py',ROOT/'holdout.py',ROOT/'private/revised.py',ROOT/'private/holdout.py',
                 ROOT/'private/Probe.java',ROOT/'private/Revised.java',ROOT/'private/dataset/DatasetProbe.java']}))
        if prior:
            old_plan=ev.load(prior/'1/plan.json')
            old_freeze=ev.load(prior/'1/freeze.json')
            current=ev.load(dest/'freeze.json')
            ev.require(n==1 and all(old_freeze[k]==current[k] for k in ('task','revision','schedule','experiment'))
                       and all(current['hashes'][k]==v for k,v in old_freeze['hashes'].items()
                               if not k.endswith('/holdout.py')),'unexpected drift')
            project['environment']=old_plan['project']['environment']
            ev.save(case/'project.json',project)
        else:
            build(case,n,revision_hook={1:split_revision,5:inventory_revision}[n])
        m=ev.plan(case)
        ev.preflight(m['project']['environment']['image'],['true'])
        m.update(limitations=['Synthetic holdout'],uncertainty='Author expectations only')
        ev.save(dest/'plan.json',dict(project=m['project'],task=task,runner=m['runner']))
        for item in schedule:
            key=dest/item['case']
            m['mock']=ev.load(key/'input.json')['delta']
            ev.require(digest(n,m['mock'])==item['digest'],'changed submission')
            for i in range(1,item['repetitions']+1):
                folder=key/str(i)
                r=ev.attempt(m,next(x for x in m['order'] if x[2]==exp['baseline']),folder,ev.mock_adapter)
                ev.save(folder/'result.json',r)
                print(n,key.name,i,r['acceptance'],[f['criterionId'] for f in r['findings'] if f['status']!='pass'],flush=True)


if __name__=='__main__':

    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--recover-details',type=Path)
    args=parser.parse_args()
    run(args.output,1,details(),args.recover_details)
    if not args.recover_details:
        run(args.output,5,inventory())
