"""Supplementary JUnit observations. Never feed these back into acceptance."""
import json
from pathlib import Path
import re
import tempfile
import evaluate as ev

SOURCE=Path(__file__).with_name('JUnitDiagnostics.java')
COUNTS=('discovered','executed','passed','failed','skipped','aborted','containerFailures')
CATEGORIES={'assertion','database','spring_context','parameter','linkage','timeout','exception'}
SCRIPT="""set -eu
mkdir -p /tmp/listener/META-INF/services
cat >/tmp/JUnitDiagnostics.java
javac -proc:none -cp '/deps/*' -d /tmp/listener /tmp/JUnitDiagnostics.java
echo JUnitDiagnostics >/tmp/listener/META-INF/services/org.junit.platform.launcher.TestExecutionListener
sed 's|/probe:|/tmp/listener:/probe:|' /check.sh >/tmp/replay.sh
exec sh /tmp/replay.sh "$@"
"""


def summary(data):
    ev.require(isinstance(data,dict) and set(data)=={*COUNTS,'failures'},'invalid summary')
    ev.require(all(type(data[k]) is int and 0<=data[k]<=100000 for k in COUNTS),'invalid counts')
    ev.require(data['executed']==data['passed']+data['failed']+data['aborted']
               and data['executed']<=data['discovered'],'inconsistent counts')
    items=data['failures']
    ev.require(isinstance(items,list) and len(items)==min(32,data['failed']+data['containerFailures']),
               'invalid failure count')
    for item in items:
        ev.require(isinstance(item,dict) and set(item)=={'id','kind','level'}
                   and item['kind'] in CATEGORIES and item['level'] in ('test','container')
                   and re.fullmatch('[0-9a-f]{64}',item['id']),'untrusted failure')
    return data


def observer(case):
    project=ev.load(case/'project.json')
    argv=project['commands']['probe']
    ev.require(argv[:3]==['@observations','sh','/check.sh'],'unknown verification command')
    code=SOURCE.read_text()

    def observe(files,checks):
        if checks.get('compile')!='pass':
            return dict(status='not_run',reason='compilation_unconfirmed')
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            ev.restore(work,files)
            result=ev.docker(work,project['environment']['image'],['sh','-ec',SCRIPT,'replay',*argv[3:]],
                             code,project['budget']['seconds'])
        record=dict(status='unavailable',mode='separate_replay',exitCode=result['exitCode'],
                    durationSeconds=result['durationSeconds'],listenerSha256=ev.digest(code.encode()))
        if result['exitCode']!=0:
            return record
        try:
            observed=json.loads(result['stdout'],object_pairs_hook=ev.unique)
            plans=[summary(json.loads(line[9:],object_pairs_hook=ev.unique)) for line in result['stderr'].splitlines()
                   if line.startswith('JUNIT_V1 ')]
            ev.require(isinstance(observed,dict) and 1<=len(plans)<=2,'unexpected plans')
            # Probe.tests returns before launching the second plan when no new classes exist.
            if len(plans)==1:
                ev.require(observed.get('newTests') is False and
                           not any(k.startswith('src/test/java/') and not k.endswith(('/ProductApplicationTest.java','/CatalogTest.java'))
                                   for k in files),'missing plan')
                plans.append(dict.fromkeys(COUNTS,0)|dict(failures=[]))
            for name,plan in zip(('existing','newTests'),plans):
                value=observed[name]
                ev.require(type(value) is bool,'invalid replay status')
                plan['replayPassed']=value
                plan['matchesScore']=value==(checks[name]=='pass') if checks[name] in ('pass','fail') else None
            record.update(status='observed',existing=plans[0],newTests=plans[1])
        except (ValueError,TypeError,KeyError,RecursionError):
            pass
        return record
    return observe
