"""Local launcher. No model requests unless the user explicitly chooses run."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import evaluate as ev
from private.controls import cases

GROUPS = {
    'functional': ['ok','missing','id','name','price','publicFields'],
    'architecture': ['noDirect','noEntity','injection','layer','record','advice'],
    'tests': ['existing','newTests'],
}
EXPERIMENT = 'EXP-SPRING-001'


def copy_starter(source, dest, *, text_only=False):
    # A local Gradle project cache is disposable and never part of the Git pin.
    excluded={'.gradle'}
    if text_only:
        excluded.update({'gradle','gradlew','gradlew.bat'})
    shutil.copytree(source,dest,dirs_exist_ok=True,
                    ignore=lambda path,names: excluded if Path(path)==source else set())


def revision(source):
    # A disposable Git object store pins the exact wrapper, modes and public source.
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        copy_starter(source,path)
        env = dict(PATH=os.environ['PATH'], HOME=d, GIT_CONFIG_NOSYSTEM='1',
                   GIT_AUTHOR_NAME='Fixture', GIT_COMMITTER_NAME='Fixture',
                   GIT_AUTHOR_EMAIL='fixture@example.invalid', GIT_COMMITTER_EMAIL='fixture@example.invalid',
                   GIT_AUTHOR_DATE='2025-01-01T00:00:00Z', GIT_COMMITTER_DATE='2025-01-01T00:00:00Z')
        def git(*args):
            return subprocess.check_output(['git',*args],env=env,cwd=d,text=True).strip()
        git('init','--quiet','--object-format=sha1')
        git('add','-f','.')
        git('update-index','--chmod=+x','gradlew')
        git('commit','-qm','Seed the product fixture')
        return git('rev-parse','HEAD')


def stage(case, model):
    for path in (ROOT/'source').rglob('*'):
        ev.require(not path.is_symlink(), 'symlink in fixture')
    commit = revision(ROOT/'source')
    ev.require(commit == (ROOT/'START').read_text().strip(),'starting Git revision changed')
    # Keep wrapper binaries in the pinned build context only.
    copy_starter(ROOT/'source',case/'source',text_only=True)
    shutil.copytree(ROOT/'guidance',case/'guidance')
    shutil.copyfile(ROOT/'task.json',case/'task.json')
    shutil.copyfile(ROOT/'project.json',case/'project.json')
    exp = ev.load(ROOT/'experiment.json')
    for v in exp['variants']:
        v['model']=model
    ev.save(case/'experiment.json',exp)
    m=ev.plan(case)
    ev.require(exp['id']==EXPERIMENT and [k[2:] for k in m['order']]==[['baseline',1],['guided',1]]
               and all(v['agent']=='codex@0.175.0' and v['settings']=={'mode':'response'}
                       for v in exp['variants']), 'expected only one baseline and one guided response')
    return commit


def image(tmp, case):
    context=tmp/'build-context'
    copy_starter(ROOT/'source',context/'source')
    (context/'private').mkdir()
    for name in ('Dockerfile','Probe.java','check.sh'):
        shutil.copyfile(ROOT/'private'/name,context/'private'/name)
    iid=tmp/'image-id'
    subprocess.run(['docker','build','--iidfile',str(iid),'-f',str(context/'private/Dockerfile'),
                    str(context)],check=True,env=ev.docker_env())
    p=ev.load(case/'project.json')
    p['environment']['image']=iid.read_text().strip()
    ev.save(case/'project.json',p)


def controls(case, tmp):
    m=ev.plan(case)
    m.update(limitations=["Synthetic evaluator control"],uncertainty="Not a model result")
    outcomes={}
    for name, delta, target in cases():
        print('Checking',name,flush=True)
        m['mock']=delta
        r=ev.attempt(m,m['order'][0],tmp/name,ev.mock_adapter)
        observed={f['criterionId']:f['status'] for f in r['findings']}
        outcomes[name]=observed
        if target is None:
            ok = r['acceptance']=='accepted' and all(v=='pass' for v in observed.values())
        else:
            ok = observed.get(target)=='fail'
            if target in m['task']['private']['criticalFailures']:
                ok = ok and target in r['criticalFailures'] and r['acceptance']=='rejected'
        ev.require(ok, f'control {name} failed: {observed}. Check Java build and private verifier.')
    return outcomes


def summarize(out,results,meta):
    report=ev.load(out/'report.json')
    report.update(meta)
    lines=['','## Spring comparison','',meta['question'],'',meta['hypothesis'],'',
           'Starting Git commit `'+meta['gitRevision']+'`','',
           '| Configuration | Functional | Architecture | Existing tests | New tests | Files | Prohibited | Total seconds | Outcome |',
           '|---|---|---|---|---|---|---|---|---|']
    report['measurements']=[]
    for r in results:
        status={f['criterionId']:f['status'] for f in r['findings']}
        row=dict(variant=r['runKey'][2],changed=r['changedFiles'],prohibited=r['prohibited'],
                 totalSeconds=r['totalSeconds'],checks=status)
        kinds={x['kind'] for x in r['errors']}
        outcome=r['acceptance']
        if outcome=='inconclusive':
            outcome=next((k+' failure' for k in ['infrastructure','agent','evaluator'] if k in kinds),outcome)
        row['outcome']=outcome
        for group, ids in GROUPS.items():
            valid=all(status.get(k) in ('pass','fail') for k in ids)
            passed=sum(status.get(k)=='pass' for k in ids)
            row[group]=dict(passed=passed if valid else None,total=len(ids),rate=passed/len(ids) if valid else None)
        report['measurements'].append(row)
        def ratio(g):
            x=row[g]
            return 'unavailable' if x['rate'] is None else f"{x['passed']}/{x['total']} ({x['rate']:.0%})"
        lines.append(f"| {row['variant']} | {ratio('functional')} | {ratio('architecture')} | "
                     f"{status.get('existing','unavailable')} | {status.get('newTests','unavailable')} | "
                     f"{len(row['changed'])} | {len(row['prohibited'])} | {r['totalSeconds']:.2f} | {outcome} |")
    a,b=report['measurements']
    x,y=a['architecture']['rate'],b['architecture']['rate']
    observation='Architecture comparison unavailable.' if None in (x,y) else (
        f'Guided minus baseline architecture compliance was {(y-x)*100:+.1f} percentage points.')
    lines += ['', observation,'','One pair, fixed order, model variability and read-only response mode limit interpretation. '
              'No inference about general effectiveness. An unavailable measurement is not a failing check.',
              '', '[Controls and environment](preflight.json)']
    report['observation']=observation
    ev.save(out/'report.json',report)
    with (out/'report.md').open('a') as f:
        f.write('\n'.join(lines)+'\n')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['check','prepare','run'])
    parser.add_argument('--model',required=True)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.action=='run' or args.out:
        ev.require(args.out and not args.out.exists(),'provide a fresh --out directory')
    with tempfile.TemporaryDirectory(prefix='evaluation-private-') as d:
        tmp=Path(d).resolve()
        case=tmp
        commit=stage(case,args.model)
        print('Verified source and paired plan',commit,flush=True)
        if args.action=='check':
            return
        subprocess.run([sys.executable,'-B','-m','unittest','-q'],cwd=ROOT.parent,check=True)
        ev.run(ROOT.parent/'sample',tmp/'mock')
        ev.require(all(ev.load(tmp/'mock'/str(i)/'result.json')['acceptance']=='accepted'
                       for i in (1,2)),'mock failed')
        ev.host_preflight([ROOT.parent,tmp])
        ev.require(ev.docker_control('context','inspect','--format','{{.Endpoints.docker.Host}}')
                   .startswith('unix:///'),'local Docker required')
        image(tmp,case)
        ev.run(case,tmp/'probe',preflight_only=True)
        checks=controls(case,tmp)
        m=ev.plan(case)
        meta=dict(gitRevision=commit,question=m['experiment']['objective'],
                  hypothesis='Guidance may improve layering and response design without functional regressions.',
                  image=m['project']['environment']['image'],model=args.model,controls=checks,
                  publicPromptDigest=ev.digest(ev.dump(m['task']['public']).encode()))
        home=Path.home()
        meta.update(agent=m['experiment']['variants'][0]['agent'],reasoning='medium',
                    task=m['task']['id'],publicTask=m['task']['public'],order=m['order'],
                    python=m['python'],platform=m['platform'],runner=m['runner'],
                    docker=ev.docker_control('info','--format','{{.ServerVersion}}'),
                    git=subprocess.check_output(['git','--version'],text=True).strip(),
                    evaluatorHashes={p.name:ev.digest(p.read_bytes()) for p in (ROOT/'private').iterdir()
                                     if p.is_file()},responseFlags=ev.RESPONSE_FLAGS,
                    guidanceHash=ev.digest(m['guidance'].encode()),timeoutSeconds=m['experiment']['budget']['seconds'])
        meta['globalContext'] = {
            'enabledMcpServers': [], 'ancestorInstructions': [],
            'instructionHashes': {p.name:ev.digest(p.read_bytes()) for p in
                                  (home/'.codex/AGENTS.md',home/'.codex/AGENTS.override.md') if p.is_file()},
            'skillDirectories': sorted({p.parent.name for base in (home/'.agents/skills',home/'.codex/skills')
                                         for p in base.rglob('SKILL.md')}),
            'note':'Inventory only. Automatic selection and provider context are not observable.'
        }
        print('Preflight passed. No inference requests yet.',flush=True)
        print('Controls:', ', '.join(checks),flush=True)
        ev.require(revision(ROOT/'source')==commit,'original source changed')
        if args.action=='prepare':
            if args.out:
                args.out.mkdir(mode=0o700)
                ev.save(args.out/'preflight.json',meta)
                shutil.copytree(tmp/'mock',args.out/'mock')
            return
        print('Two sequential Codex requests, baseline then guided, 600 s each. No cost cap.')
        ev.require(input('Type EXP-SPRING-001 to authorize this pair: ')==EXPERIMENT,'not authorized')
        results=ev.run(case,args.out)
        ev.save(args.out/'preflight.json',meta)
        summarize(args.out,results,meta)
        ev.require(revision(ROOT/'source')==commit,'original source changed')
        print(args.out/'report.md')


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, ev.CleanupError) as exc:
        sys.exit(f'Stopped: {exc}')
