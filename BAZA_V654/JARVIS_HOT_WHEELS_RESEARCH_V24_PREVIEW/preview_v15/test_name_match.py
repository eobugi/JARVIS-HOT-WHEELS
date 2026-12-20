import unittest,json
from pathlib import Path
from name_match import suggest

class MatchTests(unittest.TestCase):
 def test_exact_with_extra_text(self):
  self.assertEqual(suggest('2018 FORD MUSTANG GT SPEE BL',['2018 Ford Mustang GT'])['name'],'2018 Ford Mustang GT')
 def test_fuzzy_requires_review(self):
  x=suggest('78 DOOGE CHALLENGER SRT DEMON',["'18 Dodge Challenger SRT Demon"]);self.assertEqual(x['status'],'review_fuzzy');self.assertFalse(x['confirmed'])
 def test_ambiguity(self):
  self.assertEqual(suggest('Ford GT40 Tesla Model Y',['Ford GT40','Tesla Model Y'])['status'],'ambiguous')
 def test_empty(self):self.assertEqual(suggest('', ['Ford GT40'])['status'],'no_text')
 def test_unrelated(self):self.assertFalse(suggest('HOT WHEELS 3+',['Ford GT40','Tesla Model Y'])['name'])
 def test_nested_exact(self):self.assertEqual(suggest('FORD GT40',['Ford GT','Ford GT40'])['name'],'Ford GT40')
 def test_distinct_number_ambiguity(self):self.assertFalse(suggest('PORSCHE 911 TURBO 3.6 (964)',['Porsche 911 Turbo 3.6 (964)','Porsche 911 Turbo 3.6 (965)'])['name'])
 def test_never_confirms(self):
  for s in ('Ford GT40','Ford GT 40','HOT WHEELS',''):
   self.assertIs(suggest(s,['Ford GT40'])['confirmed'],False)
 def test_no_id_leak(self):
  p=Path(__file__).parent; names=json.loads((p/'development_names.json').read_text());self.assertTrue(all(isinstance(x,str) for x in names));self.assertNotIn('P1_C01_R01',names)
if __name__=='__main__':unittest.main()
