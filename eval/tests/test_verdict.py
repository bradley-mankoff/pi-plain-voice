"""Unit tests for the eval pass rule (eval/run.py pure functions).

The eval itself calls models and cannot run as a unit test. These tests
cover the decision logic the Bead specifies exactly: median/mean
aggregation, the statistical pass rule (paired sign tests, p < 0.05),
and the speed/cost bounds. They catch a misimplemented pass rule; they
do not cover pi CLI output parsing or judge replies.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run import decide_verdict, mean, median, paired_better_worse, sign_p, summarize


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


def rec(draft, rep, kept=7, added=2, gate="PASS", hits=0):
    return {
        "draft": draft, "repeat": rep,
        "facts_kept": kept, "facts_added": added,
        "gate": gate, "gate_hits": hits,
        "seconds": 9.0, "total_tokens": 500,
        "read_skill": True, "read_patterns": True,
        "read_humanizer": False, "tool_calls": 2,
    }


class TestStats(unittest.TestCase):
    def test_median_odd(self):
        self.assertEqual(median([9.0, 7.0, 11.0]), 9.0)

    def test_median_even(self):
        self.assertEqual(median([8.0, 10.0]), 9.0)

    def test_mean(self):
        self.assertAlmostEqual(mean([400.0, 600.0]), 500.0)


class TestSign(unittest.TestCase):
    def test_no_pairs_gives_one(self):
        self.assertEqual(sign_p(0, 0), 1.0)

    def test_single_split_gives_one(self):
        self.assertEqual(sign_p(1, 0), 1.0)
        self.assertEqual(sign_p(0, 1), 1.0)

    def test_clear_regression_is_significant(self):
        self.assertLess(sign_p(10, 0), 0.05)
        self.assertLess(sign_p(10, 2), 0.05)

    def test_close_counts_are_not_significant(self):
        self.assertGreater(sign_p(9, 7), 0.05)
        self.assertGreater(sign_p(21, 15), 0.05)

    def test_paired_counts_direction(self):
        better, worse, ties, p = paired_better_worse([7, 7, 7], [7, 6, 7], higher_is_better=True)
        self.assertEqual((better, worse, ties), (0, 1, 2))
        self.assertEqual(p, 1.0)
        better, worse, ties, p = paired_better_worse([2, 2, 2], [2, 3, 2], higher_is_better=False)
        self.assertEqual((better, worse, ties), (0, 1, 2))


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

    def test_more_gate_nonpass_fails_without_records(self):
        verdict, _ = decide_verdict(summary(), summary(nonpass=3))
        self.assertFalse(verdict)

    def test_more_gate_hits_fails_without_records(self):
        verdict, _ = decide_verdict(summary(), summary(hits=6))
        self.assertFalse(verdict)

    def test_fewer_facts_kept_fails_without_records(self):
        verdict, _ = decide_verdict(summary(), summary(facts_kept=29))
        self.assertFalse(verdict)

    def test_more_added_facts_fails_without_records(self):
        verdict, _ = decide_verdict(summary(), summary(facts_added=2))
        self.assertFalse(verdict)

    def test_pairwise_significant_loss_fails_without_baseline(self):
        verdict, _ = decide_verdict(summary(), summary(wins=2, losses=10, ties=0))
        self.assertFalse(verdict)

    def test_pairwise_close_loss_passes_without_baseline(self):
        verdict, reasons = decide_verdict(summary(), summary(wins=7, losses=9, ties=20))
        self.assertTrue(verdict, reasons)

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
    def test_gate_passes_within_aa_gap_without_records(self):
        before = summary(nonpass=1, hits=2)
        baseline = summary(nonpass=3, hits=4)
        after = summary(nonpass=3, hits=4)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_gate_fails_beyond_aa_gap_without_records(self):
        before = summary(nonpass=1, hits=2)
        baseline = summary(nonpass=2, hits=3)
        after = summary(nonpass=4, hits=2)
        verdict, _ = decide_verdict(before, after, baseline)
        self.assertFalse(verdict)

    def test_facts_kept_passes_within_aa_gap_without_records(self):
        before = summary(facts_kept=30, facts_added=1)
        baseline = summary(facts_kept=28, facts_added=3)
        after = summary(facts_kept=29, facts_added=3)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_facts_added_fails_beyond_aa_gap_without_records(self):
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

    def test_pairwise_close_loss_passes_despite_fewer_wins(self):
        before = summary()
        baseline = summary(wins=18, losses=16, ties=0)
        after = summary(wins=16, losses=19, ties=1)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)

    def test_pairwise_significant_loss_below_baseline_fails(self):
        before = summary()
        baseline = summary(wins=18, losses=16, ties=2)
        after = summary(wins=10, losses=24, ties=2)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertFalse(verdict, reasons)
        self.assertTrue(any("p=0.024" in r or "p=" in r for r in reasons))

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


class TestStatisticalVerdict(unittest.TestCase):
    def _summaries(self, before_recs, after_recs, facts_total, **pair):
        b = summarize(before_recs, facts_total)
        a = summarize(after_recs, facts_total)
        b.update(median_seconds=9.0, mean_tokens=500.0)
        a.update(median_seconds=9.0, mean_tokens=500.0)
        b.update(wins=10, losses=8, ties=18)
        a.update(wins=pair.get("wins", 10), losses=pair.get("losses", 8),
                 ties=pair.get("ties", 18))
        base = summarize(before_recs, facts_total)
        base.update(median_seconds=9.0, mean_tokens=500.0, wins=10, losses=8, ties=18)
        return b, a, base

    def test_loses_one_fact_out_of_258_passes(self):
        # 30 drafts of 7 facts (210) plus 6 drafts of 8 facts (48) = 258.
        # Both setups lose one shared fact; after loses exactly one more.
        before_recs, after_recs = [], []
        for i in range(30):
            d = "d7-%02d" % i
            kept_b, kept_a = 7, 7
            if i == 0:
                kept_b, kept_a = 6, 6  # shared loss, a tie
            if i == 1:
                kept_b, kept_a = 7, 6  # after's single extra loss
            before_recs.append(rec(d, 0, kept=kept_b, added=2))
            after_recs.append(rec(d, 0, kept=kept_a, added=2))
        for i in range(6):
            d = "d8-%02d" % i
            before_recs.append(rec(d, 0, kept=8, added=2))
            after_recs.append(rec(d, 0, kept=8, added=2))
        b, a, base = self._summaries(before_recs, after_recs, 258)
        self.assertEqual(b["facts_kept"], 257)
        self.assertEqual(a["facts_kept"], 256)
        verdict, reasons = decide_verdict(b, a, base, before_recs, after_recs)
        self.assertTrue(verdict, reasons)
        self.assertTrue(any("p=1" in r for r in reasons))

    def test_clear_kept_regression_fails(self):
        before_recs = [rec("d-%02d" % i, 0, kept=10, added=1) for i in range(12)]
        after_recs = [rec("d-%02d" % i, 0, kept=9 if i < 10 else 10, added=1)
                      for i in range(12)]
        b, a, base = self._summaries(before_recs, after_recs, 120)
        verdict, reasons = decide_verdict(b, a, base, before_recs, after_recs)
        self.assertFalse(verdict, reasons)
        self.assertTrue(any("p=" in r for r in reasons))

    def test_clear_added_regression_fails(self):
        before_recs = [rec("d-%02d" % i, 0, kept=7, added=1) for i in range(12)]
        after_recs = [rec("d-%02d" % i, 0, kept=7, added=3 if i < 10 else 1)
                      for i in range(12)]
        b, a, base = self._summaries(before_recs, after_recs, 84)
        verdict, _ = decide_verdict(b, a, base, before_recs, after_recs)
        self.assertFalse(verdict)

    def test_single_added_spike_passes(self):
        before_recs = [rec("d-%02d" % i, 0, kept=7, added=1) for i in range(12)]
        after_recs = [rec("d-%02d" % i, 0, kept=7, added=5 if i == 0 else 1)
                      for i in range(12)]
        b, a, base = self._summaries(before_recs, after_recs, 84)
        verdict, reasons = decide_verdict(b, a, base, before_recs, after_recs)
        self.assertTrue(verdict, reasons)

    def test_gate_clear_regression_fails(self):
        before_recs = [rec("d-%02d" % i, 0, hits=0, gate="PASS") for i in range(12)]
        after_recs = [rec("d-%02d" % i, 0, hits=2 if i < 10 else 0,
                          gate="FAIL" if i < 10 else "PASS") for i in range(12)]
        b, a, base = self._summaries(before_recs, after_recs, 84)
        verdict, _ = decide_verdict(b, a, base, before_recs, after_recs)
        self.assertFalse(verdict)

    def test_gate_single_hit_passes(self):
        before_recs = [rec("d-%02d" % i, 0, hits=0, gate="PASS") for i in range(12)]
        after_recs = [rec("d-%02d" % i, 0, hits=1 if i == 0 else 0,
                          gate="FAIL" if i == 0 else "PASS") for i in range(12)]
        b, a, base = self._summaries(before_recs, after_recs, 84)
        verdict, reasons = decide_verdict(b, a, base, before_recs, after_recs)
        self.assertTrue(verdict, reasons)

    def test_pairwise_15_vs_21_passes_when_not_significant(self):
        # The committed 2026-12-04 run: 15 wins vs 21 losses, A/A 19 vs 17.
        # Old rule failed on wins < baseline wins; sign test must pass it.
        before = summary()
        baseline = summary(wins=19, losses=17, ties=0)
        after = summary(wins=15, losses=21, ties=0)
        verdict, reasons = decide_verdict(before, after, baseline)
        self.assertTrue(verdict, reasons)


if __name__ == "__main__":
    unittest.main()
