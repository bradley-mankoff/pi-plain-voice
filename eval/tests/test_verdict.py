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


class TestNoiseAwareVerdict(unittest.TestCase):
    def test_gate_passes_within_aa_gap(self):
        before = summary(nonpass=1, hits=2)
        baseline = summary(nonpass=3, hits=4)
        after = summary(nonpass=3, hits=4)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_gate_fails_beyond_aa_gap(self):
        before = summary(nonpass=1, hits=2)
        baseline = summary(nonpass=2, hits=3)
        after = summary(nonpass=4, hits=2)
        verdict, _ = decide_verdict(before, after, baseline)
        self.assertFalse(verdict)

    def test_facts_kept_passes_within_aa_gap(self):
        before = summary(facts_kept=30, facts_added=1)
        baseline = summary(facts_kept=28, facts_added=3)
        after = summary(facts_kept=29, facts_added=3)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_facts_added_fails_beyond_aa_gap(self):
        before = summary(facts_added=1)
        baseline = summary(facts_added=2)
        after = summary(facts_added=3)
        verdict, _ = decide_verdict(before, after, baseline)
        self.assertFalse(verdict)

    def test_pairwise_passes_when_wins_match_baseline(self):
        before = summary()
        baseline = summary(wins=16, losses=18, ties=0)
        after = summary(wins=16, losses=19, ties=1)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_pairwise_fails_when_wins_below_baseline(self):
        before = summary()
        baseline = summary(wins=18, losses=16, ties=0)
        after = summary(wins=16, losses=19, ties=1)
        verdict, _ = decide_verdict(before, after, baseline)
        self.assertFalse(verdict)

    def test_time_passes_within_aa_gap_beyond_ten_percent(self):
        before = summary(median_seconds=10.0)
        baseline = summary(median_seconds=12.0)
        after = summary(median_seconds=11.5)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_time_fails_beyond_aa_gap_and_ten_percent(self):
        before = summary(median_seconds=10.0)
        baseline = summary(median_seconds=10.5)
        after = summary(median_seconds=11.5)
        verdict, _ = decide_verdict(before, after, baseline)
        self.assertFalse(verdict)

    def test_tokens_passes_within_absolute_when_aa_tighter(self):
        before = summary(mean_tokens=1000.0)
        baseline = summary(mean_tokens=1005.0)
        after = summary(mean_tokens=1090.0)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_tokens_fail_beyond_both_bounds(self):
        before = summary(mean_tokens=1000.0)
        baseline = summary(mean_tokens=1005.0)
        after = summary(mean_tokens=1150.0)
        verdict, _ = decide_verdict(before, after, baseline)
        self.assertFalse(verdict)


if __name__ == "__main__":
    unittest.main()
