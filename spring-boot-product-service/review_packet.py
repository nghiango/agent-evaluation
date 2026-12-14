"""Prepare an outcome-free packet and bind independent labels to exact inputs."""
from calibrate import *
import csv
import json
import shutil
from review_git import history


def digest(n,delta):
    return ev.digest(ev.dump([n,delta]).encode())


def packet(dest):
    dest.mkdir(mode=0o700)
    items=[]
    for n in range(1,6):
        with tempfile.TemporaryDirectory() as tmp:
            case=Path(tmp)/'case'
            configure(case,n,'CAL',1)
            m=ev.plan(case)
            folder=dest/str(n)
            shutil.copytree(case/'source',folder/'starter')
            ev.save(folder/'contract.json',dict(prompt=m['task']['public'],criteria=m['task']['private']['criteria']))
            for name,delta,_,_ in controls(n,m['source']):
                sha=digest(n,delta)
                ev.save(folder/(sha[:12]+'.json'),delta)
                items.append(dict(task=n,name=name,delta=delta,sha256=sha,
                                  prompt=m['task']['public'],criteria=m['task']['private']['criteria']))
    history(dest,items)
    fields=['case','title','focus','criterion','question','priority','label','reviewer','rationale',
            'diff','files','command','commit','task','sha256']
    with (dest/'labels.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields)
        w.writeheader()
        for item in items:
            for c in item['criteria']:
                w.writerow({k:item[k] for k in fields if k in item} | dict(
                    criterion=c['id'],question=c['statement'],priority='Mandatory' if c['mandatory'] else 'Advisory',
                    diff=str(item['task'])+'/'+item['case']+'.diff'))
    template=Path(__file__).with_name('review.html').read_text()
    (dest/'review.html').write_text(template.replace('/*PACKET*/',json.dumps(items).replace('<',r'\u003c')))
    (dest/'README.md').write_text("""# Independent source review

Open review.html in a browser. No server, account or Git setup is needed.
Pick a case, read the task and its Git diff, then judge each requirement separately.
Green indicates added lines and red indicates removed lines. Neither color indicates a verdict.
Use clean when the requirement is satisfied, defect when violated, and leave uncertain checks blank.
For example, a correct HTTP response can coexist with an architecture violation.
Do not assume tests pass or database timing is safe solely from reading source.
Enter an alias and explain each decision with a filename and observation. Partial reviews are welcome.
Save progress before closing the page. Reload that JSON to continue. Return the exported labels.csv.
Alternatively edit label, reviewer and rationale in the included CSV. Keep case identifiers intact.
The SHA-256 binds a submission to its task. The Git commit identifies its source snapshot.

## Optional Git review

From the extracted packet directory run

    git clone review.bundle review-source
    cd review-source
    git branch -r
    git diff origin/starter-1 origin/T1-01

Use each row's command for other cases. Every case branches directly from its own starter.
This is synthetic local history. Do not execute submissions or upload the private packet.
""")


def labels(path):
    result={}
    with path.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            if not row['label'].strip(): continue
            key=(int(row['task']),row['sha256'],row['criterion'])
            ev.require(key not in result and row['label'] in ('clean','defect') and row['reviewer'].strip() and row['rationale'].strip(),'duplicate or incomplete review')
            result[key]=row['label']=='defect'
    return result


if __name__=='__main__':
    import sys
    packet(Path(sys.argv[1]))
