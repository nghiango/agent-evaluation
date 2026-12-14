"""Continue a verified Stage C schedule only at a whole-task boundary."""
import sys
import tempfile
from pathlib import Path
from dataset import (ROOT, CFG, MODEL, configure, describe, ev, prior_batch, revision, observer, SOURCE)
import aggregate


def resume(out):
    plan=ev.load(out/'schedule.json')
    checks=ev.load(out/'compatibility.json')
    ev.require(plan['kind']=='run' and plan['stage']=='C' and plan['planned']==32 and
               plan['reused']==18 and len(plan['order'])==32 and MODEL=='gpt-6.2-sol','wrong stage')
    ev.require(checks['listener']==ev.digest(SOURCE.read_bytes()) and
               checks['observer']==ev.digest(Path(sys.modules[observer.__module__].__file__).read_bytes()),
               'diagnostics changed')
    ev.host_preflight([ROOT.parent,out])
    home=Path.home()
    context=dict(instructions={p.name:ev.digest(p.read_bytes()) for p in
            [home/'.codex/AGENTS.md',home/'.codex/AGENTS.override.md'] if p.is_file()},
            skills=sorted({p.parent.name for base in (home/'.agents/skills',home/'.codex/skills')
                           for p in base.rglob('SKILL.md')}))
    # The CLI regenerates its system cache at startup. Confirm the exact bundle
    # in a credential-free temporary home without making an inference request.
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        (base/'temp').mkdir()
        ev.subprocess.run(['codex',*ev.RESPONSE_FLAGS,'debug','prompt-input','inventory'],
            env=dict(PATH=ev.os.environ['PATH'],HOME=tmp,CODEX_HOME=str(base/'temp')),
            cwd=tmp,check=True,capture_output=True,timeout=20)
        def bundle(root):
            return {p.parent.name:ev.digest(p.read_bytes()) for p in root.glob('*/SKILL.md')}
        system=bundle(home/'.codex/skills/.system')
        ev.require(system and system==bundle(base/'temp/skills/.system'),'unexpected system bundle')
    original=ev.load(out/'task-2.json')['globalContext']
    expected=dict(original,skills=[s for s in original['skills'] if s!='match-settings-to-the-task'])
    ev.require(context==expected and 'match-settings-to-the-task' not in system,
               'unexpected context change')
    batches=[]
    pending=[]
    done=[]
    with tempfile.TemporaryDirectory(prefix='spring-private-') as temp:
        for n in CFG['stages']['C']:
            old=ROOT.parent/'smoke'/('real-A' if n==1 else 'real-B')/str(n)
            meta=ev.load(old/'batch.json' if n==1 else out/f'task-{n}.json')
            batches.append((old,prior_batch(old,n,meta)))
            if n==1:
                continue
            case=Path(temp)/str(n)
            current=describe(case,configure(case,n,'C',4,offset=1))
            ev.require(all(meta[k]==v for k,v in current.items()) and meta['timeoutSeconds']==600
                       and meta['flags']==ev.RESPONSE_FLAGS and meta['globalContext']==original
                       and meta['python']==sys.version and meta['platform']==ev.platform.platform()
                       and meta['docker']==ev.docker_control('info','--format','{{.ServerVersion}}'),
                       'schedule or conditions changed')
            validated=ev.load(out/f'controls-{n}/validated.json')
            iid=validated['image']
            ev.require(validated['revision']==meta['revision'] and validated['task']==meta['task']
                       and ev.docker_control('image','inspect','--format','{{json .RootFS.Layers}}',iid)==meta['runtime'],
                       'verifier changed')
            project=ev.load(case/'project.json')
            project['environment']['image']=iid
            ev.save(case/'project.json',project)
            folder=out/str(n)
            if folder.exists():
                ev.require(not pending and ev.load(folder/'batch.json')==meta and
                           all(r['result'] for r in aggregate.read_batch(folder,meta,out)),
                           'partial or unordered batch; never rerun')
                done.extend(meta['order'])
                batches.append((folder,meta))
            else:
                ev.run(case,case/'preflight',preflight_only=True)
                pending.append((case,folder,meta))
        todo=[k for _,_,m in pending for k in m['order']]
        ev.require(done and todo and done+todo==plan['order'],'schedule mismatch')
        print('Completed',len(done),'unstarted',len(todo),flush=True)
        ev.require(input('Confirm remaining count: ')==str(len(todo)),'stopped')
        ev.save(out/f'continuation-{len(done)}.json',dict(completed=done,remaining=todo,originalInventory=original,liveInventory=context,bundledSkills=system,reason='Root Gradle cache excluded after checking original Git pin. CLI system bundle refreshed on first execution.'))
        for case,folder,meta in pending:
            ev.run(case,folder,diagnostics=observer(case))
            ev.save(folder/'batch.json',meta)
            batches.append((folder,meta))
            ev.require(revision(ROOT/'source')==(ROOT/'START').read_text().strip(),'source drift')
        aggregate.publish(batches,out,'C',CFG['version'],'real')


if __name__=='__main__':
    resume(ROOT.parent/'smoke'/'real-C')
