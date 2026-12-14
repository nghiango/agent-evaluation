import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'spring-boot-product-service'))
from independent import import_rows,compare


class ReviewImportTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(case='T1-01',criterion='missing',task='1',sha256='ref',
                      label='',reviewer='',rationale='',priority='Mandatory')
        self.review=dict(self.row,label='defect',reviewer='Devin',rationale='Handler returns 200')

    def test_invalid_packet_rows(self):
        for rows in ([],[self.row,self.row],*[ [self.review|{k:v}] for k,v in [
            ('criterion','ok'),('case','T1-02'),('label','pass'),('reviewer','Other'),
            ('rationale','   '),('sha256','other')]]):
            with self.assertRaises(ValueError):import_rows([self.row],rows)

    def test_unknowns(self):
        cases=[dict(task=1,sha256=str(n),version='4',runs=[dict(checks={},evidence='ref')]) for n in range(50)]
        for r,status in [(self.row,'unresolved'),(self.review,'not comparable')]:
            rows=import_rows([self.row],[r])
            data=compare([rows[0]|{'sha256':'0'}],cases)
            self.assertEqual(data['judgments'][0]['status'],status)
            self.assertIsNone(data['metrics']['All']['recall'])
            self.assertEqual(data['metrics']['All']['n'],0)
