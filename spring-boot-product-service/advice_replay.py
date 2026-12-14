"""Replay two reviewed inputs against the same held-out image, outside the validation set."""
import argparse
import tempfile
from pathlib import Path
from dataset import ROOT,ev,configure
from private.revised import split_rubric
from review_packet import digest


def replay(source,out):
    plan=ev.load(source/'1/plan.json')
    frozen=ev.load(source/'1/freeze.json')
    with tempfile.TemporaryDirectory() as tmp:
        case=Path(tmp)/'case'
        configure(case,1,'REPLAY',1)
        task=ev.load(case/'task.json')
        split_rubric(task)
        ev.require(task==plan['task']==frozen['task'],'rubric drift')
        exp=frozen['experiment']
        exp.update(id='EXP-SPRING-ADVICE-REPLAY',objective='Replay known advice controls')
        ev.save(case/'experiment.json',exp)
        ev.save(case/'mock.json',{})
        ev.save(case/'task.json',task)
        ev.save(case/'project.json',plan['project'])
        m=ev.plan(case)
        ev.require(m['revision']==frozen['revision'] and m['runner']==plan['runner'],'fixture drift')
        ev.preflight(m['project']['environment']['image'],['true'])
        m.update(limitations=['Previously reviewed synthetic input'],uncertainty='Split labels are inferred')
        dest=out/'1'
        dest.mkdir(mode=0o700,parents=True)
        ev.save(dest/'plan.json',plan)
        known=ev.load(ROOT.parent/'smoke/assessment-human/analysis.json')['original']['cases']
        for name,control,failures in [('T1-03','missing',['missing','central404']),('T1-13','advice',['restAdvice'])]:
            old=next(c for c in known if c['task']==1 and c['case']==control)
            m['mock']=ev.load(ROOT.parent/'smoke/calibration-original/1'/control/'input.json')['delta']
            ev.require(digest(1,m['mock'])==old['sha256'],'replay drift')
            folder=dest/name
            folder.mkdir()
            ev.save(folder/'input.json',dict(delta=m['mock'],repetitions=1,targets={
                c['id']:c['id'] in failures for c in task['private']['criteria']}))
            r=ev.attempt(m,next(k for k in m['order'] if k[2]==exp['baseline']),folder/'1',ev.mock_adapter)
            ev.save(folder/'1/result.json',r)
            print(name,r['acceptance'],[f['criterionId'] for f in r['findings'] if f['status']!='pass'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    replay(args.source,args.out)
