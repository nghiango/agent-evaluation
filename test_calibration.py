import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/'spring-boot-product-service'))
from assessment import confusion, ev, analyze, calibration
from review_packet import labels
from plan_ablation import prepare
from dataset import configure


class CalibrationTests(unittest.TestCase):
    def test_positive_means_detected_defect(self):
        cm=confusion([(True,True),(True,True),(True,False),(False,False),(False,True)])
        self.assertEqual([cm[k] for k in ('tp','tn','fp','fn')],[2,1,1,1])
        self.assertEqual(cm['precision'],2/3)
        self.assertEqual(cm['recall'],2/3)
        self.assertEqual(cm['falsePositiveRate'],0.5)
        self.assertEqual(cm['falseNegativeRate'],1/3)
        self.assertIsNone(confusion([])['recall'])

    def test_partial_independent_labels(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'labels.csv'
            head='task,sha256,criterion,label,reviewer,rationale\n'
            line='1,abc,record,defect,reviewer,synthetic\n'
            p.write_text(head+line+'1,abc,ok,,,\n')
            self.assertEqual(labels(p),{(1,'abc','record'):True})
            for content in [line+line,line.replace('reviewer',''),line.replace('defect','pass')]:
                p.write_text(head+content)
                with self.assertRaises(ValueError):
                    labels(p)

    def test_ablation_is_one_group_only(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'plans'
            prepare(dest)
            p=ev.load(dest/'plan.json')
            self.assertEqual(p['attemptsIfAll'],30)
            for spec in p['design']['contrasts']:
                a,b=[dest/f"{spec['task']}-{arm}" for arm in ('full','without-'+spec['remove'])]
                full=(a/'AGENTS.md').read_text().splitlines()
                removed=tuple(p['design']['groups'][spec['remove']])
                self.assertEqual([s for s in full if not s.startswith(removed)],(b/'AGENTS.md').read_text().splitlines())
                x,y=[ev.load(path/'experiment.json') for path in (a,b)]
                self.assertEqual(x|{'id':y['id']},y)

    def test_gate_is_not_a_verifier_crash(self):
        with tempfile.TemporaryDirectory() as t:
            case=Path(t)/'case'
            configure(case,3,'CAL',1)
            m=ev.plan(case)
            m.update(mock={},limitations=[],uncertainty='controlled')
            for rc,kind in [(2,'evaluator'),(125,'infrastructure'),(137,'infrastructure')]:
                mock=dict(status='failed',exitCode=rc,stdout='',stderr='',durationSeconds=1)
                with patch.object(ev,'docker',return_value=mock):
                    r=ev.attempt(m,m['order'][0],Path(t)/str(rc),ev.mock_adapter)
                self.assertEqual(r['acceptance'],'inconclusive')
                self.assertEqual({e['kind'] for e in r['errors']},{kind})
            m['mock']={'src/test/java/com/example/product/ProductApplicationTest.java':'// forbidden'}
            with patch.object(ev,'docker') as docker:
                result=ev.attempt(m,m['order'][0],Path(t)/'scope',ev.mock_adapter)
                docker.assert_not_called()
            self.assertEqual(result['criticalFailures'],['scope'])

    def test_review_bundle(self):
        import csv
        import subprocess
        from review_packet import packet,digest
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'packet'
            packet(dest)
            with (dest/'labels.csv').open(encoding='utf-8-sig') as f:
                rows=list(csv.DictReader(f))
            self.assertFalse(labels(dest/'labels.csv'))
            repo=dest/'review-source'
            subprocess.run(['git','clone','-q',dest/'review.bundle',repo],check=True)
            def git(*args):
                return subprocess.check_output(['git',*args],cwd=repo)
            unique={r['case']:r for r in rows}
            self.assertEqual(len(unique),50)
            for case,r in unique.items():
                n=int(r['task'])
                base=f'origin/starter-{n}'
                ref='origin/'+case
                self.assertEqual(git('rev-parse',ref+'^'),git('rev-parse',base))
                self.assertEqual(git('diff',base,ref),(dest/r['diff']).read_bytes())
                names=git('diff','--name-only',base,ref).decode().splitlines()
                delta={p.removeprefix('source/'):git('show',ref+':'+p).decode() for p in names}
                self.assertEqual(digest(n,delta),r['sha256'])

    def test_review_excludes_blocks_and_repeats(self):
        from review_results import compare
        cases=[dict(task=1,sha256='abc',version='trial',stable=False,
                    runs=[dict(checks={'validation':'fail','ok':'pass','compile':'blocked'},
                               evidence='first'),dict(checks={'ok':'fail'})])]
        review={(1,'abc',k):True for k in ('validation','ok','compile')}
        result=compare(cases,review,{(1,'abc'):'T1-01'})
        self.assertEqual(result['metrics']['All']['n'],2)
        self.assertEqual(result['metrics']['All']['recall'],0.5)
        self.assertEqual(result['unobserved'][0]['criterion'],'compile')
        self.assertEqual(result['disagreements'][0]['criterion'],'ok')
        self.assertEqual(result['unstable'],1)

    def test_split_contract_preserves_gates(self):
        from private.revised import split_rubric
        with tempfile.TemporaryDirectory() as tmp:
            case=Path(tmp)/'case'
            configure(case,1,'HOLDOUT',1)
            task=ev.load(case/'task.json')
            old=task['private']['criticalFailures'].copy()
            split_rubric(task)
            ev.save(case/'task.json',task)
            private=ev.plan(case)['task']['private']
            criteria={c['id']:c['mandatory'] for c in private['criteria']}
            self.assertNotIn('advice',criteria)
            self.assertTrue(criteria['missing'])
            self.assertIn('missing',old)
            self.assertEqual(old,private['criticalFailures'])
            self.assertFalse(criteria['central404'])
            self.assertFalse(criteria['restAdvice'])

    def test_holdout_probe_command_and_adapter(self):
        from holdout import run
        from unittest.mock import patch
        # Stop before Docker and before any submission is executed.
        with tempfile.TemporaryDirectory() as tmp:
            def inspect(case,n,revision_hook):
                m=ev.plan(case)
                self.assertEqual(m['project']['commands']['probe'],['@observations','sh','/check.sh',str(n)])
                self.assertTrue(all(v['agent']=='mock@1' for v in m['experiment']['variants']))
                raise StopIteration
            def fixture(path):
                if path.name=='analysis.json':
                    return {'original':{'cases':[]}}
                return load(path)
            load=ev.load
            with patch.object(ev,'load',side_effect=fixture),patch('holdout.build',side_effect=inspect):
                for n in (1,5):
                    with self.assertRaises(StopIteration):
                        run(Path(tmp),n,[])
