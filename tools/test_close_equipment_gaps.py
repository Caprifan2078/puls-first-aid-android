import unittest
from close_equipment_gaps import missing,QUERIES,ABSTRACT
from package_review_media import read_targets
class Equipment(unittest.TestCase):
    def test_covered_abstract_and_actual(self):
        t={"equipment:home:7":{"kind":"equipment","en":"contacts","ru":"контакты"},"equipment:home:6":{"kind":"equipment","en":"thermometer","ru":"термометр"},"equipment:home:1":{"kind":"equipment","en":"gloves","ru":"перчатки"}}
        m={"review_only":[{"file":"test.jpg","labels":[{"id":"equipment:home:1"}]}]}
        todo,abstract=missing(t,m)
        self.assertEqual([x["target"] for x in todo],["equipment:home:6"])
        self.assertEqual([x["target"] for x in abstract],["equipment:home:7"])
    def test_all_inventory_entries_classified(self):
        t=read_targets()
        self.assertEqual({i for i,r in t.items() if r["kind"] in ("equipment","kit")},set(QUERIES)|ABSTRACT)
if __name__=="__main__":unittest.main()
