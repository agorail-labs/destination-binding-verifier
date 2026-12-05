# Tests for tools/demo.py: the demo's verdicts, taken from the real
# verifier on the real bundles, must equal the expected ones. Runs
# in the real-records environment:
#   PYTHONPATH=vendor/ap2-sdk python3 -m pytest tests/test_demo.py
# (or unittest). If a bundle or the verifier changes a verdict,
# this test fails rather than letting the demo drift.

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

try:
    import demo  # noqa: E402
    HAVE_DEMO_DEPS = True
except ImportError:
    demo = None
    HAVE_DEMO_DEPS = False


@unittest.skipUnless(HAVE_DEMO_DEPS,
                     "needs the real-records environment "
                     "(requirements-real.txt and PYTHONPATH)")
class DemoVerdicts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s1, cls.s2, cls.s3, cls.genuine = demo.compute()

    def test_step1_records_of_today(self):
        self.assertEqual(self.s1["mc"], "established")
        self.assertEqual(self.s1["f4"], "match_asserted")
        self.assertEqual(self.s1["f3"], "not_established")

    def test_step2_bank_record_added(self):
        self.assertEqual(self.s2["f2"], "established:B")
        self.assertEqual(self.s2["f3"], "not_established")

    def test_step3_approval_added(self):
        self.assertEqual(self.s3["f3"], "contradicted")
        self.assertEqual(self.genuine["f3"], "established")


if __name__ == "__main__":
    unittest.main()
