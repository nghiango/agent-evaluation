"""Offline evidence audit. Never substitute a missing check for a pass."""
import argparse
import os
from assessment import SMOKE,Path,calibration,ev


def validate(group,plans):
    for c in group['cases']:
        plan=plans[c['task']]
        criteria=plan['task']['private']['criteria']
        expected={k:'fail' if v else 'pass' for k,v in c['expectedDefects'].items()}
        ev.require(set(expected)=={r['id'] for r in criteria},'partial expectation')
        critical=set(plan['task']['private']['criticalFailures'])
        mandatory={r['id'] for r in criteria if r['mandatory']}
        failed={k for k,v in expected.items() if v=='fail'}
        decision='rejected' if (mandatory|critical)&failed else 'accepted'
        for r in c['runs']:
            result=ev.load(SMOKE/r['evidence'])
            r['matches']=r['checks']==expected and r['decision']==decision and set(result['criticalFailures'])==critical&failed
    group['matches']=sum(r['matches'] for c in group['cases'] for r in c['runs'])


def report(out,source,details,replay):
    source,replay,details=source.resolve(),replay.resolve(),details and details.resolve()
    initial=calibration([source],{})
    corrected=calibration([details],{}) if details else None
    known=calibration([replay],{})
    plans={n:ev.load(folder/str(n)/'plan.json') for n,folder in [(1,details or source),(5,source)]}
    history=ev.load(SMOKE/'assessment-human/analysis.json')['original']['cases']
    seen={c['sha256'] for c in history}
    ev.require(all(c['sha256'] in seen for c in known['cases']) and len(known['cases'])==2,'invalid replay')
    ev.require(ev.load(replay/'1/plan.json')==plans[1],'replay plan mismatch')
    if corrected:
        old=ev.load(source/'1/plan.json')
        ev.require(old['project']['environment']==plans[1]['project']['environment'],'image mismatch')
        ev.require(ev.load(details/'1/freeze.json')['schedule']==ev.load(source/'1/freeze.json')['schedule'],'changed inputs')
    # Keep all original runs in their own evidence group, including inconclusive results.
    selected=[]
    for n,folder in [(1,details or source),(5,source)]:
        freeze=ev.load(folder/str(n)/'freeze.json')
        ev.require(freeze['task']==plans[n]['task'] and all(v['agent']=='mock@1' for v in freeze['experiment']['variants']),'plan drift')
        cases=[c for c in (corrected if n==1 and corrected else initial)['cases'] if c['task']==n]
        ev.require(len(cases)==len(freeze['schedule']),'missing controls')
        for item in freeze['schedule']:
            case=next(c for c in cases if c['case']==item['case'])
            ev.require(case['sha256']==item['digest'] and case['sha256'] not in seen and
                len(case['runs'])==item['repetitions'] and
                {k for k,v in case['expectedDefects'].items() if v}==set(item['failed']),'changed case')
            seen.add(case['sha256'])
            selected.append(case)
    current=dict(cases=selected,totalTrials=sum(len(c['runs']) for c in selected),
                 repeated=sum(c['stable'] is not None for c in selected),unstable=sum(c['stable'] is False for c in selected))
    for g in [current,known]:validate(g,plans)
    out.mkdir(mode=0o700)
    ev.save(out/'results.json',dict(validation=current,replay=known,firstSeries=initial,correctedDetails=corrected,
        limitations=['Authored synthetic expectations','Same two task families','No new independent human labels']))
    lines=['# Spring holdout validation','',
        f"{len(selected)} new implementations. {current['matches']}/{current['totalTrials']} trials matched the frozen check vectors, critical failures and decisions. {current['repeated']} repeated cases, {current['unstable']} inconsistent. Previously reviewed replays matched {known['matches']}/{known['totalTrials']} times.",
        '', 'The v4 details rubric keeps missing mandatory. Central 404 measures an observed central exception handler producing HTTP 404. REST advice measures use of @RestControllerAdvice by the selected handler independently of status. Both diagnostics are advisory. Inventory uses v3.2.',
        '', 'The submitted source maps have distinct task and patch hashes from all 50 reviewed controls. Expected results were authored before execution. These examples exercise familiar tasks and do not establish independent accuracy or unseen-task generalization.',
        '', '| Series | Case | Expected failures | Observed failures or errors | Central 404 | REST advice | Evidence | Match |',
        '|---|---|---|---|---|---|---|---|']
    for label,group in [('Holdout',current),('Reviewed replay',known)]:
        for c in group['cases']:
            expected=', '.join(k for k,v in c['expectedDefects'].items() if v) or 'None'
            for r in c['runs']:
                checks=r['checks']
                actual=', '.join(k for k,v in checks.items() if v!='pass') or 'None'
                path=os.path.relpath(SMOKE/r['evidence'],out)
                lines.append(f"| {label} | {c['case']} | {expected} | {actual} | {checks.get('central404','—')} | {checks.get('restAdvice','—')} | [{r['decision']}]({path}) | {r['matches']} |")
    if corrected:
        lines+=['','## Excluded launcher failures','',
            'The original details command omitted argument 1. Six trials returned verifier exit 2 and were inconclusive. The corrected series uses the same image, schedule, patches and scoring logic. Inventory ran once as planned. The JSON preserves every original trial under firstSeries.']
        for c in initial['cases']:
            if c['task']==1:
                for r in c['runs']:
                    lines.append(f"- [{c['case']} · {r['decision']}]({os.path.relpath(SMOKE/r['evidence'],out)})")
    lines+=['','No real agent was invoked. Historical judgments remain unchanged. The replay expectations are inferred from the split and do not replace the original labels.']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    ev.require(all(g['matches']==g['totalTrials'] for g in (current,known)),'inspect mismatches in report')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('source','replay','output'):p.add_argument(name,type=Path)
    p.add_argument('--details',type=Path)
    args=p.parse_args()
    report(args.output,args.source,args.details,args.replay)
