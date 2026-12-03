"""Unit tests for the eval pass rule (eval/run.py pure functions).

The eval itself calls models and cannot run as a unit test. These tests
cover the decision logic the Bead specifies exactly: median/mean
aggregation and the five pass conditions. They catch a misimplemented
pass rule; they do not cover pi CLI output parsing or judge replies.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run import decide_verdict, mean, median


def summary(**overrides):
    base = {
        "nonpass": 2,
        "hits": 5,
        "facts_kept": 30,
        "facts_total": 36,
        "facts_added": 1,
        "wins": 10,
        "losses": 8,
        "ties": 18,
        "median_seconds": 9.0,
        "mean_tokens": 500.0,
    }
    base.update(overrides)
    return base


class TestStats(unittest.TestCase):
    def test_median_odd(self):
        self.assertEqual(median([9.0, 7.0, 11.0]), 9.0)

    def test_median_even(self):
        self.assertEqual(median([8.0, 10.0]), 9.0)

    def test_mean(self):
        self.assertAlmostEqual(mean([400.0, 600.0]), 500.0)


class TestVerdict(unittest.TestCase):
    def test_equal_setups_pass(self):
        before = summary()
        after = summary()
        verdict, reasons = decide_verdict(before, after)
        self.assertTrue(verdict, reasons)

    def test_better_after_passes(self):
        verdict, reasons = decide_verdict(
            summary(), summary(nonpass=0, hits=1, facts_added=0, wins=12, losses=4)
        )
        self.assertTrue(verdict, reasons)

    def test_more_gate_nonpass_fails(self):
        verdict, _ = decide_verdict(summary(), summary(nonpass=3))
        self.assertFalse(verdict)

    def test_more_gate_hits_fails(self):
        verdict, _ = decide_verdict(summary(), summary(hits=6))
        self.assertFalse(verdict)

    def test_fewer_facts_kept_fails(self):
        verdict, _ = decide_verdict(summary(), summary(facts_kept=29))
        self.assertFalse(verdict)

    def test_more_added_facts_fails(self):
        verdict, _ = decide_verdict(summary(), summary(facts_added=2))
        self.assertFalse(verdict)

    def test_pairwise_loss_fails(self):
        verdict, _ = decide_verdict(summary(), summary(wins=7, losses=9))
        self.assertFalse(verdict)

    def test_pairwise_tie_at_wins_passes(self):
        verdict, reasons = decide_verdict(summary(), summary(wins=8, losses=8))
        self.assertTrue(verdict, reasons)

    def test_slow_time_fails(self):
        verdict, _ = decide_verdict(summary(), summary(median_seconds=10.0))
        self.assertFalse(verdict)

    def test_time_within_ten_percent_passes(self):
        verdict, reasons = decide_verdict(summary(), summary(median_seconds=9.9))
        self.assertTrue(verdict, reasons)

    def test_costly_tokens_fail(self):
        verdict, _ = decide_verdict(summary(), summary(mean_tokens=551.0))
        self.assertFalse(verdict)


if __name__ == "__main__":
    unittest.main()
