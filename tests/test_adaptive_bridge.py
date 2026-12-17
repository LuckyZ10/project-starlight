from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))
from pilot_core import Conflict, Pilot


class AdaptiveBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "pilot.sqlite"
        self.pilot = Pilot(self.path)
        self.pilot.init()

    def answer(self, key, question, choice):
        return self.pilot.answer(1,key,1,"loops",question,choice)

    def test_gap_creates_private_bridge_and_only_fresh_transfer_unlocks(self):
        self.answer("start","p1",2)
        self.assertEqual(self.answer("miss","t1",0)["next_phase"],"diagnose")
        with self.assertRaises(Conflict):
            self.answer("stale","t1",2)
        self.assertEqual(self.answer("probe","loop-d1",0)["next_phase"],"bridge")
        resumed = Pilot(self.path).view(1)
        self.assertEqual((resumed["version"],resumed["completed"],resumed["active"]["support_card"]),(1,0,"loop-state@1"))
        self.assertEqual(self.pilot.view(12)["active"]["phase"],"practice")
        self.assertFalse(self.answer("miss-bridge","loop-b1",0)["node_completed"])
        correct=self.answer("bridge","loop-b1",1)
        self.assertFalse(correct["node_completed"])
        self.assertEqual(self.answer("bridge","loop-b1",1),correct)
        self.assertEqual(self.pilot.view(1)["active"]["question"]["id"],"loop-t2")
        self.assertNotIn("body",self.pilot.view(1)["active"])
        self.assertFalse(self.answer("miss-retry","loop-t2",0)["node_completed"])
        self.assertTrue(self.answer("done","loop-t2",1)["node_completed"])
        self.assertEqual(self.pilot.view(1)["active"]["id"],"totals")
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT phase FROM support").fetchone(),("done",))
            self.assertNotIn("loop-state@1",db.execute("SELECT content FROM releases WHERE version=1").fetchone()[0])

    def test_correct_diagnosis_skips_bridge_but_is_not_a_pass(self):
        self.answer("start","p1",2)
        self.answer("miss","t1",1)
        result=self.answer("probe","loop-d1",1)
        self.assertFalse(result["node_completed"])
        self.assertEqual(result["next_phase"],"retry")
        self.assertEqual(self.pilot.view(1)["completed"],0)


if __name__ == "__main__":
    unittest.main()
