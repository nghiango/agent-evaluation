"""Offline audit for the original unversioned blind packet, pinned by archive digest."""
import csv
import io
import json
import zipfile
from collections import Counter,defaultdict
from assessment import ev,Path,SMOKE,calibration,confusion
from review_packet import digest

PACKET='127104545aa380cf4bd7939184fa7a794ac820a20b07d853e74065cae4a24ef1'
LABELS='f2e623ded0c63611de0891b48282b545ce1d90add18a1fd51845990948d54f15'
PROVENANCE=dict(alias='Devin',method='human-reviewed with AI assistance',source='User confirmation',
                independence='Reported provenance, no independent identity or blinding attestation')


def import_rows(template,submitted):
    def index(rows):
        out={}
        for r in rows:
            key=(r['case'],r['criterion'])
            ev.require(key not in out and None not in r and None not in r.values(),'duplicate or malformed row')
            out[key]=r
        return out
    reference=index(template)
    actual=index(submitted)
    ev.require(reference.keys()==actual.keys(),'missing or unexpected case or criterion')
    for key,row in actual.items():
        expected=reference[key]
        ev.require(row.keys()==expected.keys() and all(row[k]==expected[k] for k in expected
                   if k not in ('label','reviewer','rationale')),'changed packet identity or definition')
        ev.require(row['label'] in ('','clean','defect'),'unsupported label')
        if row['label']:
            ev.require(row['reviewer']==PROVENANCE['alias'] and row['rationale'].strip(),'missing provenance or rationale')
        else:
            ev.require(row['reviewer'] in ('',PROVENANCE['alias']),'unknown reviewer')
    return list(actual.values())


def packet():
    archive=SMOKE/'review-ready.zip'
    csvfile=SMOKE/'review-ready/labels.csv'
    ev.require(ev.digest(archive.read_bytes())==PACKET,'wrong review packet version')
    with zipfile.ZipFile(archive) as bundle:
        def read(name):return bundle.read('review-ready/'+name)
        template=csv.DictReader(io.StringIO(read('labels.csv').decode('utf-8-sig')))
        with csvfile.open(encoding='utf-8-sig',newline='') as f:
            rows=import_rows(template,csv.DictReader(f))
        ev.require(ev.digest(csvfile.read_bytes())==LABELS,'changed labels require separate provenance')
        verified=set()
        for r in rows:
            n=int(r['task'])
            criteria=json.loads(read(str(n)+'/contract.json'))['criteria']
            spec=next(c for c in criteria if c['id']==r['criterion'])
            ev.require(spec['statement']==r['question'] and spec['mandatory']==(r['priority']=='Mandatory'),'criterion drift')
            if r['case'] not in verified:
                path=str(n)+'/'+r['sha256'][:12]+'.json'
                ev.require(digest(n,json.loads(read(path)))==r['sha256'],'overlay digest')
                ev.require(read(r['diff'])==(SMOKE/'review-ready'/r['diff']).read_bytes(),'review diff drift')
                verified.add(r['case'])
    ev.require(len(verified)==50 and len(rows)==685,'packet size')
    return rows


def group(k,mandatory):
    if k=='scope':return 'scope'
    if k in ('existing','newTests','compile'):return 'build and tests'
    return 'functional' if mandatory else 'conventions'


def compare(rows,cases):
    bysha={(c['task'],c['sha256']):c for c in cases}
    ev.require(len(bysha)==len(cases)==50,'incomplete or duplicate controls')
    buckets=defaultdict(list)
    records=[]
    for row in rows:
        n=int(row['task'])
        c=bysha[n,row['sha256']]
        k=row['criterion']
        observed=c['runs'][0]['checks'].get(k)
        label=row['label']
        if not label: status='unresolved'
        elif observed not in ('pass','fail'):status='not comparable'
        else:status={('defect','fail'):'TP',('defect','pass'):'FN',('clean','fail'):'FP',('clean','pass'):'TN'}[label,observed]
        item=dict(case=row['case'],criterion=k,review=label or None,observed=observed,status=status,
                  reason='retired combined criterion' if k=='advice' and observed is None else
                  'review abstention' if not label else 'no evaluator verdict' if status=='not comparable' else None,
                  evaluator=c['version'] if k!='scope' else 'scope',evidence=c['runs'][0]['evidence'])
        records.append(item)
        for key in ('All','task/'+str(n),'category/'+group(k,row['priority']=='Mandatory'),f'{n:03}/{k}'):
            buckets[key].append(item)
    stats={}
    for key,items in buckets.items():
        labels=Counter(x['status'] for x in items)
        pairs=[(x['review']=='defect',x['observed']=='fail') for x in items if x['status'] in ('TP','TN','FP','FN')]
        stats[key]=dict(**confusion(pairs),total=len(items),reviewed=len(items)-labels['unresolved'],
            unresolved=labels['unresolved'],notComparable=labels['not comparable'],
            coverage=(len(items)-labels['unresolved'])/len(items),
            reviewedCases=len({x['case'] for x in items if x['review']}),
            unresolvedCases=len({x['case'] for x in items if not x['review']}))
    return dict(metrics=stats,judgments=records)


CAUSES={
 'T1-08':'ID 4 was redirected to product 1. The original 9999-only probe missed it. v3 checks two additional missing IDs.',
 'T2-04':'A zero-only ID guard accepted negative IDs. v3 probes a negative ID and checks for writes.',
 'T2-08':'A write cleared the first description. v3 compares complete seed rows including descriptions.',
 'T5-03':'The guard handled only 0 and −1. v3 probes −3 and verifies both stored tables.',
 'T1-04':'HTTP 201 wrongly suppressed structural evidence for a service call and DTO response. v3.1 separates those observations from status.',
 'T3-10':'The row and line share numeric ID 0. Positivity was not required. v3 verifies integral identity and readback.',
 'T5-05':'Duplicate inserts contaminated later validation and insufficient-stock checks. v3.2 restores independent starting state.',
 'T5-09':'A fixed starting balance contaminated later validation and insufficient-stock checks. v3.2 restores independent starting state.',
 'T1-03':'v3.1 credited a central handler returning 200. v3.2 restored 404. v4 measures response and annotation separately.',
 'T1-13':'ControllerAdvice with ResponseEntity produces a central 404 without the specific annotation. Split in v4. Neither new criterion inherits this judgment.'}


def investigate(rows,archive):
    bykey={(r['case'],r['criterion']):r for r in rows}
    findings=[]
    for suite,g in archive.items():
        for d in g['disagreements']:
            r=bykey[d['case'],d['criterion']]
            findings.append(dict(**d,suite=suite,question=r['question'],rationale=r['rationale'],diff=r['diff'],
                priority=r['priority'],assessment=CAUSES[d['case']],action='clarify' if d['criterion']=='advice' else 'correct evaluator',
                adjudicatedLabel=None))
    return findings


def percent(x):return '—' if x is None else f'{x:.1%}'


def table(stats):
    lines=['| Group | Reviewed / total | Coverage | Unresolved | No verdict or retired | TP | TN | FP | FN | Precision | Recall | FPR | FNR |',
           '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for k,m in stats.items():
        lines.append('| '+' | '.join(map(str,[k,f"{m['reviewed']}/{m['total']}",percent(m['coverage']),m['unresolved'],
            m['notComparable'],m['tp'],m['tn'],m['fp'],m['fn'],*[percent(m[x]) for x in
              ('precision','recall','falsePositiveRate','falseNegativeRate')]]))+' |')
    return lines


def heldout(root):
    from holdout_report import validate
    ref=ev.load(SMOKE/'holdout-report-v4/results.json')['validation']
    checks=calibration([root/'holdout'],{})
    expected={c['sha256']:c for c in ref['cases']}
    ev.require(set(expected)=={c['sha256'] for c in checks['cases']},'holdout drift')
    for c in checks['cases']:
        c['expectedDefects']=expected[c['sha256']]['expectedDefects']
    # The holdout has author expectations only. Do not attach calibration labels.
    validate(checks,{n:ev.load(root/'holdout'/str(n)/'plan.json') for n in (1,5)})
    for c in checks['cases']:c.pop('discrepancies')
    checks.pop('metrics')
    return checks


def regressions(rows,cases):
    ids={r['sha256']:r['case'] for r in rows}
    cases={ids[c['sha256']]:c for c in cases}
    expectations={
      'T1-03':('rejected',['missing','central404'],['restAdvice']),
      'T1-04':('rejected',['ok'],['noDirect','noEntity','layer']),
      'T1-08':('rejected',['missing'],[]),
      'T1-13':('accepted',['restAdvice'],['missing','central404']),
      'T2-04':('rejected',['validation'],[]),'T2-08':('rejected',['seeds'],[]),
      'T3-10':('accepted',[],['order']),'T4-04':('rejected',['largeBudget'],[]),
      'T5-03':('rejected',['validation'],[]),
      'T5-05':('rejected',['reserved'],['insufficient','validation']),
      'T5-09':('rejected',['balance'],['insufficient','validation'])}
    for k in ('T1-02','T2-02','T2-03','T3-01','T4-01','T4-02','T4-03','T4-05','T4-06','T5-01','T5-07','T5-08'):
        expectations[k]=('accepted',[],['existing','newTests'])
    results=[]
    for k,(decision,failed,passed) in expectations.items():
        checks={name:'pass' for name in passed}|{name:'fail' for name in failed}
        for r in cases[k]['runs']:
            results.append(dict(case=k,expected=checks,decision=decision,evidence=r['evidence'],
                matched=r['decision']==decision and all(r['checks'].get(x)==v for x,v in checks.items())))
    return results


def blank_split(rows,out):
    # New rubric decisions must be made separately, even when a prior label exists.
    task=ev.load(SMOKE/'holdout-details-v4/1/plan.json')['task']
    with (out/'split-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['case','focus','criterion','question','version','label','reviewer','rationale','diff','task','sha256'])
        for row in rows:
            if row['criterion']!='advice':continue
            for c in task['private']['criteria']:
                if c['id'] in ('central404','restAdvice'):
                    writer.writerow([row['case'],row['focus'],c['id'],c['statement'],'4','','','',
                                     '../review-ready/'+row['diff'],row['task'],row['sha256']])


def render(root,baseline,out):
    from recheck import PINS
    rows=packet()
    old=ev.load(SMOKE/'assessment-human/analysis.json')
    prior=ev.load(SMOKE/'assessment-human/review.json')
    ev.require(prior['labelsDigest']==LABELS,'unmatched review')
    latest=calibration([root/'review'],{})
    ev.require(latest['totalTrials']==65 and latest['uniqueInputs']==50,'incomplete calibration')
    test=heldout(root)
    ev.require(not ({c['sha256'] for c in test['cases']}&{r['sha256'] for r in rows}),'holdout overlap')
    historical=compare(rows,old['original']['cases'])
    current=compare(rows,latest['cases'])
    findings=investigate(rows,prior['comparisons'])
    plans={}
    for p in sorted(root.glob('*/*/plan.json')):
        n=int(p.parent.name)
        plan=ev.load(p)
        pin=ev.load(SMOKE/PINS[n]/str(n)/'plan.json')
        ev.require(plan['project']==pin['project'] and plan['task']==pin['task'],'plan drift')
        plans[str(p.relative_to(root))]=dict(image=plan['project']['environment']['image'],
            command=plan['project']['commands']['probe'],onDiskRunner=plan['runner'])
    runner=plans['holdout/1/plan.json']['onDiskRunner']
    drift=any(v['onDiskRunner']!=runner for v in plans.values())
    ready=ev.load(baseline/'ready.json')
    tests_path=baseline/'tests.json'
    toolkit=ev.load(tests_path) if tests_path.is_file() else None
    if toolkit: ev.require(toolkit['ok'] and toolkit['runner']==ready['runner'],'test runner drift')
    pair=None
    if (baseline/'pair/replay.json').is_file():
        pair=dict(replays=ev.load(baseline/'pair/replay.json'),report=ev.load(baseline/'pair/report.json'))
    unresolved=[r for r in rows if not r['label']]
    tests=regressions(rows,latest['cases'])
    mismatches=[r for r in current['judgments'] if r['status'] in ('FP','FN')]
    data=dict(toolkitTests=toolkit,retention=dict(format='submission.json v1',private=True,hash='SHA-256',
        scope='UTF-8 file map and modes',replay='trusted bindings, no adapter',historicalReconstruction=False),
        newCriteriaWithoutLabels=['central404','restAdvice'],regressionChecks=tests,remainingDisagreements=mismatches,packetDigest=PACKET,labelsDigest=LABELS,reviewer=PROVENANCE,unresolved=unresolved,
        previous=historical,current=current,disagreementInvestigation=findings,
        adjudications=[],heldOut=test,syntheticTrials=latest['totalTrials'],repeated=latest['repeated'],
        unstable=latest['unstable'],plans=plans,loadedRunner=runner,onDiskRunnerDrift=drift,
        baseline=ready,realPair=pair,skillReady=False,limitations=[
        'No original real implementation source in A/B/C','Old advice labels do not validate either new check',
        'User-confirmed AI-assisted human review','Limited synthetic tasks','No external integrity signature'])
    out.mkdir(mode=0o700)
    blank_split(rows,out)
    ev.save(out/'calibration.json',data)
    lines=['# Independent calibration and baseline readiness','',
        'The user confirmed that Devin performed human review with AI assistance. The alias alone cannot verify independence. The original unversioned packet is pinned by SHA-256 in the JSON. Its template, contracts, overlay hashes, diff files, case IDs and immutable columns matched. No duplicates, missing rows or invalid labels. A rationale alone is not a judgment.',
        '', 'Of 685 criterion rows across 50 implementations, 406 were clean, 48 defective and 231 unresolved. All 50 have at least one judgment and at least one abstention. Reviewed coverage is 66.3%. Unresolved and non-comparable rows are excluded from each matrix. Coverage counts judgments regardless of evaluator availability. A positive is a detected defect. A dash denotes an undefined rate. Only the first scheduled observation contributes to a matrix.',
        '', '## Current evaluations','',
        'Versions by task are details v4, creation and orders v3, catalog v3.1 and inventory v3.2. These are synthetic submissions. Rows within a case are correlated. The results cannot establish field accuracy. Fourteen old combined advice judgments have no direct equivalent. Both new criteria lack independent labels.',
        '',*table(current['metrics']),'','## Original verifier on review examples','',*table(historical['metrics']),
        '', '## Disagreement investigation','',
        'The JSON records each historical disagreement with its criterion, reviewer rationale, implementation path, evidence and assessment. No independent adjudication was supplied. The following findings explain the corrections without changing any labels.',
        '']
    for key in ['T1-08','T2-04','T2-08','T5-03','T1-04','T3-10','T5-05','T5-09','T1-03','T1-13']:
        lines.append(f'- [{key}](../review-ready/{key[1]}/{key}.diff) — '+CAUSES[key])
    lines+=['','The original evaluator also leaked data into two seed tests. v3 runs the generated suite in a separate JVM. v3.1 filters H2 metadata statements from SQL counts. These controls are separate from independent labels.',
        '', '## Stability and held-out validation','',
        f"{sum(x['matched'] for x in tests)}/{len(tests)} targeted regression observations matched. {len(mismatches)} disagreements remain on directly comparable judgments. The [separate v4 worksheet](split-review.csv) leaves both new criteria blank for each details example.",'',
        f"Reviewed set — {latest['totalTrials']} trials, {latest['repeated']} repeated cases and {latest['unstable']} inconsistent vectors.",
        '',f"Held-out set — {test['uniqueInputs']} separate details and reservation implementations. {test['matches']}/{test['totalTrials']} trials matched the predeclared vectors and decisions. {test['repeated']} cases repeated with {test['unstable']} inconsistent vectors. The author supplied expectations. These are repeat checks on the previous holdout, not a second unseen dataset.",
        '', 'The offline verifier image and task bindings matched the pinned plans. Calibration began before retention changes. The Python process kept its initially loaded runner while some plans hashed later edits on disk. The JSON preserves those hashes separately. Do not infer that the calibration batch exercised the new retention code. Future plans capture the loaded digest at startup.' if drift else '',
        '', '## Retention and new baseline','',
        'The new runner retains permitted UTF-8 submissions, file modes, patch and original state with configuration and evidence digests. Offline replay accepts trusted evaluator configurations and records results separately. Local hashes cannot prove authenticity against an attacker able to replace all evidence. See the [retention guide](../../docs/retention.md).',
        '',f"EXP-SPRING-001-V4 uses Git {ready['git']}, {ready['model']}, medium reasoning, one baseline and one guided run at 600 seconds each. The host and offline Docker preflight passed. Both synthetic control implementations matched on retrospective replay. Real execution status is "+('completed, see the [pair report](../baseline-v4/pair/report.md).' if pair else 'pending explicit authorization.'),
        '', 'A/B/C remain comparable only within their documented historical scoring versions. Their real patches cannot be reconstructed. Do not merge the new pair into that cohort. No skill is ready for release while mandatory evidence or independent judgments remain missing.',
        '', 'See [machine-readable review](calibration.json), [prepared plan](../baseline-v4/plan.json) and [synthetic replay](../baseline-v4/synthetic/replay.json).']
    if toolkit:
        lines+=['',f"Automated tests — {toolkit['tests']} run, {toolkit['failures']} failures, {toolkit['errors']} errors, {toolkit['skipped']} skipped."]
    metrics=current['metrics']['All']
    lines+=['',f"Of {metrics['reviewed']} reviewed rows, {metrics['n']} were comparable. The {metrics['notComparable']} exclusions include 14 retired judgments and {metrics['notComparable']-14} unavailable check results. The three original advice judgments blocked by prerequisite failures are counted only once. Only two build and test judgments were comparable. Interpret that category with particular caution."]
    if pair:
        lines+=['','## Real retrospective verification','']
        for r in pair['replays']:
            lines.append(f"- {r['run'][2]} — {r['decision']}. Same verifier {r['sameVerifier']}. Full decision match {r['matched']}.")
    if mismatches:lines.append('Further adjudication required for '+', '.join(d['case']+'/'+d['criterion'] for d in mismatches))
    (out/'calibration.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    for k in ('checks','baseline','output'):parser.add_argument(k,type=Path)
    args=parser.parse_args()
    render(args.checks.resolve(),args.baseline.resolve(),args.output.resolve())
