import copy,json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from jarvis_hw import fixture_auction_v230 as auction,fixture_valuation_v231 as valuation,fixture_catalog_v232 as catalog,smoke_catalog_worker_v233 as worker,smoke_cli_v234 as cli

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.directory=Path(self.tmp.name)
    def snapshot(self):return auction.create_snapshot(self.directory)

class V230(Base):
    def test_snapshot(self):
        s=self.snapshot();self.assertEqual(s['mode'],'fixture');self.assertEqual(s['link']['bid_cents'],4000);self.assertEqual(s['link']['shipping_cents'],500);self.assertFalse(s['source_authenticated']);self.assertFalse(s['live_actions'])
    def test_query_guard(self):self.assertRaises(ValueError,auction.capture,'wrong')
    def test_fresh_configuration(self):
        a=auction.configuration();a['profile']['policy']['max_total_cents']=0;self.assertEqual(auction.configuration()['profile']['policy']['max_total_cents'],5000)
    def test_existing_capture(self):
        self.snapshot();self.assertRaises(FileExistsError,self.snapshot)
    def test_capture_failure(self):
        with patch.object(auction,'capture',return_value={'state':'unavailable'}):self.assertRaises(ValueError,self.snapshot)

class V231(Base):
    def test_calculations(self):self.assertEqual(valuation.check(*valuation.bundles(self.snapshot())),dict(priced=2,unpriced=23,historical_total_cents=4500,packing_delta_eur='-2.00'))
    def test_live_refused(self):
        s=self.snapshot();s['mode']='authorized_read';self.assertRaises(ValueError,valuation.bundles,s)
    def test_tamper(self):
        a,b,c=valuation.bundles(self.snapshot());b['result']['live_price_known']=True;self.assertRaises(ValueError,valuation.check,a,b,c)
    def test_wrong_order(self):
        a,b,c=valuation.bundles(self.snapshot());self.assertRaises(ValueError,valuation.check,b,a,c)
    def test_no_sales(self):
        a,*_=valuation.bundles(self.snapshot());self.assertIsNone(a['result']['scenarios'][0]['forecast']);self.assertIsNone(a['result']['scenarios'][0]['hypothetical_historical_ceiling_eur'])

class V232(unittest.TestCase):
    def test_full_path(self):self.assertEqual(catalog.rehearse(),worker.EXPECTED)
    def test_missing_detection_required(self):
        with patch.object(catalog.inventory,'audit',return_value={'exact':True,'ok':True}):self.assertRaises(ValueError,catalog.rehearse)
    def test_corrupt_export_block_required(self):
        original=catalog.export.export
        def fake(repo,path,**kw):
            if path.name=='blocked.csv':return {'exported':1}
            return original(repo,path,**kw)
        with patch.object(catalog.export,'export',side_effect=fake):self.assertRaises(ValueError,catalog.rehearse)
    def test_bad_filter(self):
        with patch.object(catalog.search,'search',return_value={'ok':False,'matched':0}):self.assertRaises(ValueError,catalog.rehearse)

class V233(unittest.TestCase):
    def test_child(self):self.assertEqual(cli.catalog_task(),{'task':'catalog','state':'passed'})
    def test_no_inherited_secret(self):
        import os
        with patch.dict(os.environ,{'JARVIS_EBAY_ACCESS_TOKEN':'fake-secret'}):
            with patch.object(cli.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'{"task":"catalog","passed":true,"simulation":true}')) as run:
                self.assertEqual(cli.catalog_task()['state'],'passed');self.assertNotIn('JARVIS_EBAY_ACCESS_TOKEN',run.call_args.kwargs['env']);self.assertIn('-I',run.call_args.args[0])
    def test_timeout(self):
        with patch.object(cli.subprocess,'run',side_effect=subprocess.TimeoutExpired([],1)):self.assertEqual(cli.catalog_task(1)['state'],'timeout')
    def test_bad_output(self):
        for raw in [b'bad',b'{"task":"catalog","passed":1,"simulation":true}',b'{"task":"catalog","passed":true,"simulation":true,"extra":"secret"}']:
            with self.subTest(raw=raw),patch.object(cli.subprocess,'run',return_value=subprocess.CompletedProcess([],0,raw)):
                self.assertEqual(cli.catalog_task()['state'],'failed')
    def test_nonzero(self):
        with patch.object(cli.subprocess,'run',return_value=subprocess.CompletedProcess([],1,b'{"task":"catalog","passed":true,"simulation":true}')):self.assertEqual(cli.catalog_task()['state'],'failed')
    def test_bad_timeout(self):self.assertRaises(ValueError,cli.catalog_task,True)

class V234(unittest.TestCase):
    def mock_base(self,passed=True):return {'smoke_passed':passed,'tasks':[{'task':'alarms','state':'passed' if passed else 'failed'}],'physical_alarm_verified':False,'live_ebay_verified':False}
    def test_default_short(self):
        with patch.object(cli,'run_smoke',return_value=self.mock_base()),patch.object(cli,'catalog_task') as task:
            self.assertTrue(cli.run('a'*64)['smoke_passed']);task.assert_not_called()
    def test_opt_in(self):
        with patch.object(cli,'run_smoke',return_value=self.mock_base()),patch.object(cli,'catalog_task',return_value={'task':'catalog','state':'passed'}):
            r=cli.run('a'*64,include_catalog=True);self.assertTrue(r['smoke_passed']);self.assertFalse(r['physical_alarm_verified']);self.assertFalse(r['live_ebay_verified']);self.assertEqual(r['tasks'][-1]['task'],'catalog')
    def test_stop_after_failure(self):
        with patch.object(cli,'run_smoke',return_value=self.mock_base(False)),patch.object(cli,'catalog_task') as task:
            self.assertFalse(cli.run('a'*64,include_catalog=True)['smoke_passed']);task.assert_not_called()
    def test_catalog_failure(self):
        with patch.object(cli,'run_smoke',return_value=self.mock_base()),patch.object(cli,'catalog_task',return_value={'task':'catalog','state':'timeout'}):self.assertFalse(cli.run('a'*64,include_catalog=True)['smoke_passed'])
    def test_invalid_options(self):self.assertRaises(ValueError,cli.run,'a'*64,include_catalog=1)
