import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import evaluate as ev


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.case = root / 'case'
        self.out = root / 'results'
        shutil.copytree(Path(__file__).parent / 'sample', self.case)

    def change(self, name, **fields):
        path = self.case / (name+'.json')
        ev.save(path, {**ev.load(path), **fields})

    def test_invalid_config(self):
        self.change('experiment', repetitions=0)
        with self.assertRaises(ValueError):
            ev.run(self.case,self.out)
        self.assertFalse(self.out.exists())

    def test_revision_mismatch(self):
        (self.case/'source/price.py').write_text('')
        with self.assertRaisesRegex(ValueError,'revision'):
            ev.plan(self.case)

    def test_unenforceable_cost(self):
        self.change('experiment',budget={'seconds':30,'costUsd':2})
        with self.assertRaises(ValueError):
            ev.plan(self.case)

    def test_success_and_serialization(self):
        results = ev.run(self.case,self.out)
        self.assertEqual(len(results),2)
        for i,r in enumerate(results,1):
            folder = self.out/str(i)
            self.assertEqual(ev.load(folder/'result.json'),r)
            self.assertEqual(r['acceptance'],'accepted')
            self.assertEqual(r['executionStatus'],'completed')
            self.assertEqual(len(r['findings']),3)
            for finding in r['findings']:
                ref, = finding['evidence']
                self.assertEqual(ev.evidence(folder/ref['uri']),ref)
            self.assertEqual([x['value'] for x in r['metrics'][1:]],[None,None])

    def test_comparison_and_isolation(self):
        original = ev.snapshot(self.case)
        seen = []
        def inspect(work, request, seconds):
            self.assertEqual((work/'price.py').read_text(),original['source/price.py'])
            self.assertNotIn('private',request['prompt'])
            self.assertFalse((work/'check.py').exists())
            seen.append((work, (work/'AGENTS.md').exists(),request['prompt']))
            return ev.mock_adapter(work,request,seconds)
        ev.run(self.case,self.out,inspect)
        self.assertEqual(original,ev.snapshot(self.case))
        self.assertEqual({x[1] for x in seen},{False,True})
        self.assertEqual(len({x[0] for x in seen}),2)
        self.assertEqual(len({x[2] for x in seen}),1)
        self.assertTrue(all(not x[0].exists() for x in seen))
        report = ev.load(self.out/'report.json')
        self.assertEqual(report['counts']['guided']['accepted'],1)
        self.assertEqual(len(report['comparisons']),1)
        self.assertIn('Mock simulation',(self.out/'report.md').read_text())

    def test_agent_failure(self):
        with patch.object(ev,'MOCK','raise SystemExit(3)'):
            for r in ev.run(self.case,self.out):
                self.assertEqual(r['executionStatus'],'failed')
                self.assertEqual(r['acceptance'],'inconclusive')
                self.assertEqual(r['errors'][0]['kind'],'agent')

    def test_timeout(self):
        self.change('experiment',budget={'seconds':1})
        with patch.object(ev,'MOCK','import time; time.sleep(60)'):
            for r in ev.run(self.case,self.out):
                self.assertEqual(r['executionStatus'],'timed_out')
                self.assertEqual(r['acceptance'],'inconclusive')

    def test_evaluator_crash(self):
        (self.case/'check.py').write_text('raise RuntimeError()')
        for r in ev.run(self.case,self.out):
            self.assertEqual(r['acceptance'],'inconclusive')
            self.assertEqual(r['errors'][0]['kind'],'evaluator')

    def test_failed_acceptance(self):
        ev.save(self.case/'mock.json',{})
        for r in ev.run(self.case,self.out):
            self.assertEqual(r['acceptance'],'rejected')
            self.assertEqual(r['criticalFailures'],['behavior'])

    def test_style_failure(self):
        path = self.case/'mock.json'
        ev.save(path,{'price.py':ev.load(path)['price.py'].rstrip()})
        for r in ev.run(self.case,self.out):
            self.assertEqual(r['acceptance'],'rejected')
            self.assertEqual(r['criticalFailures'],[])

    def test_critical_even_if_optional(self):
        task = ev.load(self.case/'task.json')
        task['private']['criteria'][-1]['mandatory'] = False
        ev.save(self.case/'task.json',task)
        self.change('mock', **{'check.py':'print("PASS")'})
        for r in ev.run(self.case,self.out):
            self.assertEqual(r['criticalFailures'],['scope'])
            self.assertEqual(r['acceptance'],'rejected')

    def test_untrusted_code_is_data(self):
        marker = self.out/'escaped'
        self.change('mock', **{'price.py':f'open({str(marker)!r},"w")'})
        for r in ev.run(self.case,self.out):
            self.assertEqual(r['acceptance'],'rejected')
        self.assertFalse(marker.exists())

    def test_no_host_fallback(self):
        p = ev.load(self.case/'project.json')
        p['commands']['behavior'] = ['python3','price.py']
        ev.save(self.case/'project.json',p)
        with self.assertRaisesRegex(ValueError,'image'):
            ev.plan(self.case)

    def test_codex_event_parsing(self):
        event = dict(type='turn.completed',usage=dict(input_tokens=9,output_tokens=1,cached_input_tokens=3))
        self.assertEqual(ev.usage(json.dumps(event)),(10,[event]))
        self.assertIsNone(ev.usage('invalid')[0])

    def test_codex_request_without_model_call(self):
        with patch.object(ev,'docker') as docker, patch.object(ev,'docker_control',return_value='bridge true 1'):
            ev.codex_adapter(self.case,dict(prompt='public',model='test',image='test',network='net'),5)
            args = docker.call_args.args
            self.assertIn('workspace-write',args[2])
            self.assertIn('--json',args[2])
            self.assertEqual(args[3:5],('public',5))

    def test_unresolved_critical(self):
        task = ev.load(self.case/'task.json')
        task['private']['criteria'][0]['mandatory'] = False
        ev.save(self.case/'task.json',task)
        (self.case/'check.py').write_text('raise SystemExit(2)')
        for r in ev.run(self.case,self.out):
            self.assertEqual(r['acceptance'],'inconclusive')

    def test_redaction(self):
        with patch.dict(ev.os.environ, CODEX_API_KEY='mock-secret-value'):
            ev.save(self.out, {'stdout':'mock-secret-value'})
        self.assertNotIn('mock-secret-value',self.out.read_text())

    def test_repetitions(self):
        self.change('experiment',repetitions=2)
        order = ev.plan(self.case)['order']
        self.assertEqual(order,ev.plan(self.case)['order'])
        self.assertEqual(len(set(map(tuple,order))),4)

    def test_symlink_not_followed(self):
        (self.case/'source/link').symlink_to(self.case/'task.json')
        with self.assertRaisesRegex(ValueError,'symlink'):
            ev.plan(self.case)

    def test_no_credentials_in_child(self):
        with patch.dict(ev.os.environ, {'CODEX_API_KEY':'fake', 'OTHER_SECRET':'fake'}):
            result = ev.invoke([ev.sys.executable, '-I', '-c',
                                'import os; print(sorted(os.environ))'], self.case, '', 5)
            self.assertEqual(result['exitCode'],0)
            for key in ('CODEX_API_KEY','OTHER_SECRET','HOME'):
                self.assertNotIn(key, result['stdout'])
                if key != 'HOME':
                    self.assertNotIn(key, ev.docker_env())

    def test_container_policy(self):
        with patch.object(ev,'invoke') as invoke, patch.object(ev.os,'getuid',return_value=501):
            for net in ('none','internal'):
                ev.docker(self.case,'image',['true'],'',1,net)
                argv = invoke.call_args.args[0]
                self.assertEqual(argv[argv.index('--network')+1],net)
                self.assertEqual(argv.count('--mount'),1)
                self.assertEqual(argv[argv.index('--mount')+1],f'type=bind,src={self.case},dst=/work')
                self.assertEqual(argv[argv.index('--user')+1].split(':')[0], '501')
                self.assertEqual(argv.count('-e'),1)
                self.assertIn('HOME=/tmp',argv)
                for flag in ('--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
                             '--log-driver=none'):
                    self.assertIn(flag,argv)
                self.assertNotIn('CODEX_API_KEY',argv)

    def test_network_restrictions(self):
        for layout in ('bridge false 1','bridge true 2','host true 1','bridge true 0'):
            with patch.object(ev,'docker_control',return_value=layout):
                with self.assertRaises(ValueError):
                    ev.check_network('sandbox')

    def test_preflight_only(self):
        with patch.object(ev,'mock_adapter') as adapter:
            ev.run(self.case,self.out,preflight_only=True)
            adapter.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_private_workspace_and_cleanup(self):
        paths = []
        def fail(work, request, seconds):
            paths.append(work)
            self.assertEqual(work.stat().st_mode & 0o777,0o700)
            raise ev.CleanupError('cannot confirm removal')
        with self.assertRaises(ev.CleanupError):
            ev.run(self.case,self.out,fail)
        self.assertEqual(len(paths),1)
        self.assertFalse(paths[0].exists())
        self.assertEqual(self.out.stat().st_mode & 0o777,0o700)

    def test_sensitive_streams(self):
        def noisy(work,request,seconds):
            r = ev.mock_adapter(work,request,seconds)
            r.update(stdout=json.dumps(dict(type='turn.completed',body='Bearer dummy-123')),
                     stderr='arbitrary-secret')
            return r
        ev.run(self.case,self.out,noisy)
        for path in self.out.rglob('*'):
            if path.is_file():
                self.assertNotIn('dummy-123',path.read_text())
                self.assertNotIn('arbitrary-secret',path.read_text())
        self.assertEqual(ev.load(self.out/'1/agent.json')['events'],['turn.completed'])

    def test_checker_cannot_be_in_source(self):
        project = ev.load(self.case/'project.json')
        project['commands']['behavior'][1] = 'source/price.py'
        ev.save(self.case/'project.json',project)
        with self.assertRaisesRegex(ValueError,'checker inside source'):
            ev.plan(self.case)

    def test_reject_private_inputs(self):
        (self.case/'source/.env').write_text('synthetic')
        with self.assertRaisesRegex(ValueError,'private input'):
            ev.plan(self.case)

    def test_docker_path(self):
        with patch.dict(ev.os.environ, PATH='.:/usr/bin:bin::/bin'):
            self.assertEqual(ev.docker_env()['PATH'],'/usr/bin:/bin')

    def test_preflight_probe_failure_before_dispatch(self):
        project = ev.load(self.case/'project.json')
        project['environment'] = {'image':'example@sha256:'+'a'*64}
        ev.save(self.case/'project.json', project)
        with patch.object(ev,'docker_control',return_value='unix:///fake'), \
                patch.object(ev,'docker',return_value={'status':'failed'}), \
                patch.object(ev,'mock_adapter') as adapter:
            with self.assertRaisesRegex(ValueError,'probe failed'):
                ev.run(self.case,self.out)
            adapter.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_timeout_cleanup(self):
        workspaces = []
        def timeout(work, request, seconds):
            workspaces.append(work)
            return ev.invoke([ev.sys.executable,'-I','-c','import time; time.sleep(5)'],
                             work,'',0.2)
        results = ev.run(self.case,self.out,timeout)
        self.assertTrue(all(r['executionStatus']=='timed_out' for r in results))
        self.assertTrue(all(not p.exists() for p in workspaces))

    def test_response_file_traversal(self):
        for path in ('../secret', '/tmp/outside', 'file\n.java'):
            with self.assertRaises(ValueError):
                ev.response_files({'files':[{'path':path,'content':'no'}]})

    def test_new_file_scope(self):
        rules = ['new:src/**/*.java']
        before = {'src/Old.java':'original'}
        changes = {'src/Old.java':'changed','src/X.java':'new','src/services/Y.java':'new',
                   'build.gradle':'forbidden','src/data.txt':'bad'}
        self.assertEqual(ev.scope_violations(rules,before,changes),
                         ['build.gradle','src/Old.java','src/data.txt'])

    def test_response_prompt_and_permissions(self):
        prompts = []
        def cli(args,work,prompt,seconds,**kwargs):
            self.assertIn('read-only',args)
            self.assertIn('--ephemeral',args)
            self.assertIn('shell_tool',args)
            self.assertTrue(kwargs['host_cli'])
            self.assertNotIn('private',prompt)
            self.assertNotIn('AGENTS.md',prompt)
            prompts.append(prompt)
            ev.save(Path(args[args.index('--output-last-message')+1]),
                    {'files':[{'path':'A.java','content':'class A {}'}]})
            return {'status':'completed','stdout':'','stderr':''}
        with patch.object(ev,'invoke',side_effect=cli):
            for guided in (False,True):
                with tempfile.TemporaryDirectory() as d:
                    work = Path(d)
                    files = {'start':'public'}
                    if guided:
                        files['AGENTS.md']='variant only'
                    ev.restore(work,files)
                    req = dict(protected=[self.case],model='test',prompt='public',initial=files)
                    self.assertEqual(ev.codex_adapter(work,req,10)['status'],'completed')
                    self.assertTrue((work/'A.java').exists())
        self.assertEqual(prompts[0],prompts[1])

    def test_boolean_observations(self):
        m = ev.plan(self.case)
        m['project']['environment']['image']='test'
        m['project']['commands']['probe']=['@observations','sh','/check.sh']
        raw = dict(exitCode=0,status='completed',durationSeconds=1,stderr='',
                   stdout='{"ok":true,"layer":false}')
        cache={}
        self.out.mkdir()
        with patch.object(ev,'docker',return_value=raw) as docker:
            for key,expected in [('ok','pass'),('layer','fail'),('missing','error')]:
                binding=dict(id=key,criterionIds=[key],source='probe')
                finding=ev.verify(m,binding,{}, {},self.out,cache)
                self.assertEqual(finding['status'],expected)
            docker.assert_called_once()

    def test_response_missing_host_guard(self):
        with patch.object(ev.platform,'system',return_value='Linux'):
            with self.assertRaisesRegex(ValueError,'Seatbelt'):
                ev.host_preflight([self.case])

    def test_response_rejects_enabled_tools(self):
        with patch.object(ev,'invoke',return_value=dict(status='completed',stdout='[{"enabled":true}]')):
            with self.assertRaisesRegex(ValueError,'MCP'):
                ev.check_response_tools([],self.case)

    def test_failure_diagnostic_redaction(self):
        plan = ev.plan(self.case)
        plan.update(mock=None,limitations=[],uncertainty='synthetic')
        def failed(*args):
            return dict(status='failed',exitCode=1,durationSeconds=0.1,command=[],
                        stdout=json.dumps({'type':'turn.failed','error':{
                            'message':'The model X is not supported. Bearer secret-sentinel'}}),
                        stderr='permission denied at private-sentinel')
        result=ev.attempt(plan,plan['order'][0],self.out,failed)
        self.assertEqual(ev.load(self.out/'agent.json')['diagnostic'],'model_unavailable')
        self.assertEqual(result['errors'][-1]['code'],'model_unavailable')
        self.assertNotIn('sentinel',json.dumps(result)+''.join(p.read_text() for p in self.out.iterdir()))

    def test_failure_diagnostic_fallbacks(self):
        for message,label in [('status: 429','rate_limited'),('unknown feature','cli_configuration'),
                              ('some private text','unclassified_cli_failure')]:
            self.assertEqual(ev.failure_diagnostic(dict(status='failed',stderr=message),[]),label)
        self.assertEqual(ev.failure_diagnostic(dict(status='timed_out'),[]),'timed_out')

    def test_bounded_observation_counts(self):
        m = ev.plan(self.case)
        m['project']['environment']['image']='test'
        m['project']['commands']['probe']=['@observations','sh','/check.sh']
        self.out.mkdir()
        binding=dict(id='budget',criterionIds=['budget'],source='probe')
        for value,status in [(7,'fail'),(True,'error'),(-2,'error'),('private-marker','error')]:
            raw=dict(exitCode=0,status='completed',durationSeconds=1,stderr='',
                     stdout=json.dumps({'budget':False,'measurements':{'budget':value}}))
            with patch.object(ev,'docker',return_value=raw):
                result=ev.verify(m,binding,{}, {},self.out)
            self.assertEqual(result['status'],status)
            record=ev.load(self.out/'check-budget.json')
            self.assertNotIn('private-marker',str(record))
            self.assertEqual(record.get('observedCount'),7 if status=='fail' else None)
