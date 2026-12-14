"""Stage independent Spring cases for the existing one-task runner."""
import argparse
import sys
import shutil
import subprocess
import tempfile
from pathlib import Path

from launch import copy_starter, ROOT, GROUPS, revision, stage, image
from private.diagnostics import observer, SOURCE
import evaluate as ev

DATA = ROOT/'dataset'
PRIVATE = ROOT/'private'/'dataset'
CFG = ev.load(DATA/'config.json')
MAIN = 'src/main/java/com/example/product/'
TEST = 'src/test/java/com/example/product/'
MODEL = CFG['model']


def starter(n, dest):
    copy_starter(ROOT/'source',dest)
    case = DATA/str(n)
    if n in (3,5):
        props=dest/'src/main/resources/application.properties'
        props.write_text(props.read_text().replace('spring.datasource.url=jdbc:h2:mem:products','spring.datasource.generate-unique-name=true'))
    if (case/'seed.sql').exists():
        with (dest/'src/main/resources/data.sql').open('a') as f:
            f.write((case/'seed.sql').read_text())
    if n == 4:
        shutil.copy(case/'Catalog.java',dest/MAIN)
        shutil.copy(case/'CatalogTest.java',dest/TEST)
    return revision(dest)


def configure(case, n, label, repetitions, offset=0):
    case.mkdir()
    commit = stage(case,MODEL)
    groups = GROUPS.copy()
    exp = ev.load(case/'experiment.json')
    exp.update(id=f'EXP-SPRING-{label}-{n:03}',repetitions=repetitions,seed=CFG['seed']+n+offset)
    if n != 1:
        task = ev.load(case/'task.json')
        project = ev.load(case/'project.json')
        spec = CFG['tasks'][str(n)]
        exp['objective']='Measure the effect of the same repository guidance on '+spec['category']
        task.update(id=f'EVAL-SPRING-{n:03}',category=spec['category'],difficulty=spec['difficulty'])
        exp['taskIds']=[task['id']]
        commit=starter(n,case/'starter')
        shutil.copytree(case/'starter'/'src',case/'source'/'src',dirs_exist_ok=True)
        sha='sha256:'+ev.digest(ev.dump(ev.snapshot(case/'source')).encode())
        task['start']['revision']=project['repository']['revision']=sha
        project['commands']['probe'].append(str(n))
        public=task['public']
        if n==4:
            project['permissions'].append(MAIN+'Catalog.java')
            public['prohibited'][0]='Changing existing files except Catalog.java'
        public.update(description=spec['description'],allowed=project['permissions'],
                      requirements=spec['requirements']+['Add automated tests. Preserve existing tests and unrelated behavior.'])
        arch={'noDirect':'No storage dependency on endpoint fields or constructor',
              'injection':'No injected fields in application components',
              'serviceConstructor':'Endpoint constructor takes a service dependency'}
        if n==2:
            arch['record']='Actual creation response body is a record'
        groups.update(functional=list(spec['checks']),architecture=list(arch))
        common={'scope':'Only permitted Java changes','compile':'Production and tests compile',
                'existing':'All original tests pass','newTests':'Discover and pass new tests'}
        checks=common|spec['checks']|arch
        task['private']={
            'criteria':[dict(id=k,statement=v,mandatory=k not in arch) for k,v in checks.items()],
            'criticalFailures':['scope','compile','existing',*spec['checks']],
            'evaluators':[dict(id=k,version='2',kind='command',criterionIds=[k],
                               source='scope' if k=='scope' else 'probe') for k in checks]}
        ev.save(case/'project.json',project)
        ev.save(case/'task.json',task)
    ev.save(case/'experiment.json',exp)
    plan=ev.plan(case)
    pin=ev.load(DATA/'revisions.json')[str(n)]
    ev.require(commit==pin['git'] and plan['revision']==pin['text'],'fixture drift')
    return dict(task=plan['task']['id'],git=commit,groups=groups,order=plan['order'],
                description=plan['task']['public']['description'],version=CFG['version'])


def build(case,n,*,revision_hook=None):
    if n==1 and revision_hook is None:
        image(case,case)
        return
    ctx=case/'build-context'
    copy_starter(ROOT/'source',ctx/'source')
    copy_starter(case/'starter' if n!=1 else ROOT/'source',ctx/'starter')
    dest=ctx/'private'
    dest.mkdir()
    shutil.copy(PRIVATE/'Dockerfile',ctx)
    shutil.copy(PRIVATE/'DatasetProbe.java',dest)
    probe=(ROOT/'private/Probe.java').read_text()
    if n==4:
        selector='builder.selectors(DiscoverySelectors.selectClass(root+"ProductApplicationTest"));'
        ev.require(selector in probe,'test selector changed')
        probe=probe.replace(selector,selector+'\n'+selector.replace('ProductApplicationTest','CatalogTest'))
        probe=probe.replace('!s.equals(root+"ProductApplicationTest")','!s.equals(root+"ProductApplicationTest") && !s.equals(root+"CatalogTest")')
    (dest/'Probe.java').write_text(probe)
    script=(ROOT/'private/check.sh').read_text()
    ev.require(" Probe ||" in script,'probe command changed')
    (dest/'check.sh').write_text(script.replace(' Probe ||',' DatasetProbe "$1" ||'))
    if revision_hook:
        revision_hook(dest)
    iid=case/'image-id'
    subprocess.run(['docker','build','--iidfile',str(iid),str(ctx)],check=True,env=ev.docker_env())
    project=ev.load(case/'project.json')
    project['environment']['image']=iid.read_text().strip()
    ev.save(case/'project.json',project)


def validate(case,n,output):
    from private.dataset.controls import examples
    from private.controls import cases
    m=ev.plan(case)
    m.update(limitations=['Private synthetic control'],uncertainty='No model execution')
    output.mkdir()
    inputs=examples(n,MAIN,TEST,m['source']) if n!=1 else [('starter',{},'ok'),*cases()]
    for name,delta,target in inputs:
        m['mock']=delta
        folder=output/name
        check_details = name in ('positive','compliant')
        r=ev.attempt(m,m['order'][0],folder,ev.mock_adapter,
                     diagnostics=observer(case) if check_details else None)
        if check_details:
            diag=ev.load(folder/'diagnostics.json')
            ev.require(diag['status']=='observed' and all(
                diag[k]['matchesScore'] and diag[k]['passed']>0 for k in ['existing','newTests']),
                'diagnostic replay failed')
        ev.save(folder/'result.json',r)
        statuses={f['criterionId']:f['status'] for f in r['findings']}
        print(n,name,r['acceptance'],[k for k,v in statuses.items() if v!='pass'],flush=True)
        if target is None:
            ok=r['acceptance']=='accepted' and set(statuses.values())=={'pass'}
        else:
            ok=statuses.get(target)=='fail'
            if target in m['task']['private']['criticalFailures']:
                ok=ok and target in r['criticalFailures'] and r['acceptance']=='rejected'
            if name=='starter':
                ok=ok and statuses.get('existing')=='pass' and statuses.get('compile')=='pass'
            if name=='field':
                ok=ok and r['acceptance']=='accepted'
        ev.require(ok,f'control failed: {n}/{name}: {statuses}')
    ev.save(output/'validated.json',dict(kind='synthetic',task=m['task']['id'],
            revision=m['revision'],image=m['project']['environment']['image'],
            controls=sorted(p.name for p in output.iterdir() if p.is_dir())))


def describe(case,meta):
    m=ev.plan(case)
    private=m['task']['private']
    measured=meta['groups']['functional']+meta['groups']['architecture']
    return dict(meta,revision=m['revision'],model=MODEL,reasoning='medium',
                prerequisites={'compile':['existing','newTests',*measured],'existing':measured},
                timeoutSeconds=m['experiment']['budget']['seconds'],
                variants=m['experiment']['variants'],prompt=m['task']['public'],
                evaluators={b['id']:b['version'] for b in private['evaluators']},
                criteria=private['criteria'],criticalFailures=private['criticalFailures'],
                guidanceDigest=ev.digest(m['guidance'].encode()),runner=m['runner'],
                verification=m['project']['commands'])


def signature(meta):
    # Scheduling labels, order and output paths may differ. All measured inputs must match.
    return {k:v for k,v in meta.items() if k not in ('order','folder','manifest')}


# Reviewed change from A/B: post-decision diagnostic callback only. Any other
# version pair requires a new review. All original scoring and runtime pins apply.
POST_SCORE_CHANGE = (
    '93412b67889326887cd1cc89e6f5e68d89105a25b6adc15311e621d09ad4482e',
    '053231ec1dd891faf30c8c3395d8a77359b55e8537284104914a227a16c7cefa',
)


def compatible(old,current):
    previous,planned=signature(old),signature(current)
    if (previous['runner'],planned['runner'])==POST_SCORE_CHANGE:
        return previous.keys()==planned.keys() and all(previous[k]==planned[k] for k in previous if k!='runner')
    return previous==planned


def prior_batch(folder,n,expected):
    import aggregate
    meta=ev.load(folder/'batch.json')
    ev.require(compatible(meta,expected),'conditions changed, cannot reuse '+str(folder))
    manifest=ev.load(folder/'manifest.json')
    label='A' if n==1 else 'B'
    ev.require(manifest['mock'] is None and manifest['experiment']['id']==f'EXP-SPRING-{label}-{n:03}'
               and len(meta['order'])==CFG['repetitions'][label]*2,'expected a complete real A or B batch')
    ev.require(manifest['runner']==meta['runner'] and manifest['revision']==meta['revision']
               and manifest['task']['public']==meta['prompt']
               and manifest['experiment']['variants']==meta['variants']
               and manifest['task']['private']['criteria']==meta['criteria']
               and manifest['project']['commands']==meta['verification']
               and ev.digest(manifest['guidance'].encode())==meta['guidanceDigest'],
               'batch metadata differs from frozen manifest')
    ev.require(sorted(key[2:] for key in meta['order'])==sorted(
        [v,i] for v in ('baseline','guided') for i in range(1,CFG['repetitions'][label]+1)),
        'unpaired prior runs')
    rows=aggregate.read_batch(folder,meta,folder)
    ev.require(all(r['result'] and r['status']=='completed' and not r['failureKinds']
                   and r['outcome']!='inconclusive' for r in rows),
               'incomplete or failed execution batch; retain evidence and review before planning C')
    return meta


def remaining(label,n,prior):
    count=CFG['repetitions'][label]
    if prior:
        ev.require(label=='C' and len(prior['order'])%2==0,'only C can reuse matched pairs')
        count-=len(prior['order'])//2
    ev.require(count>=0,'too many prior results')
    return count


def main():
    import aggregate
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['plan','validate','run'])
    parser.add_argument('stage',choices=list(CFG['stages']))
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--reuse',type=Path,nargs='*',default=[])
    args=parser.parse_args()
    out=args.out.resolve()
    label=args.stage
    ev.require(not out.exists() and out.is_relative_to((ROOT.parent/'smoke').resolve()),
               'use a fresh directory below smoke/')
    ev.require(not args.reuse or label=='C','only C accepts reuse')
    if args.action=='run' and label=='C':
        ev.require(args.reuse and all(any((parent/str(n)/'batch.json').is_file() for parent in args.reuse)
                                      for n in CFG['stages'][label]),'supply comparable A and B batches for C')
    out.mkdir(parents=True,mode=0o700)
    live=args.action!='plan'
    if live:
        home=Path.home()
        context=dict(instructions={p.name:ev.digest(p.read_bytes()) for p in
                    [home/'.codex/AGENTS.md',home/'.codex/AGENTS.override.md'] if p.is_file()},
                    skills=sorted({p.parent.name for base in (home/'.agents/skills',home/'.codex/skills')
                                   for p in base.rglob('SKILL.md')}))
        subprocess.run([sys.executable,'-B','-m','unittest','-q'],cwd=ROOT.parent,check=True)
        mock=ev.run(ROOT.parent/'sample',out/'mock')
        ev.require(all(r['acceptance']=='accepted' for r in mock),'mock failed')
        ev.host_preflight([ROOT.parent,out])
        ev.require(ev.docker_control('context','inspect','--format','{{.Endpoints.docker.Host}}')
                   .startswith('unix:///'),'local Docker required')
    pending=[]
    batches=[]
    with tempfile.TemporaryDirectory(prefix='spring-private-') as tmp:
        for n in CFG['stages'][label]:
            case=Path(tmp)/str(n)
            meta=configure(case,n,label,CFG['repetitions'][label])
            meta=describe(case,meta)
            if live:
                build(case,n)
                ev.run(case,case/'preflight',preflight_only=True)
                iid=ev.load(case/'project.json')['environment']['image']
                meta.update(runtime=ev.docker_control('image','inspect','--format','{{json .RootFS.Layers}}',iid),
                            docker=ev.docker_control('info','--format','{{.ServerVersion}}'),
                            globalContext=context,flags=ev.RESPONSE_FLAGS,python=sys.version,platform=ev.platform.platform(),
                            evaluatorFiles={p.name:ev.digest(p.read_bytes()) for p in
                                (case/'build-context'/'private').iterdir() if p.is_file()})
                validate(case,n,out/f'controls-{n}')
                ev.require(revision(ROOT/'source')==(ROOT/'START').read_text().strip(),'source changed')
            prior=None
            for parent in args.reuse:
                old=parent.resolve()/str(n)
                if not old.is_dir():
                    continue
                ev.require(not prior and live,'reuse requires validated inputs and one previous batch per task')
                prior=prior_batch(old,n,meta)
                batches.append((old,prior))
            reps=remaining(label,n,prior)
            if not reps:
                continue
            if prior:
                exp=ev.load(case/'experiment.json')
                exp.update(repetitions=reps,seed=exp['seed']+len(prior['order'])//2)
                ev.save(case/'experiment.json',exp)
                meta['order']=ev.plan(case)['order']
            pending.append((case,n,meta))
            ev.save(out/f'task-{n}.json',meta)
        total=sum(len(m['order']) for _,_,m in pending)
        plan=dict(stage=label,version=CFG['version'],kind=args.action,planned=total,
                  reused=sum(len(m['order']) for _,m in batches),
                  prior=[str(p) for p,m in batches],order=[k for _,_,m in pending for k in m['order']])
        if label=='C' and args.reuse:
            ev.save(out/'compatibility.json',dict(
                prior=[dict(task=m['task'],path=str(p),verifiedRuns=len(m['order']),runner=m['runner'],
                            originalImage=ev.load(p/'manifest.json')['project']['environment']['image'])
                       for p,m in batches],
                currentRunner=ev.digest(Path(ev.__file__).read_bytes()),
                listener=ev.digest(SOURCE.read_bytes()),observer=ev.digest(Path(sys.modules[observer.__module__].__file__).read_bytes()),
                change='Separate JUnit replay after scoring. No historical diagnostic inference.'))
        ev.save(out/'schedule.json',plan)
        print(plan,flush=True)
        if args.action!='run':
            return
        if label=='C':
            ev.require(total==32 and plan['reused']==18 and len(batches)==5 and
                       all(m['model']=='gpt-6.2-sol' and m['timeoutSeconds']==600 and
                           m['reasoning']=='medium' and len(m['order'])==8 for _,_,m in pending),
                       'unexpected stage C budget')
        confirmation=f'{label} {total}'
        ev.require(input(f'600 seconds per attempt, no cost cap. Type {confirmation} to authorize: ')==confirmation,
                   'not authorized')
        for case,n,meta in pending:
            folder=out/str(n)
            ev.run(case,folder,diagnostics=observer(case))
            ev.save(folder/'batch.json',meta)
            batches.append((folder,meta))
            ev.require(revision(ROOT/'source')==(ROOT/'START').read_text().strip(),'source drift')
        aggregate.publish(batches,out,label,CFG['version'],'real')


if __name__=='__main__':
    main()
