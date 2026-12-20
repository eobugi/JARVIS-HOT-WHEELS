import unittest
from app import research_acceptance as ra

class ResearchAcceptanceTests(unittest.TestCase):
    def test_end_to_end(self):
        r=ra.run();self.assertTrue(r['ok'],r);self.assertEqual(len(r['checks']),5);self.assertFalse(r['business_database_used']);self.assertFalse(r['external_network_used']);self.assertEqual(r['example']['unpriced'],98)
    def test_html_field(self):
        self.assertEqual(ra.field('<textarea name="x" hidden>a&amp;b</textarea>','x'),'a&b')
        with self.assertRaises(ValueError):ra.field('<p>missing</p>','x')
    def test_fixture_missing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            r=ra.run(d);self.assertFalse(r['ok']);self.assertNotIn('example',r)
