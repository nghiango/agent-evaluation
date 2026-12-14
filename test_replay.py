import unittest
from unittest.mock import patch
from pathlib import Path
import shutil
import tempfile
import evaluate as ev
from replay import replay,reconstruct


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.case=self.base/'case'
        shutil.copytree(Path(__file__).parent/'sample',self.case)
        self.output=self.base/'pair'
        self.first=self.output/'1'

    def test_roundtrip_without_adapter(self):
        ev.run(self.case,self.output)
        original=ev.snapshot(self.output)
        with patch.object(ev,'mock_adapter',side_effect=AssertionError),patch.object(ev,'codex_adapter',side_effect=AssertionError):
            for i in (1,2):
                out=self.base/str(i)
                r=replay(self.case,self.output/str(i),out)
                self.assertTrue(r['matchesOriginal'] and r['sameVerifier'])
                self.assertFalse((out/'agent.json').exists())
                with self.assertRaises(ValueError): replay(self.case,self.first,out)
        self.assertEqual(original,ev.snapshot(self.output))
        t=ev.load(self.case/'task.json')
        t['private']['evaluators'][0]['version']='other'
        ev.save(self.case/'task.json',t)
        self.assertFalse(replay(self.case,self.first,self.base/'changed')['sameVerifier'])

    def test_fail_closed(self):
        ev.run(self.case,self.output)
        with self.assertRaisesRegex(ValueError,'missing submission'):
            replay(self.case,self.base/'empty',self.base/'new')
        for name in ('submission.json','result.json','changes.json'):
            path=self.first/name
            content=path.read_bytes()
            path.write_bytes(content+b' ')
            with self.assertRaisesRegex(ValueError,'integrity'):replay(self.case,self.first,self.base/'new')
            path.write_bytes(content)
        with self.assertRaisesRegex(ValueError,'incompatible'):
            reconstruct(self.first,dict(ev.plan(self.case),revision='unknown'))

    def test_delete_add_and_modes(self):
        def adapter(work,request,seconds):
            (work/'price.py').unlink()
            (work/'extra.txt').write_text('abc')
            (work/'extra.txt').chmod(0o700)
            return dict(status='completed',exitCode=0,durationSeconds=0,stdout='',stderr='')
        ev.run(self.case,self.output,adapter)
        data,_,files,_=reconstruct(self.first,ev.plan(self.case))
        self.assertIsNone(data['patch']['price.py'])
        self.assertNotIn('price.py',files)
        self.assertEqual(data['modes']['extra.txt'],0o700)
        self.assertTrue(replay(self.case,self.first,self.base/'again')['matchesOriginal'])

    def test_sensitive_output(self):
        for name in ('.env','node_modules/test','auth.json','id_rsa','foo.pem','foo/.ssh/config'):
            self.assertFalse(ev.permitted_artifact(name,'test'))
        def adapter(work,request,seconds):
            (work/'price.py').write_text('token="test-sentinel"')
            return dict(status='completed',exitCode=0,durationSeconds=0,stdout='',stderr='')
        ev.run(self.case,self.output,adapter)
        self.assertNotIn('test-sentinel',ev.dump(ev.snapshot(self.output)))
        with self.assertRaisesRegex(ValueError,'sensitive'): replay(self.case,self.first,self.base/'new')

    def test_controlled_response_hash_index_and_retained_patch(self):
        # Exercise the real-format event and hash path without a CLI or model.
        m=ev.plan(self.case)
        m.update(mock=None,limitations=[],uncertainty='controlled')
        def controlled(work,request,seconds):
            (work/'price.py').write_text('def total(cents, count):\n    return 0\n')
            return dict(status='completed',exitCode=0,durationSeconds=0,
                        stdout='{"type":"turn.completed"}',stderr='')
        original=ev.attempt(m,m['order'][0],self.output,controlled)
        text=ev.load(self.output/'submission.json')['patch']['price.py']
        self.assertEqual(ev.load(self.output/'changes.json')['price.py'],ev.digest(text.encode()))
        self.assertEqual(original['acceptance'],'rejected')
        r=replay(self.case,self.output,self.base/'again')
        self.assertTrue(r['matchesOriginal'])
        self.assertEqual(r['criticalFailures'],['behavior'])

    def test_seal_covers_verification(self):
        ev.run(self.case,self.output)
        (self.first/'check-behavior.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'integrity'):
            replay(self.case,self.first,self.base/'new')
