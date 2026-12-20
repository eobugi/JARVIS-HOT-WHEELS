"""Synthetic conflict tests. No network, sale verification or physical identity claims."""
import unittest, copy
from dataclasses import replace
import test_v109_variant_gate as fixtures
from test_v61 import lot,row,packet,csv_rows,DAY
from jarvis_hw import variants,variant_gate_v109 as gate,sold_evidence_v59 as sold,sales_intake_v62 as intake
from app.catalog import Car

# Reuse fixture methods, not inherited tests.
R=fixtures.VariantGateTest().report
F=fixtures.VariantGateTest().ref
H='b'*64

def option(report=None,ref=None):
    return gate.triage(report or R(),[ref or F()],H)['rows'][0]['options'][0]

class V275(unittest.TestCase):
    def test_duplicate_rows(self):
        r=R();r['rows']*=2
        with self.assertRaisesRegex(ValueError,'row ID'):gate.triage(r,[F()],H)
    def test_duplicate_observation(self):
        r=R();r['rows'][0]['observations']*=2
        with self.assertRaisesRegex(ValueError,'OCR observation'):gate.triage(r,[F()],H)
    def test_bad_confidence(self):
        for c in (float('nan'),float('inf'),True,1.1,-.1):
            with self.subTest(c=c),self.assertRaises(ValueError):gate.triage(R(confidence=c),[F()],H)
    def test_bad_hash(self):
        with self.assertRaises(ValueError):gate.triage(R(),[F()],'x')
    def test_bad_refs(self):
        for kw in (dict(year='201'),dict(source='https://'),dict(collector_no=42),dict(casting='  ')):
            with self.subTest(kw=kw),self.assertRaises(ValueError):gate.triage(R(),[dict(F(),**kw)],H)
    def test_valid(self):self.assertFalse(option()['variant_confirmed'])

class V276(unittest.TestCase):
    def test_padded_ordinal(self):
        o=option(R('ABC12 48/250'),dict(F(),collector_no='048/250'))
        self.assertIn('collector_no',o['ocr_agreements']);self.assertFalse(o['conflicts'])
    def test_collector_conflict(self):
        o=option(R('ABC12 49/250'),dict(F(),collector_no='048/250'))
        self.assertIn('different_or_multiple_collector_numbers',o['conflicts']);self.assertEqual(o['evidence_level'],'conflicting_evidence')
    def test_series_conflict(self):self.assertIn('different_or_multiple_series_numbers',option(R('ABC12 2/5'))['conflicts'])
    def test_unicode_boundary(self):
        for t in ('żABC12','ABC12ą','ABC12_','ABC123'):
            with self.subTest(t=t):self.assertNotIn('code',option(R(t))['ocr_agreements'])
    def test_nested_fraction(self):self.assertNotIn('series_no',option(R('ABC12 1/5/10'))['ocr_agreements'])
    def test_empty_normalized_phrase(self):self.assertFalse(variants.contains('ABC12','!!!'))

class V277(unittest.TestCase):
    def test_catalog_ordinal_collision(self):
        a=gate.triage(R(),[dict(F(),collector_no='1/250'),dict(F(),collector_no='2/250',source='https://example.test/b')],H)
        self.assertTrue(all('catalog_code_multiple_variant_signatures' in x['conflicts'] for x in a['rows'][0]['options']))
    def test_name_boundary_collision(self):
        o=option(ref=F(casting='Alphathunder'))
        self.assertIn('normalized_casting_collision',o['conflicts'])
    def test_ambiguous_names_same_flat_key(self):
        r=R();r['rows'][0]['candidates'].append(dict(name='Alphathunder'))
        a=gate.triage(r,[F()],H)['rows'][0]['options']
        self.assertEqual(a[0]['evidence_level'],'casting_ambiguous')
    def test_same_variant_multiple_sources(self):
        a=gate.triage(R(),[F(),dict(F(),source='https://example.test/b')],H)
        self.assertTrue(all(x['evidence_level']=='exact_code_clue_review_required' and not x['confirmed'] for x in a['rows'][0]['options']))

class V278(unittest.TestCase):
    def car(self,**kw):
        c=sold.validate_lot(lot())[0];return replace(c,**kw)
    def test_explicit_code_conflict(self):
        with self.assertRaisesRegex(ValueError,'Conflicting listing identity'):packet(lot(),[row(title='Hot Wheels Toyota Supra CFH90 red code: A1B2C')])
    def test_explicit_matching_code(self):self.assertEqual(len(packet(lot(),[row(title='Hot Wheels Toyota Supra red Produktcode CFH90')])['rows']),1)
    def test_explicit_model_year(self):
        c=self.car(casting="'82 Toyota Supra")
        self.assertEqual(sold.screen(c,"Hot Wheels '94 Toyota Supra CFH90 red")['status'],'reject')
        self.assertNotEqual(sold.screen(c,"Hot Wheels '82 Toyota Supra CFH90 red 2015")['status'],'reject')
    def test_rare_conflict(self):
        c=self.car(variant='Super Treasure Hunt')
        self.assertEqual(sold.screen(c,'Hot Wheels Toyota Supra CFH90 red mainline')['status'],'reject')
    def test_rare_match_review_only(self):
        c=self.car(variant='Super Treasure Hunt')
        r=sold.screen(c,'Hot Wheels Toyota Supra CFH90 red Super Treasure Hunt');self.assertEqual(r['status'],'candidate');self.assertFalse(r['automatic_approval'])
    def test_staged_conflict(self):
        text=csv_rows([row(title='Hot Wheels Toyota Supra CFH90 red code A1B2C')]);lines=text.splitlines();t=lines[0]+';kind\n'+lines[1]+';sold\n';r=intake.stage(lot(),t,DAY)
        self.assertTrue(r['rows'][0]['blockers'])

class V279(unittest.TestCase):
    def test_variant_parameter(self):
        for q in ('VAR=123','%76%41%72=','variationId=123','variation_id=123'):
            with self.subTest(q=q),self.assertRaises(ValueError):packet(lot(),[row(url=row()['url']+'?'+q)])
    def test_invalid_path(self):
        with self.assertRaises(ValueError):packet(lot(),[row(url='https://www.ebay.de/itm/a/b/123456780001')])
    def test_valid_slug_and_tracking(self):
        p=packet(lot(),[row(url='https://www.ebay.de/itm/Toyota-Supra/123456780001?foo=bar')]);self.assertEqual(p['rows'][0]['canonical_url'],row()['url'])
    def test_malformed_csv(self):
        text=csv_rows([row()]);lines=text.splitlines();broken=lines[0]+'\n'+lines[1].rsplit(';',1)[0]+';"unterminated\n'
        with self.assertRaisesRegex(ValueError,'Malformed sold CSV'):sold.prepare(lot(),broken,DAY,reviewed=True)
    def test_no_auto_approval(self):
        p=packet(lot(),[row()]);self.assertFalse(p['pricing_approved']);self.assertFalse(p['source_verified'])
