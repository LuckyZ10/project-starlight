"""Run with python -m unittest discover -s tests -p test_mobile_pilot.py."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))
from pilot_core import Conflict, Pilot


class PilotTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "pilot.sqlite"
        self.pilot = Pilot(self.path)
        self.pilot.init()

    def test_practice_does_not_unlock_and_retry_is_idempotent(self):
        p = self.pilot
        initial = p.view(1)
        self.assertNotIn("answer", initial["active"]["question"])
        self.assertNotIn("t1", str(initial))
        self.assertFalse(p.answer(1, "wrong", 1, "loops", "p1", 0)["correct"])
        self.assertEqual(p.view(1)["completed"], 0)
        hit = p.answer(1, "request", 1, "loops", "p1", 2)
        self.assertFalse(hit["node_completed"])
        self.assertEqual(hit, p.answer(1, "request", 1, "loops", "p1", 2))
        with self.assertRaises(Conflict):
            p.answer(1, "request", 1, "loops", "p1", 1)
        transfer = p.view(1)["active"]
        self.assertEqual(transfer["phase"], "transfer")
        self.assertNotIn("hint", transfer)
        self.assertTrue(p.answer(1, "transfer", 1, "loops", "t1", 2)["node_completed"])
        self.assertEqual(p.view(1)["active"]["id"], "totals")

    def test_publish_does_not_move_existing_student(self):
        p = self.pilot
        old = p.view(1)["active"]["body"]
        feedback = p.submit(1, "feedback", 1, "loops", "example", "用 Excel 行来解释。")
        self.assertEqual(feedback, p.submit(1, "feedback", 1, "loops", "example", "用 Excel 行来解释。"))
        self.assertEqual(p.inbox()[0]["baseline_body"], old)
        with self.assertRaises(Conflict):
            p.review(feedback["id"], 1, "publish", "理由", "证据", "新讲解")
        with self.assertRaises(ValueError):
            p.review(feedback["id"], 7, "publish", "理由", "", "新讲解")
        self.assertEqual(p.review(feedback["id"], 7, "publish", "来源已核对", "证据", "新讲解")["released_version"], 2)
        fresh = Pilot(self.path)
        self.assertEqual(fresh.view(1)["version"], 1)
        self.assertEqual(fresh.view(1)["active"]["body"], old)
        self.assertEqual(fresh.view(2)["version"], 2)
        self.assertEqual(fresh.view(2)["active"]["body"], "新讲解")
        with self.assertRaises(Conflict):
            p.review(feedback["id"], 7, "publish", "理由", "证据", "再次发布")

    def test_cannot_submit_on_locked_node_or_publish_stale_claim(self):
        p = self.pilot
        with self.assertRaises(Conflict):
            p.submit(1, "locked", 1, "totals", "example", "未解锁")
        x = p.submit(1, "first", 1, "loops", "example", "第一项反馈")["id"]
        y = p.submit(1, "second", 1, "loops", "example", "第二项反馈")["id"]
        p.review(x, 7, "publish", "核对完成", "证据", "新讲解")
        with self.assertRaises(Conflict):
            p.review(y, 7, "publish", "核对完成", "证据", "旧反馈不得覆盖")
        self.assertEqual(p.view(2)["version"], 2)

    def test_reject_does_not_change_release(self):
        p = self.pilot
        idx = p.submit(1, "report", 1, "loops", "fact", "待核实内容")["id"]
        self.assertIsNone(p.review(idx, 9, "reject", "证据不足", "")["released_version"])
        self.assertEqual(p.view(2)["version"], 1)
        self.assertEqual(p.inbox()[0]["status"], "rejected")
