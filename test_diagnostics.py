import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).parent/'spring-boot-product-service'))
from private.diagnostics import summary, COUNTS


class DiagnosticTests(unittest.TestCase):
    def test_untrusted_text(self):
        entry=dict(kind='assertion',id='b'*64,level='test')
        data=dict.fromkeys(COUNTS,0)|dict(executed=1,discovered=1,failed=1,failures=[entry])
        self.assertEqual(summary(data),data)
        for extra in [dict(message='private'),dict(kind='raw message'),dict(id='private test name')]:
            with self.assertRaises(ValueError):
                summary(dict(data,failures=[entry|extra]))

    def test_inconsistent_counts(self):
        for count in (-1,True,1,100001):
            with self.assertRaises(ValueError):
                summary(dict.fromkeys(COUNTS,0)|dict(passed=count,failures=[]))

    def test_only_reviewed_runner_is_compatible(self):
        import dataset
        before,after=dataset.POST_SCORE_CHANGE
        old=dict(runner=before,runtime='pinned',criteria=['a'])
        new=dict(old,runner=after)
        self.assertTrue(dataset.compatible(old,new))
        for delta in [dict(runner='unreviewed'),dict(runtime='changed'),dict(criteria=['b'])]:
            self.assertFalse(dataset.compatible(old,new|delta))

    def test_observer_cannot_change_decision(self):
        import tempfile
        import evaluate as ev
        def broken(files, checks):
            files.clear()
            checks.clear()
            raise ValueError('private-marker')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'test'
            results=ev.run(Path(__file__).parent/'sample',out,diagnostics=broken)
            self.assertTrue(all(r['acceptance']=='accepted' for r in results))
            self.assertEqual(ev.load(out/'1/diagnostics.json'),{'status':'unavailable'})

    def test_only_root_gradle_cache_excluded(self):
        import tempfile
        from launch import copy_starter
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'source'
            for child in ['.gradle','nested/.gradle','gradle','src']:
                folder=src/child
                folder.mkdir(parents=True)
                (folder/'x').write_text('fixture')
            dst=Path(d)/'copy'
            copy_starter(src,dst)
            self.assertFalse((dst/'.gradle').exists())
            for child in ['nested/.gradle','gradle','src']:
                self.assertTrue((dst/child/'x').is_file())
