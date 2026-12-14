"""Recheck historical private controls on pinned images. No model calls."""
import tempfile
from pathlib import Path
from dataset import configure,ev,ROOT
from private.holdout import details,inventory
from private.calibration import controls
from review_packet import digest
SMOKE=ROOT.parent/'smoke'
PINS={1:'holdout-details-v4',2:'calibration-v3',3:'calibration-v3',4:'calibration-query',5:'calibration-reviewed'}


def run(out):
    out.mkdir(mode=0o700)
    for group,nums in [('holdout',[1,5]),('review',[1,2,3,4,5])]:
        for n in nums:
            pin=ev.load(SMOKE/PINS[n]/str(n)/'plan.json')
            with tempfile.TemporaryDirectory() as tmp:
                case=Path(tmp)/'case'
                configure(case,n,'CHECK',1)
                exp=ev.load(case/'experiment.json')
                exp.update(id=f'CHECK-{group}-{n}',objective='Verify synthetic controls')
                for v in exp['variants']: v.update(agent='mock@1',settings={},model='fixture@1')
                for k,v in [('project',pin['project']),('task',pin['task']),('experiment',exp),('mock',{})]:
                    ev.save(case/(k+'.json'),v)
                m=ev.plan(case)
                m.update(limitations=['Synthetic verification'],uncertainty='Finite controls')
                ev.preflight(m['project']['environment']['image'],['true'])
                dest=out/group/str(n)
                dest.mkdir(parents=True)
                ev.save(dest/'plan.json',dict(pin,runner=m['runner']))
                cases=controls(n,m['source']) if group=='review' else (details() if n==1 else inventory())
                for name,delta,_,reps in cases:
                    d=dest/name
                    d.mkdir()
                    m['mock']=delta
                    ev.save(d/'input.json',dict(delta=delta,targets={},repetitions=reps))
                    for i in range(1,reps+1):
                        folder=d/str(i)
                        r=ev.attempt(m,next(k for k in m['order'] if k[2]==exp['baseline']),folder,ev.mock_adapter)
                        ev.save(folder/'result.json',r)
                        print(group,n,name,i,r['acceptance'],flush=True)


if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]))
