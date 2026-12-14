"""Compare the submitted review against frozen outcomes and separate tuning replays."""
import argparse
import csv
from collections import Counter, defaultdict
from assessment import SMOKE, Path, calibration, confusion, labels, render, ev


def compare(cases,review,ids):
    groups=defaultdict(list)
    unmatched=[]
    disagreements=[]
    seen=set()
    for case in cases:
        task,sha=case['task'],case['sha256']
        ev.require((task,sha) not in seen,'duplicate case')
        seen.add((task,sha))
        checks=case['runs'][0]['checks']
        for (n,h,k),truth in review.items():
            if (n,h)!=(task,sha):continue
            status=checks.get(k)
            row=dict(case=ids[n,h],criterion=k,label='defect' if truth else 'clean',
                     observed=status,source=case['runs'][0]['evidence'])
            if status not in ('pass','fail'):
                unmatched.append(row)
                continue
            flag=status=='fail'
            for group in ('All',str(n),f'{n}/{k}'):
                groups[group].append((truth,flag))
            if truth!=flag:
                disagreements.append(dict(row,error='FN' if truth else 'FP'))
    ev.require(len(groups['All'])+len(unmatched)==len(review),'unmatched reviewed case')
    return dict(metrics={k:confusion(v) for k,v in groups.items()},unobserved=unmatched,
                disagreements=disagreements,unstable=sum(c['stable'] is False for c in cases),
                versions={str(c['task']):c['version'] for c in cases})


def report(out,path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    ids={(int(r['task']),r['sha256']):r['case'] for r in rows}
    review=labels(path)
    revised=calibration([SMOKE/'calibration-reviewed'],{k:v for k,v in review.items() if k[0] in (1,5)})
    render(out,path)
    a=ev.load(out/'analysis.json')
    old=a['original']['cases']
    ev.require({(c['task'],c['sha256']) for c in old}==set(ids),'case identity mismatch')
    ev.require({(c['task'],c['sha256']) for c in old if c['task'] in (1,5)}==
               {(c['task'],c['sha256']) for c in revised['cases']},'incomplete v3.2')
    before=[c for c in a['candidate']['cases'] if c['task'] in (2,3,5)]+a['refinedCatalog']['cases']+a['refinedDetails']['cases']
    after=[c for c in before if c['task'] not in (1,5)]+revised['cases']
    summary={k:compare(c,review,ids) for k,c in [('Historical',old),('Before review',before),('After tuning',after)]}
    counts=Counter(review.values())
    missing=[{(d['case'],d['criterion']) for d in g['unobserved']} for g in summary.values()]
    ev.require(missing[0]==missing[1]==missing[2],'coverage differs between versions')
    ev.save(out/'review.json',dict(labelsDigest=a['reviewedDigest'],clean=counts[False],defect=counts[True],
           abstained=len(rows)-len(review),comparisons=summary,reviewReplay=revised))
    lines=['# Human review of synthetic cases','',
        f'{len(ids)} cases · {len(rows)} criteria · {counts[False]} clean · {counts[True]} defects · {len(rows)-len(review)} abstentions.',
        '', 'Each row compares one reviewed requirement with its first scheduled observation. Defect detection is positive. Blocked judgments and abstentions never count as passes. Repetitions measure stability separately. The pooled rates weight each observed criterion equally. Several criteria share a case, so these are descriptive rates on selected examples.',
        '', '| Suite | Scored | Unobserved | TP | TN | FP | FN | Precision | Recall | FPR | FNR |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    def pct(v):return '—' if v is None else f'{v:.1%}'
    for name,g in summary.items():
        m=g['metrics']['All']
        lines.append('| '+' | '.join(map(str,[name,m['n'],len(g['unobserved']),m['tp'],m['tn'],m['fp'],m['fn'],
             *[pct(m[k]) for k in ('precision','recall','falsePositiveRate','falseNegativeRate')]]))+' |')
    lines+=['','The historical row uses the original verifier on synthetic overlays. The pre-review suite uses v3.1 for details and catalog and v3 elsewhere. The last row replaces only details and inventory with v3.2. All three rows use the same reviewed examples. The last row measures tuning performance on known cases. Use unseen cases before promotion.',
        '',f"v3.2 ran {revised['totalTrials']} synthetic trials on {revised['uniqueInputs']} cases. {revised['repeated']} cases repeated and {revised['unstable']} had inconsistent outcomes.",
        '', '## Findings','',
        'The inventory probe assumed that a successful request had already left exactly one reservation and three units in stock. T5-05 and T5-09 violate that assumption. The follow-up checks inherited those defects. v3.2 restores a known stock balance and empty reservation set before validation and again before the insufficient-stock request. The original reservation and balance checks still measure the write defects.',
        '', 'T1-03 used a central handler but returned 200. v3.2 requires both a 404 and evidence of advice invocation. T1-13 uses @ControllerAdvice with a ResponseEntity returning 404. The reviewer accepted that behavior. The written guidance explicitly requires @RestControllerAdvice. Preserve the human label and flag the mismatch. For a future rubric, measure central 404 handling and literal annotation compliance separately.',
        '', 'The two seed-isolation controls remain synthetic regression evidence. Source review alone cannot establish test execution. A missing observed result and a reviewer abstention are distinct. No historical agent submission was rescored.',
        '', '## Disagreements','', '| Suite | Case | Criterion | Review | Check | Error |','|---|---|---|---|---|---|']
    for name,g in summary.items():
        for d in g['disagreements']:
            lines.append(f"| {name} | [{d['case']}](../review-ready/{d['case'][1]}/{d['case']}.diff) | {d['criterion']} | {d['label']} | [{d['observed']}](../{d['source']}) | {d['error']} |")
    lines+=['','## Reviewed criteria without a verdict after tuning','']
    blocked=defaultdict(list)
    for d in summary['After tuning']['unobserved']:blocked[d['case']].append(d['criterion'])
    reasons={'T1-05':'Existing test failure after startup hook','T1-10':'Compilation failure',
             'T1-11':'Protected build file changed','T3-03':'Existing test failure during sequence initialization'}
    for case,criteria in sorted(blocked.items()):
        lines.append(f"- {case} — {reasons.get(case,'Unavailable verdict')} ({len(criteria)}). "+', '.join(criteria))
    lines+=['','See [per-rule matrices and replay records](review.json), [earlier controls](calibration.md) and [historical analysis](analysis.md).']
    (out/'review.md').write_text('\n'.join(lines)+'\n')
    for filename in ('analysis.md','calibration.md'):
        p=out/filename
        text=p.read_text().replace('Independent review and a new baseline under corrected evaluators are outstanding.',
            'Review received. A rubric disagreement and a new baseline under corrected evaluators remain outstanding.')
        p.write_text(text+'\nSee [human review and subsequent tuning](review.md).\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--labels',type=Path,required=True)
    args=parser.parse_args()
    report(args.output,args.labels)
