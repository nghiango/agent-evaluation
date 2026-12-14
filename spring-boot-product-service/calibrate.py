"""Offline calibration only. No model adapter is dispatched."""
from pathlib import Path
import argparse
import tempfile
from dataset import ROOT, configure, ev
from private.calibration import controls

HISTORY=ROOT.parent/'smoke'/'real-C'


def run(out,version,selected,only=None,exclude=()):
    out.mkdir(mode=0o700)
    ev.host_preflight([ROOT.parent,out])
    for n in selected:
        with tempfile.TemporaryDirectory() as tmp:
            case=Path(tmp)/'case'
            configure(case,n,'CAL',1)
            project=ev.load(case/'project.json')
            marker=ev.load(HISTORY/f'controls-{n}/validated.json')
            project['environment']['image']=marker['image']
            if version in ('v3','v3.1','v3.2'):
                from private.revised import install
                install(case,project,n,refined=version=='v3.1',reviewed=version=='v3.2')
            ev.save(case/'project.json',project)
            ev.preflight(project['environment']['image'],['true'])
            m=ev.plan(case)
            ev.require(marker['revision']==m['revision'],'fixture drift')
            m.update(limitations=['Provisional synthetic control'],uncertainty='Independent labels pending')
            dest=out/str(n)
            dest.mkdir()
            ev.save(dest/'plan.json',dict(project=project,task=m['task'],runner=m['runner']))
            for name,delta,targets,repeats in controls(n,m['source']):
                if name in exclude or (only and name not in only): continue
                key=dest/name
                key.mkdir()
                m['mock']=delta
                if name=='positive':
                    targets={c['id']:False for c in m['task']['private']['criteria']}
                ev.save(key/'input.json',dict(delta=delta,targets=targets,repetitions=repeats))
                for attempt in range(1,repeats+1):
                    folder=key/str(attempt)
                    r=ev.attempt(m,m['order'][0],folder,ev.mock_adapter)
                    ev.save(folder/'result.json',r)
                    print(n,name,attempt,r['acceptance'],[f['criterionId'] for f in r['findings'] if f['status']=='fail'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('version',choices=['original','v3','v3.1','v3.2'])
    p.add_argument('output',type=Path)
    p.add_argument('--tasks',nargs='+',type=int,default=[2,4,3,5,1])
    p.add_argument('--only',nargs='+')
    p.add_argument('--exclude',nargs='+',default=[])
    a=p.parse_args()
    run(a.output,a.version,a.tasks,a.only,a.exclude)
