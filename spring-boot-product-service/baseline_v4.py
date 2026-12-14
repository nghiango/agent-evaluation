"""Prepare the new pair without inference. Dispatch only on explicit authorization."""
import argparse
import shutil
from pathlib import Path
from dataset import ROOT,ev,stage
from private.revised import split_rubric
from private.controls import SOURCES
from replay import replay

ID='EXP-SPRING-001-V4'
PIN=ROOT.parent/'smoke/holdout-details-v4/1/plan.json'


def configure(case):
    case.mkdir(mode=0o700)
    git=stage(case,'gpt-6.2-sol')
    pin=ev.load(PIN)
    task=ev.load(case/'task.json')
    split_rubric(task)
    ev.require(task==pin['task'],'v4 contract drift')
    ev.save(case/'task.json',task)
    ev.save(case/'project.json',pin['project'])
    exp=ev.load(case/'experiment.json')
    exp.update(id=ID)
    ev.save(case/'experiment.json',exp)
    plan=ev.plan(case)
    ev.require(len(plan['order'])==2 and plan['experiment']['repetitions']==1,'unexpected schedule')
    return dict(git=git,order=plan['order'],revision=plan['revision'],image=plan['project']['environment']['image'],
                runner=plan['runner'],planDigest=ev.digest(ev.dump(plan).encode()),agent=exp['variants'][0]['agent'],
                model=exp['variants'][0]['model'],reasoning='medium',timeout=exp['budget']['seconds'],
                guidanceDigest=ev.digest(plan['guidance'].encode()),flags=ev.RESPONSE_FLAGS,
                promptDigest=ev.digest(ev.dump(task['public']).encode()),costLimit=None)


def check_pair(case,output):
    checks=[]
    for i in (1,2):
        r=replay(case,output/str(i),output/f'replay-{i}')
        checks.append(dict(run=r['originalRunKey'],decision=r['acceptance'],matched=r['matchesOriginal'],
                           sameVerifier=r['sameVerifier'],original=r['originalResultDigest']))
    ev.save(output/'replay.json',checks)
    ev.require(all(c['matched'] and c['sameVerifier'] and c['decision']!='inconclusive' for c in checks),
               'inconclusive or mismatched replay; inspect both sets of findings')
    return checks


def prepare(root):
    root.mkdir(mode=0o700)
    case=root/'case'
    meta=configure(case)
    ev.save(root/'plan.json',meta)
    mock=root/'control'
    shutil.copytree(case,mock)
    exp=ev.load(mock/'experiment.json')
    exp.update(id=ID+'-CONTROL')
    for v in exp['variants']:v.update(agent='mock@1',settings={},model='fixture@1')
    ev.save(mock/'experiment.json',exp)
    ev.save(mock/'mock.json',SOURCES)
    results=ev.run(mock,root/'synthetic')
    ev.require(all(r['acceptance']=='accepted' for r in results),'positive control rejected')
    meta['controlReplays']=check_pair(case,root/'synthetic')
    meta['offlineDocker']=True
    ev.save(root/'controls.json',meta)
    ev.run(case,root/'pair',preflight_only=True)
    meta['hostPreflight']=True
    ev.save(root/'ready.json',meta)


def execute(root):
    meta=ev.load(root/'ready.json')
    case=root/'case'
    m=ev.plan(case)
    ev.require(ev.digest(ev.dump(m).encode())==meta['planDigest'] and meta['flags']==ev.RESPONSE_FLAGS,'configuration drift')
    ev.require(input('Authorize exactly two real executions by typing '+ID+' > ')==ID,'not authorized')
    ev.run(case,root/'pair')
    check_pair(case,root/'pair')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','execute'])
    p.add_argument('folder',type=Path)
    args=p.parse_args()
    (prepare if args.action=='prepare' else execute)(args.folder.resolve())
