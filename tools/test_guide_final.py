import unittest
import collect_guide_final as f
class FinalGuideTest(unittest.TestCase):
    def test_terms_are_distinct_from_prior_passes(self):
        by_id={r["id"]:r for r in f.base.topics()}
        self.assertEqual(len(f.TERMS),63)
        for key in f.TERMS:
            r=by_id[key];terms=f.terms(r)
            self.assertTrue(terms,key)
            self.assertFalse(set(terms)&set(f.gap.alternatives(r)))
            self.assertNotIn(f.base.search_terms(r),terms)
