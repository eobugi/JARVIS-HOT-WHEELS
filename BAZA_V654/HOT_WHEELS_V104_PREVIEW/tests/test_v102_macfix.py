import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis_hw import portable_sources_v92 as portable
import test_v96
import test_v101

class MacPathRegression(unittest.TestCase):
    def under_alias(self, cls, method):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); real=root/'real'; real.mkdir(); alias=root/'alias'; alias.symlink_to(real,target_is_directory=True)
            with patch.object(tempfile,'tempdir',str(alias)):
                case=cls(method); result=unittest.TestResult(); case.run(result)
            self.assertTrue(result.wasSuccessful(),str(result.errors+result.failures))
    def test_restore_with_symlink_ancestor(self):
        self.under_alias(test_v96.V92,'test_transfer_after_original_paths_gone')
    def test_lineage_with_symlink_ancestor(self):
        self.under_alias(test_v101.V98,'test_history_after_paths_removed')

class HistoricalAliases(unittest.TestCase):
    def setUp(self):
        self.sha='a'*64
        self.paths={'/var/old.png':'/new/a.png'}
        self.ledger={'events':[dict(type='relist_review',sku='R1',on='2026-12-10',photos=[dict(path='/var/old.png',sha256=self.sha)])]}
        self.report={'relist_reviews':[dict(sku='R1',on='2026-12-10',photo_sha256=[self.sha],draft=dict(sku='R1',photos=[dict(path='/private/var/old.png',sha256=self.sha)]))]}
    def test_historical_alias_without_files(self):
        paths=portable._report_paths(self.ledger,self.report,self.paths,{})
        self.assertEqual(paths['/private/var/old.png'],'/new/a.png')
        self.assertEqual(portable._relocate_report({'path':'/private/var/old.png','note':'/private/var/old.png'},paths),{'path':'/new/a.png','note':'/private/var/old.png'})
    def test_conflicting_alias(self):
        with self.assertRaisesRegex(ValueError,'Conflicting historical photo alias'):
            portable._report_paths(self.ledger,self.report,self.paths,{'/private/var/old.png':'/new/b.png'})
    def test_wrong_hash_or_identity(self):
        for field in ('hash','sku'):
            r=copy.deepcopy(self.report)
            if field=='hash':r['relist_reviews'][0]['draft']['photos'][0]['sha256']='b'*64
            else:r['relist_reviews'][0]['sku']='R2'
            with self.assertRaisesRegex(ValueError,'Historical review evidence mismatch'):
                portable._report_paths(self.ledger,r,self.paths,{})
