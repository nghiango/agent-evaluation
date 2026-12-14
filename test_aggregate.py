import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import aggregate
import evaluate as ev

sys.path.insert(0,str(Path(__file__).parent/'spring-boot-product-service'))
import dataset


class DatasetTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_stages_and_pins(self):
        orders={}
        for n in range(1,6):
            label='A' if n==1 else 'B'
            case=self.root/str(n)
            meta=dataset.configure(case,n,label,dataset.CFG['repetitions'][label])
            orders[n]=meta
            plan=ev.plan(case)
            self.assertFalse(any('Probe.java' in k or 'controls.py' in k for k in plan['source']))
            self.assertEqual(len(plan['order']),10 if n==1 else 2)
            self.assertEqual({v['model'] for v in plan['experiment']['variants']},{'gpt-6.2-sol'})
            for i in range(0,len(plan['order']),2):
                self.assertEqual({k[2] for k in plan['order'][i:i+2]},{'baseline','guided'})
        self.assertEqual(len({k[2] for k in orders[1]['order'][::2]}),2)
        self.assertEqual(sum(dataset.remaining('C',n,m)*2 for n,m in orders.items()),32)
        self.assertEqual(sum(dataset.remaining('C',n,None)*2 for n in orders),50)

    def test_mock_aggregate_and_missing(self):
        batch=self.root/'batch'
        ev.run(Path(__file__).parent/'sample',batch)
        m=ev.load(batch/'manifest.json')
        meta=dict(order=m['order'],task=m['task']['id'],git='synthetic',description='mock',
                  groups=dict(functional=['behavior'],architecture=['style']))
        aggregate.publish([(batch,meta)],self.root,'demo','1','mock')
        results=ev.load(self.root/'aggregate.json')
        self.assertEqual(results['comparisons']['All']['baseline']['accepted'],1)
        self.assertIn('demo',(self.root/'aggregate.md').read_text())
        with self.assertRaises(ValueError):
            aggregate.publish([(batch,meta)]*2,self.root,'demo','1','mock')
        (batch/'2/result.json').rename(batch/'2/interrupted.json')
        group=aggregate.compare(aggregate.read_batch(batch,meta,self.root))
        self.assertEqual(group['guided']['missing'],1)
        self.assertIsNone(group['guidedMinusBaseline']['acceptanceRate'])
        (batch/'1/agent.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'evidence changed'):
            aggregate.read_batch(batch,meta,self.root)

    def test_denominators(self):
        row=dict(status='completed',result='1',outcome='accepted',critical=[],checks={},prohibited=[],
                 failureKinds=[],durationSeconds=4,totalSeconds=7,tokens=2,costUsd=1,
                 functional={'a':'pass','b':'pass'},architecture={'c':'fail'})
        failed=dict(row,status='timed_out',failureKinds=['infrastructure'],outcome='inconclusive',
                    durationSeconds=10,tokens=None,functional={'a':None,'b':None},architecture={'c':None})
        s=aggregate.stats([row,failed])
        self.assertEqual(s['acceptanceRate'],0.5)
        self.assertEqual(s['functional'],dict(passed=2,observed=2,unavailable=2,rate=1))
        self.assertEqual(s['architecture']['rate'],0)
        self.assertEqual(s['durationSeconds']['median'],7)
        self.assertEqual(s['infrastructureFailures'],1)
        self.assertEqual(s['timeouts'],1)
        self.assertIsNone(s['tokens'])
        self.assertEqual(s['costPerAccepted'],2)

    def test_verifier_crash_is_inconclusive(self):
        case=self.root/'case'
        dataset.configure(case,2,'B',1)
        m=ev.plan(case)
        m.update(mock={},limitations=[],uncertainty='test')
        for code,kind in [(2,'evaluator'),(125,'infrastructure')]:
            raw=dict(status='failed',stdout='',stderr='',durationSeconds=1,exitCode=code)
            with patch.object(ev,'docker',return_value=raw):
                r=ev.attempt(m,m['order'][0],self.root/str(code),ev.mock_adapter)
            self.assertEqual(r['acceptance'],'inconclusive')
            self.assertEqual(r['executionStatus'],'completed')
            self.assertEqual({e['kind'] for e in r['errors']},{kind})

    def test_compile_gate_is_not_verifier_crash(self):
        case=self.root/'case'
        meta=dataset.describe(case,dataset.configure(case,2,'B',1))
        m=ev.plan(case)
        m.update(mock={},limitations=[],uncertainty='test')
        folder=self.root/'batch'
        folder.mkdir()
        ev.save(folder/'manifest.json',m)
        raw=dict(status='completed',stdout='{"compile":false}',stderr='',durationSeconds=1,exitCode=0)
        with patch.object(ev,'docker',return_value=raw):
            result=ev.attempt(m,m['order'][0],folder/'1',ev.mock_adapter)
        ev.save(folder/'1/result.json',result)
        row=aggregate.read_batch(folder,meta,self.root)[0]
        self.assertEqual(row['outcome'],'rejected')
        self.assertEqual(row['critical'],['compile'])
        self.assertEqual(row['failureKinds'],[])
        self.assertIn('created',row['skipped'])

    def test_reuse_rejects_drift(self):
        case=self.root/'case'
        meta=dataset.describe(case,dataset.configure(case,1,'A',5))
        ev.save(case/'batch.json',meta)
        for k in ['revision','model','runner','guidanceDigest','criteria','reasoning','timeoutSeconds']:
            with self.assertRaisesRegex(ValueError,'conditions changed'):
                dataset.prior_batch(case,1,{**meta,k:None})
