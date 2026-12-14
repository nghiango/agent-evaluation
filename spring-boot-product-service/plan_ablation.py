"""Generate plans and validate public/private separation. Never dispatch a run."""
from dataset import DATA, ROOT, configure, ev, tempfile, Path
import sys


def prepare(dest):
    cfg=ev.load(DATA/'ablations.json')
    dest.mkdir(mode=0o700)
    full=(ROOT/'guidance/AGENTS.md').read_text()
    rows=[]
    for spec in cfg['contrasts']:
        n=spec['task']
        for arm in ('full','without-'+spec['remove']):
            folder=dest/f"{n}-{arm}"
            if folder.exists(): continue
            with tempfile.TemporaryDirectory() as tmp:
                case=Path(tmp)/'case'
                configure(case,n,'ABLATION',cfg['repetitions'])
                text=full
                if arm!='full':
                    for prefix in cfg['groups'][spec['remove']]:
                        matches=[line for line in text.splitlines(keepends=True) if line.startswith(prefix)]
                        ev.require(len(matches)==1,'guidance changed')
                        text=text.replace(matches[0],'')
                (case/'guidance/AGENTS.md').write_text(text)
                exp=ev.load(case/'experiment.json')
                exp['id']+='-'+arm
                exp['objective']='Compare full and reduced guidance under a shared no-guidance control.'
                ev.save(case/'experiment.json',exp)
                m=ev.plan(case)
                folder.mkdir()
                (folder/'AGENTS.md').write_text(text)
                ev.save(folder/'experiment.json',exp)
                rows.append(dict(case=folder.name,order=m['order'],guidance=ev.digest(text.encode()),
                                 prompt=ev.digest(ev.dump(m['task']['public']).encode()),revision=m['revision']))
    ev.save(dest/'plan.json',dict(design=cfg,plans=rows,attemptsIfAll=sum(len(r['order']) for r in rows)))


if __name__=='__main__':
    prepare(Path(sys.argv[1]))
