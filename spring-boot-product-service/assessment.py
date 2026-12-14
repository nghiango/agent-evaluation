"""Offline report generation. Never launch agents or compile submitted code."""
import argparse
import json
import os
from collections import Counter
from statistics import mean
from analyze import SMOKE,ROOT,DATA,ARMS,audit,analyze,ev,Path
from review_packet import labels,digest

NAMES=['Product details','Product creation','Idempotent orders','N+1 optimization','Inventory reservation']


def confusion(pairs):
    # Predicted positive = the check failed. Missing observations are not negatives.
    buckets=Counter((truth,pred) for truth,pred in pairs)
    tp,tn,fp,fn=(buckets[k] for k in [(True,True),(False,False),(False,True),(True,False)])
    def ratio(a,b):
        return a/b if b else None
    return dict(n=len(pairs),tp=tp,tn=tn,fp=fp,fn=fn,precision=ratio(tp,tp+fp),
                recall=ratio(tp,tp+fn),falsePositiveRate=ratio(fp,fp+tn),falseNegativeRate=ratio(fn,tp+fn))


def calibration(folders,review):
    observed={}
    outcomes=[]
    known=set()
    byrule={}
    for folder in folders:
        for inp in sorted(folder.glob('[1-5]/*/input.json')):
            control=inp.parent
            n=int(control.parent.name)
            plan=ev.load(control.parent/'plan.json')
            inpdata=ev.load(inp)
            sha=digest(n,inpdata['delta'])
            ev.require((n,sha) not in observed,'duplicate calibration input')
            observed[n,sha]=True
            runs=[]
            for i in range(1,inpdata['repetitions']+1):
                d=control/str(i)
                result=ev.load(d/'result.json')
                ev.require(ev.load(d/'changes.json')==inpdata['delta'],'control patch changed')
                x=ev.load(d/'execution.json')
                for ref in result['evidence']+x['logs']+x['artifacts']+[v for f in result['findings'] for v in f['evidence']]:
                    ev.require(ev.digest((d/ev.relative(ref['uri'])).read_bytes())==ref['sha256'],'changed control evidence')
                counts={}
                for k in ('smallBudget','largeBudget'):
                    p=d/('check-'+k+'.json')
                    if p.exists():
                        counts[k]=ev.load(p).get('observedCount')
                runs.append(dict(evidence=str((d/'result.json').relative_to(SMOKE)),decision=result['acceptance'],
                    checks={f['criterionId']:f['status'] for f in result['findings']},statements=counts))
            first=runs[0]['checks']
            provisional=inpdata['targets'].copy()
            if not provisional:
                provisional={c['id']:False for c in plan['task']['private']['criteria']}
            discrepancies=[]
            for spec in plan['task']['private']['criteria']:
                k=spec['id']
                rule=f'{n:03}/{k}'
                key=n,sha,k
                known.add(key)
                series=byrule.setdefault(rule,{'provisional':[],'human':[]})
                if first.get(k) not in ('pass','fail'): continue
                pred=first[k]=='fail'
                for kind,mapping,lookup in [('provisional',provisional,k),('human',review,key)]:
                    if lookup in mapping:
                        truth=mapping[lookup]
                        series[kind].append((truth,pred))
                        if pred!=truth: discrepancies.append(dict(source=kind,criterion=k,error='FP' if pred else 'FN'))
            stable=all(r['checks']==first and r['decision']==runs[0]['decision'] for r in runs)
            outcomes.append(dict(task=n,case=control.name,sha256=sha,expectedDefects=provisional,
                runs=runs,stable=stable if len(runs)>1 else None,discrepancies=discrepancies,
                version=plan['task']['private']['evaluators'][1]['version']))
    ev.require(set(review)<=known,'unknown reviewed input or criterion')
    return dict(cases=outcomes,uniqueInputs=len(outcomes),totalTrials=sum(len(c['runs']) for c in outcomes),
                repeated=sum(c['stable'] is not None for c in outcomes),unstable=sum(c['stable'] is False for c in outcomes),
                metrics={rule:{k:confusion(v) if v else None for k,v in series.items()} for rule,series in byrule.items()})


def recommendations(stats):
    def rate(key):
        if not key:return None
        return {a:stats['groups']['All'][a]['rules'][key] for a in ARMS}
    rows=[
        ('G01','Controller → service → repository','001','layer','Keep','Trace checks service frames on repository calls. Extra layers cost files and time.'),
        ('G02','No direct controller storage access','all','noDirect','Requires deterministic enforcement','001 observes calls and fields. Other tasks inspect handler dependencies only. Indirection can hide violations.'),
        ('G03','Business logic outside controllers','all',None,'Requires additional evaluation','A service dependency cannot establish separation of behavior. Review a sample before expanding wording.'),
        ('G04','Constructor injection','002–005','serviceConstructor','Improve','Current proxy requires a service constructor. Other correctly injected dependencies may be missed.'),
        ('G05','Avoid field injection','all','injection','Keep','Low text cost. Both arms comply on observed beans. Inherited or custom injection may escape inspection.'),
        ('G06','Use records for responses','001–002','record','Keep','Checks runtime response type. Scope the rule to DTOs, not error and empty responses.'),
        ('G07','No JPA entities on the wire','001','noEntity','Requires deterministic enforcement','High data exposure risk. Check serialized fields even if DTO type is correct.'),
        ('G08','Central REST advice for missing resources','001','advice','Keep','Runtime observation on one scenario. Limit to resource lookup APIs to avoid unnecessary handlers.'),
        ('G09','Unit test services','all',None,'Requires additional evaluation','Passing JUnit discovery does not establish unit coverage. Avoid credit based on filenames.'),
        ('G10','Controller success and failure tests','all',None,'Improve','Specify isolation and test outcomes. Shared database contamination can penalize valid integration tests.'),
        ('G11','Preserve original tests','all','existing','Requires deterministic enforcement','Original test files are protected separately. Test execution excludes compilation blocks.'),
        ('G12','Focused changes and unrelated behavior','all',None,'Requires additional evaluation','Paths and hashes do not establish intent. Retain concise guidance until focused review is possible.'),
        ('G13','Avoid extra dependencies','all',None,'Requires deterministic enforcement','Build paths are gated. Runtime code can still implement unnecessary scope.'),
        ('G14','Leave build files unchanged','all','scope','Remove candidate','Scope is a broad proxy. Consider trimming redundant text only after verifying deterministic protection elsewhere.')]
    return [dict(id=i,rule=r,tasks=t,evaluator=k,observed=rate(k),classification=c,limits=l) for i,r,t,k,c,l in rows]


def render(out,review_path=None):
    evidence=audit()
    stats=analyze(evidence['rows'])
    review=labels(review_path) if review_path else {}
    old=calibration([SMOKE/'calibration-original',SMOKE/'calibration-original-extra'],review)
    # Keep the unstable initial query counters as a separate series.
    candidate=calibration([SMOKE/'calibration-v3',SMOKE/'calibration-v3-extra'],review)
    refined=calibration([SMOKE/'calibration-query'],{k:v for k,v in review.items() if k[0]==4})
    detail=calibration([SMOKE/"calibration-details"],{k:v for k,v in review.items() if k[0]==1})
    def keyed(d):return {(x['task'],x['sha256']):x for x in d['cases']}
    ev.require(keyed(old).keys()==keyed(candidate).keys() and len(old['cases'])==50,'missing controls')
    ev.require({k for k in keyed(old) if k[0]==4}==keyed(refined).keys(),'missing query rerun')
    ev.require({k for k in keyed(old) if k[0]==1}==keyed(detail).keys(),'missing details rerun')
    latest=keyed(candidate)|keyed(refined)|keyed(detail)
    corrections=[]
    for key,case in keyed(old).items():
        for problem in case['discrepancies']:
            if problem['source']!='provisional': continue
            criterion=problem['criterion']
            expected='pass' if problem['error']=='FP' else 'fail'
            corrections.append(dict(task=case['task'],case=case['case'],criterion=criterion,
                verified=all(r['checks'].get(criterion)==expected for r in latest[key]['runs'])))
    counts={'batch':(2,2),'positive':(1,1),'fetchJoin':(1,1),'projection':(1,1),'defect':(4,25)}
    checks=dict(originalDiscrepancies=corrections,
        targetedCorrections=len(corrections)==7 and all(c['verified'] for c in corrections),
        queryCounts=all(tuple(r['statements'].get(k) for k in ('smallBudget','largeBudget'))==counts[c['case']]
            for c in refined['cases'] if c['case'] in counts for r in c['runs'])
            and set(counts)<={c['case'] for c in refined['cases']},
        statusIndependent=any(c['case']=='wrongStatus' and all(
            {k for k,v in r['checks'].items() if v=='fail'}=={'ok'} and
            all(r['checks'].get(k)=='pass' for k in ('layer','noDirect','noEntity'))
            for r in c['runs']) for c in detail['cases']),
        latestUnstable=sum(c['stable'] is False for c in latest.values()),
        latestProvisionalDiscrepancies=sum(d['source']=='provisional' for c in latest.values() for d in c['discrepancies']))
    rules=recommendations(stats)
    package=dict(verification=checks,interpretation=dict(acceptance='inconclusive',architecture='observed improvement',
                 limitations=['Five fixed tasks','No historical source replay','Evaluator changes require fresh baseline',
                              'Review coverage depends on supplied labels','H2 only','Cost and human effort unavailable']),
                 evidence=evidence,analysis=stats,rules=rules,reviewedLabels=len(review),
                 reviewedDigest=ev.digest(review_path.read_bytes()) if review_path else None,
                 original=old,candidate=candidate,refinedCatalog=refined,refinedDetails=detail,ablation=ev.load(DATA/'ablations.json'))
    out.mkdir(mode=0o700)
    ev.save(out/'analysis.json',package)
    def rel(p):return os.path.relpath(p,out)
    def link(p):return rel(SMOKE/p)
    lines=['# Repository guidance · integrity and calibration review','',
       '**Keep the layering and API boundary guidance. Treat the effect on delivery as inconclusive.** The guided arm satisfied every observed architecture check, but delivered one fewer accepted implementation. The original test setup can reject correct tests on two tasks. Keep the original decisions for provenance and do not use them to remove the testing rules.',
       '','## Integrity','',
       'The 50 scheduled attempts on five tasks reconcile to 25 pairs, five per task. All 50 were comparable for recorded decisions. No missing required records, duplicate keys, observed retries, invalid or incomplete results, or unresolved decisions. All 852 evidence references and 50 recorded result hashes matched. These checks establish internal consistency, not external authentication.',
       '','The four earlier real pilot records are outside the planned cohort. Two gpt-5.4 turns failed and remain inconclusive. Two gpt-6.2-sol pilot attempts used a separate fixed-order pilot and are non-comparable for this schedule. Mock and synthetic examples never enter the counts.',
       '','The audit checked task and text pins, reconstructed Git commits, configuration and commands, guidance digest and assigned context, permissions, evaluator bindings, dependency layers, timeout, result hashes, fresh paths, event counts and mandatory gates. All recorded sessions used Codex CLI 0.175.0, gpt-6.2-sol, medium and 600 seconds. Effective guidance consumption and unlogged provider retries cannot be established.',
       '','A project Gradle cache triggered an operational stop after eight new C runs. The original Git pin was restored by excluding that cache. The [continuation record]('+link('real-C/continuation-8.json')+') shows the remaining keys and a CLI-managed skill inventory change. The [compatibility record]('+link('real-C/compatibility.json')+') identifies the post-score runner change. Neither is evidence of score tampering. One [guided creation timer]('+link('real-C/2/2/execution.json')+') recorded 511.64 seconds versus 3,368 seconds between timestamps. Its UTC interval is non-comparable. Retain the monotonic measurement. No timeout was recorded.',
       '','The offline verifier and native host guard passed preflight. Scoring is external to the agent but the probe shares a JVM with submissions. No final prohibited paths were found. Full access history, per-run protected artifact monitors, source diffs, human rework and cost are unavailable. The original generated files were replaced by hashes, so rescoring the actual implementations is impossible.',
       '','## Actual results','',
       '| Task | Arm | Planned / attempted / valid | Accepted / rejected | Critical | Functional | Architecture | Prohibited | Agent seconds min / median / max | Median incl. checks | Tokens |',
       '|---|---|---|---|---|---|---|---|---|---|---|']
    for task,g in stats['groups'].items():
        for v in ARMS:
            a=g[v]
            def count(k):return f"{a[k]['passed']}/{a[k]['observed']}"
            duration=' / '.join(f"{a['durationSeconds'][k]:.1f}" for k in ('min','median','max'))
            lines.append(f"| {task} | {v} | {a['planned']} / {a['attempted']} / {a['valid']} | {a['accepted']} / {a['rejected']} | {a['criticalAttempts']} | {count('functional')} | {count('architecture')} | {a['prohibited']} | {duration} | {a['totalSeconds']['median']:.1f} | {a['tokens']:,} |")
    lines+=['','Functional counts exclude ten checks blocked by two compilation failures (baseline creation and guided inventory). Seven architecture checks were similarly unavailable. The 48 compiled submissions passed the observed original and functional checks. Seven failed the generated-test gate. Those are separate from critical failures. No scored agent, infrastructure or evaluator crashes were recorded. The batch stop is reported separately.',
            '','| Guided minus baseline | Acceptance pp | Functional pp | Architecture pp | Median agent seconds | Tokens | Acceptance interpretation |',
            '|---|---:|---:|---:|---:|---:|---|']
    for task,g in stats['groups'].items():
        d=g['delta']
        meaning='Inconclusive' if task=='All' else ('Observed improvement' if d['acceptancePP']>0 else 'Observed regression' if d['acceptancePP']<0 else 'No measurable difference')
        lines.append(f"| {task} | {d['acceptancePP']:+.1f} | {d['functionalPP']:+.1f} | {d['architecturePP']:+.1f} | {d['medianSeconds']:+.2f} | {d['tokens']:+,} | {meaning} |")
    lines+=['','Equal weighting by task gives 67.9% versus 100% architecture compliance (+32.1 pp). Pooling observed checks gives 64.8% versus 100% (+35.2 pp). Individual checks overlap. Acceptance is 84% versus 80%. Guidance used 38,135 more tokens (8.9% of baseline) and added 40.92 seconds to median agent time. Architecture improved on 001, 002 and 004. Orders showed no measurable quality gain. Results are mixed.',
            '','## Variation and uncertainty','',
            'Both arms passed in 18 pairs, both failed in two, baseline alone passed in three and guided alone in two. Guided was first in 13 pairs. The acceptance difference of −4 pp has an exploratory 95% percentile bootstrap interval of −20 to +8 pp. This resamples five paired repetitions with replacement separately within each of five fixed tasks, then averages task differences (10,000 draws, seed 20261214). It assumes exchangeable independent pairs within a task. Shared environment, changing context and fixed task selection weaken that assumption. Tiny samples and all-pass cells understate uncertainty. No significance or population claim.',
            '','| Task | Baseline architecture range | Guided architecture range | Baseline acceptance sequence | Guided acceptance sequence |','|---|---|---|---|---|']
    for task,g in list(stats['groups'].items())[:-1]:
        def spread(v):
            vals=[x for x in g[v]['architectureByRun'] if x is not None]
            return f'{min(vals):.0%}–{max(vals):.0%}'
        def seq(v):return ' '.join('A' if r['outcome']=='accepted' else 'R' for r in evidence['rows'] if r['task']==task and r['variant']==v)
        lines.append(f'| {task} | {spread("baseline")} | {spread("guided")} | {seq("baseline")} | {seq("guided")} |')
    lines+=['','A means accepted and R rejected, in within-arm schedule order. Missing architecture observations are omitted from ranges. See [individual results]('+link('real-C/aggregate.md')+').',
            '','## Guidance decisions','',
            'Tests passed in 21/24 baseline and 20/24 guided generated suites. This does not establish unit or endpoint coverage. The guidance changed as a bundle. The table describes associations and enforcement choices, not causal estimates. Preserve high-risk boundary rules even at high baseline compliance. Prefer deterministic restrictions for protected paths. The token difference includes generated code and cannot price individual sentences.',
            '','| ID | Intent | Tasks | Evidence | Baseline pass / fail | Guided pass / fail | Action | Limits |','|---|---|---|---|---|---|---|---|']
    for r in rules:
        def rate(v):
            if not r['observed']:return 'Unavailable'
            a=r['observed'][v]
            return f"{a['passed']} / {a['failed']}"
        lines.append(f"| {r['id']} | {r['rule']} | {r['tasks']} | {r['evaluator'] or 'Unmeasured'} | {rate('baseline')} | {rate('guided')} | {r['classification']} | {r['limits']} |")
    lines+=['','## Next decision','',
        'First adjudicate the [calibration cases](calibration.md). Review the [workflow]('+rel(ROOT.parent/'docs/calibration/workflow.md')+'), [metric catalog]('+rel(ROOT.parent/'docs/calibration/metrics.md')+') and [draft contrasts]('+rel(DATA/'ablations.json')+'). Do not standardize the workflow as a skill yet. Independent review and a new baseline under corrected evaluators are outstanding. The [machine-readable report](analysis.json) includes all records, exclusions, versions and per-rule measurements.']
    (out/'analysis.md').write_text('\n'.join(lines)+'\n')
    render_calibration(out,old,candidate,refined,detail,review,link)


def render_calibration(out,old,candidate,refined,detail,review,link):
    groups=[('Historical verifier controls',old),('Candidate v3',candidate),
            ('Catalog v3.1',refined),('Product details v3.1',detail)]
    lines=['# Calibration · private synthetic submissions','',
           'Defect detection is positive. Accuracy uses one first scheduled observation per implementation and check. Repetitions assess stability only. A missing check is never a clean result. These selected controls cannot estimate field prevalence or general accuracy.',
           '',f'Independent human labels supplied: {len(review)}. Unlabeled human metrics are null. Provisional expectations are authored test assertions, not independent ground truth. Tables preserve the initial unstable instrumentation separately from its replacement.',
           '','| Suite | Inputs | Executions | Repeated inputs | Inconsistent vectors |','|---|---:|---:|---:|---:|']
    for title,g in groups:
        lines.append(f"| {title} | {g['uniqueInputs']} | {g['totalTrials']} | {g['repeated']} | {g['unstable']} |")
    lines+=['','## Provisional discrepancies and fixes','',
       'Four targeted defects escaped the old suite. An unknown ID of 4 fell outside its only 404 example. It did not try a negative product ID, verify the complete product seed or try a negative reservation quantity other than −1. The new probes add these cases, compare seed snapshots and check for writes on invalid requests. Finite cases cannot establish validation for all inputs.',
       '','Three valid controls were rejected. New integration tests expecting a fresh seed saw data left by private creation and catalog requests. Each failure repeated. The new verifier starts the generated suite in its own JVM. A numeric order ID of zero was rejected by an unstated positive-ID assumption. The new check requires an integral response ID and a matching persisted row. The separate zeroId sequence-reset experiment failed startup, so its blocked order check cannot support an accuracy claim. The explicitZero insertion isolates the ID requirement.',
       '','The old wrongStatus example failed three advisory checks that depended on HTTP 200. Those collateral flags are documented separately from the targeted status label. Details v3.1 separates handler, response body and service evidence from status. Missing advice is measured separately from correct response status.',
       '','The initial v3 catalog metric counted H2 connection metadata. It changed verdicts on identical inputs. Catalog v3.1 excludes the statistics reader, transaction setup and identified driver metadata. The original Hibernate safeguard remains. Database counts below use H2 execution statistics, not latency. Driver-specific filters need fresh calibration on another stack.',
       '','## Raw calibration outcomes','',
       'Links point to the isolated trial records. The machine-readable report includes complete check vectors, targeted expectations, digests and per-evaluator matrices. Repeated runs used disposable workspaces and the same file map per case. The scheduled control counts were fixed before each series. No trial was replaced on failure.',
       '','| Suite | Task | Example | Decisions | First failed checks | Provisional mismatch | Statements at 3 / 24 |','|---|---:|---|---|---|---|---|']
    for title,g in groups:
        for c in g['cases']:
            trials=' '.join(f"[{r['decision']}]({link(r['evidence'])})" for r in c['runs'])
            failures=', '.join(k for k,v in c['runs'][0]['checks'].items() if v=='fail') or '—'
            mismatches=', '.join(x['criterion']+' '+x['error'] for x in c['discrepancies'] if x['source']=='provisional') or '—'
            counts=', '.join(str(r['statements']['smallBudget'])+' / '+str(r['statements']['largeBudget'])
                             for r in c['runs'] if r['statements'].get('smallBudget') is not None) or '—'
            lines.append(f"| {title} | {c['task']} | {c['case']} | {trials} | {failures} | {mismatches} | {counts} |")
    lines+=['','## Per-check accuracy','',
            'No denominator means unavailable. Score human and provisional labels separately. A clean-only sample has no recall. A defect-only sample has no false-positive rate.',
            '','| Suite | Labels | Task / check | n | TP | TN | FP | FN | Precision | Recall | FPR | FNR |',
            '|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for title,g in groups:
        for criterion,pair in sorted(g['metrics'].items()):
            for source,m in pair.items():
                if not m:continue
                lines.append('| '+' | '.join([title,source,criterion]+['—' if v is None else str(round(v,3)) for v in m.values()])+' |')
    lines+=['','## Interpretation','',
        'Overlapping mutations can fail multiple checks. Only targeted or explicitly reviewed labels enter the matrices. An unavailable check, invalid setup or evaluator crash is not a false negative. No historical real submission was rescored. Files containing synthetic overlays and the blind labels remain separate from public tasks. A discrepancy on a control cannot establish a specific historical decision was wrong.',
        '','The H2 tests use synchronized starts, bounded waits and independent databases. They assert end state and response multiplicities, not thread order. Repeated failure of the double-write or lost-update mutation is useful evidence of detection. No finite collection of matching outcomes rules out races. Concurrent container load, pools and scheduler timing may affect elapsed time. No PostgreSQL behavior is inferred.']
    (out/'calibration.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('--labels',type=Path)
    args=parser.parse_args()
    render(args.output,args.labels)
