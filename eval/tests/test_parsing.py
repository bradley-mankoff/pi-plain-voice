"""Unit tests for eval parsing, judges, errors and seeding (eval/run.py).

Covers review findings that test_verdict.py misses: pi JSON parsing with
cacheRead and multiple turns, judge reply parsing, error counting, stable
pairwise seeds, and the skill-read gate on the verdict.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run import (
    build_rewrite_prompt,
    classify_reads,
    decide_verdict,
    fingerprint_setup,
    materialize_pi,
    pair_seed,
    parse_facts_reply,
    parse_pair_reply,
    parse_pi_output,
    render_report,
    summarize,
    verdict_blockers,
)


def turn_end(text=None, usage=None, calls=()):
    content = []
    if text is not None:
        content.append({"type": "text", "text": text})
    content.extend(calls)
    return json.dumps({"type": "turn_end",
                       "message": {"role": "assistant", "content": content,
                                   "usage": usage or {}}})


def msg_end(calls):
    return json.dumps({"type": "message_end",
                       "message": {"role": "assistant", "content": list(calls)}})


def read_call(cid, path):
    return {"type": "toolCall", "id": cid, "name": "read", "arguments": {"path": path}}


SAMPLE = "\n".join([
    turn_end("I'll read the skill first.",
             {"input": 100, "output": 10, "cacheRead": 500, "cacheWrite": 20},
             [read_call("c1", "/tmp/s/skills/plain-voice/SKILL.md")]),
    msg_end([read_call("c1", "/tmp/s/skills/plain-voice/SKILL.md")]),
    turn_end("Final text here.",
             {"input": 50, "output": 30, "cacheRead": 800, "cacheWrite": 0},
             [read_call("c2", "/tmp/s/skills/plain-voice/references/ai-patterns.md")]),
    msg_end([read_call("c2", "/tmp/s/skills/plain-voice/references/ai-patterns.md")]),
])


class TestParsePi(unittest.TestCase):
    def test_sums_all_turns_and_cache(self):
        parsed = parse_pi_output(SAMPLE)
        # input side: (100 + 500 + 20) + (50 + 800 + 0) = 1470
        self.assertEqual(parsed["input_tokens"], 1470)
        self.assertEqual(parsed["output_tokens"], 40)
        self.assertEqual(parsed["total_tokens"], 1510)
        self.assertEqual(parsed["text"], "Final text here.")

    def test_dedupes_tool_calls(self):
        parsed = parse_pi_output(SAMPLE)
        self.assertEqual(len(parsed["tool_calls"]), 2)
        self.assertIn("c1", parsed["tool_calls"])
        self.assertIn("c2", parsed["tool_calls"])

    def test_last_text_wins(self):
        out = "\n".join([
            turn_end("first", {"input": 10, "output": 5}),
            turn_end("second", {"input": 20, "output": 5}),
        ])
        self.assertEqual(parse_pi_output(out)["text"], "second")
        self.assertEqual(parse_pi_output(out)["total_tokens"], 40)

    def test_empty_output(self):
        parsed = parse_pi_output('{"type": "agent_start"}\nnot json\n')
        self.assertEqual(parsed["text"], "")
        self.assertEqual(parsed["total_tokens"], 0)

    def test_failed_read_marked_not_ok(self):
        out = "\n".join([
            turn_end(None, {"input": 10, "output": 5}, [read_call("c1", "/x/missing.md")]),
            json.dumps({"type": "tool_execution_end", "toolCallId": "c1",
                        "toolName": "read", "isError": True,
                        "result": {"content": [{"type": "text", "text": "ENOENT"}]}}),
            turn_end("done", {"input": 5, "output": 5}),
        ])
        parsed = parse_pi_output(out)
        self.assertIn("c1", parsed["tool_calls"])
        self.assertFalse(parsed["tool_ok"].get("c1", True))
        _, skill, patterns, _, _ = classify_reads(parsed["tool_calls"], parsed["tool_ok"])
        self.assertFalse(skill)
        self.assertFalse(patterns)

    def test_successful_read_marked_ok_via_turn_toolresults(self):
        out = "\n".join([
            turn_end(None, {"input": 10, "output": 5},
                     [read_call("c9", "/x/skills/plain-voice/SKILL.md")]),
            json.dumps({"type": "turn_end",
                        "message": {"role": "assistant", "content": [], "usage": {}},
                        "toolResults": [{"toolCallId": "c9", "toolName": "read",
                                         "isError": False}]}),
            turn_end("done", {"input": 5, "output": 5}),
        ])
        parsed = parse_pi_output(out)
        self.assertTrue(parsed["tool_ok"].get("c9"))
        _, skill, _, _, _ = classify_reads(parsed["tool_calls"], parsed["tool_ok"])
        self.assertTrue(skill)


class TestClassifyReads(unittest.TestCase):
    def test_skill_and_patterns(self):
        calls = {"c1": read_call("c1", "/x/skills/plain-voice/SKILL.md"),
                 "c2": read_call("c2", "/x/skills/plain-voice/references/ai-patterns.md")}
        paths, skill, patterns, human, n = classify_reads(calls)
        self.assertTrue(skill)
        self.assertTrue(patterns)
        self.assertFalse(human)
        self.assertEqual(n, 2)

    def test_humanizer_counted_apart(self):
        calls = {"h": read_call("h", "/x/humanizer-before/skill/SKILL.md")}
        _, skill, _, human, _ = classify_reads(calls)
        self.assertTrue(human)
        self.assertFalse(skill)

    def test_no_reads(self):
        _, skill, patterns, human, n = classify_reads({})
        self.assertFalse(skill)
        self.assertFalse(patterns)
        self.assertFalse(human)
        self.assertEqual(n, 0)

    def test_failed_read_does_not_count(self):
        calls = {"c1": read_call("c1", "/x/skills/plain-voice/references/ai-patterns.md")}
        paths, skill, patterns, _, _ = classify_reads(calls, {"c1": False})
        self.assertEqual(paths, [])
        self.assertFalse(patterns)
        self.assertFalse(skill)

    def test_failed_read_keeps_call_count(self):
        calls = {"c1": read_call("c1", "/x/skills/plain-voice/SKILL.md")}
        _, _, _, _, n = classify_reads(calls, {"c1": False})
        self.assertEqual(n, 1)


class TestJudgeParsing(unittest.TestCase):
    def test_facts_reply(self):
        kept, added = parse_facts_reply('note {"kept": 5, "added": 1} tail')
        self.assertEqual((kept, added), (5, 1))

    def test_facts_reply_bad(self):
        with self.assertRaises(ValueError):
            parse_facts_reply("no json here")

    def test_pair_reply_win(self):
        self.assertEqual(parse_pair_reply("B", ["before", "after"]), "win")
        self.assertEqual(parse_pair_reply("A", ["before", "after"]), "loss")
        self.assertEqual(parse_pair_reply("tie", ["before", "after"]), "tie")

    def test_pair_reply_swapped_order(self):
        self.assertEqual(parse_pair_reply("A", ["after", "before"]), "win")

    def test_pair_reply_bad(self):
        with self.assertRaises(ValueError):
            parse_pair_reply("C", ["before", "after"])


class TestSeed(unittest.TestCase):
    def test_stable_and_varied(self):
        self.assertEqual(pair_seed("chat-deadline", 0, 7), pair_seed("chat-deadline", 0, 7))
        self.assertNotEqual(pair_seed("chat-deadline", 0, 7), pair_seed("chat-deadline", 1, 7))
        self.assertNotEqual(pair_seed("a", 0, 7), pair_seed("b", 0, 7))


def rec(**over):
    base = {"draft": "d", "repeat": 0, "text": "t", "input_tokens": 100,
            "output_tokens": 50, "total_tokens": 150, "seconds": 3.0,
            "gate": "PASS", "gate_hits": 0, "attempts": 1, "pi_returncode": 0,
            "error": "", "tool_calls": 2, "reads": [],
            "read_skill": True, "read_patterns": True, "read_humanizer": False,
            "facts_kept": 6, "facts_added": 0}
    base.update(over)
    return base


class TestSummarizeErrors(unittest.TestCase):
    def test_counts_errors(self):
        records = [rec(), rec(error="boom", gate="ERROR", facts_error="x", facts_kept=0,
                              read_skill=False, read_patterns=False)]
        s = summarize(records, 12)
        self.assertEqual(s["rewrite_errors"], 1)
        self.assertEqual(s["facts_errors"], 1)
        self.assertEqual(s["skill_reads"], 1)

    def test_mean_tokens_uses_total(self):
        s = summarize([rec(total_tokens=100), rec(total_tokens=300)], 12)
        self.assertEqual(s["mean_tokens"], 200)


class TestBlockers(unittest.TestCase):
    def clean(self):
        return {"rewrite_errors": 0, "facts_errors": 0, "pair_errors": 0,
                "skill_reads": 5, "pattern_reads": 5, "humanizer_reads": 2}

    def test_clean_has_no_blockers(self):
        self.assertEqual(verdict_blockers(self.clean(), self.clean(), True, False), [])

    def test_rewrite_errors_block(self):
        b = self.clean()
        b["rewrite_errors"] = 1
        self.assertTrue(verdict_blockers(b, self.clean(), False, False))

    def test_facts_errors_block(self):
        b = self.clean()
        b["facts_errors"] = 1
        self.assertTrue(verdict_blockers(self.clean(), b, False, False))

    def test_pair_errors_block(self):
        b = self.clean()
        b["pair_errors"] = 1
        self.assertTrue(verdict_blockers(b, b, False, False))

    def test_zero_skill_reads_blocks(self):
        b = self.clean()
        b["skill_reads"] = 0
        blockers = verdict_blockers(b, self.clean(), False, False)
        self.assertTrue(any("SKILL.md" in x for x in blockers))

    def test_zero_pattern_reads_blocks(self):
        b = self.clean()
        b["pattern_reads"] = 0
        self.assertTrue(verdict_blockers(self.clean(), b, False, False))

    def test_missing_humanizer_blocks_only_when_needed(self):
        b = self.clean()
        b["humanizer_reads"] = 0
        self.assertTrue(verdict_blockers(b, self.clean(), True, False))
        self.assertEqual(verdict_blockers(b, self.clean(), False, False), [])

    def test_second_before_errors_block(self):
        bad = self.clean()
        bad["rewrite_errors"] = 1
        self.assertTrue(verdict_blockers(
            self.clean(), self.clean(), False, False, True, True,
            bad, False, True))

    def test_clean_baseline_has_no_blockers(self):
        self.assertEqual(verdict_blockers(
            self.clean(), self.clean(), False, False, True, True,
            self.clean(), False, True), [])

    def test_pattern_check_skipped_when_setup_has_no_file(self):
        b = self.clean()
        b["pattern_reads"] = 0
        # Baseline setup without ai-patterns.md: no blocker.
        self.assertEqual(
            verdict_blockers(b, self.clean(), False, False, False, True), [])
        # After setup with the file still blocks.
        a = self.clean()
        a["pattern_reads"] = 0
        self.assertTrue(
            verdict_blockers(self.clean(), a, False, False, False, True))


class TestPrompt(unittest.TestCase):
    def test_prompt_names_skill_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "skills" / "plain-voice"
            (skill / "references").mkdir(parents=True)
            (skill / "SKILL.md").write_text("plain voice")
            (skill / "references" / "ai-patterns.md").write_text("patterns")
            human = Path(tmp) / "humanizer" / "skill"
            human.mkdir(parents=True)
            (human / "SKILL.md").write_text("humanizer")
            prompt = build_rewrite_prompt("draft", str(skill), [str(human)])
            self.assertIn(str(skill / "SKILL.md"), prompt)
            self.assertIn("ai-patterns.md", prompt)
            self.assertIn(str(human / "SKILL.md"), prompt)
            self.assertIn("read tool", prompt)

    def test_before_setup_names_only_files_it_has(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "skills" / "plain-voice"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("plain voice, see humanizer")
            human = Path(tmp) / "humanizer" / "skill"
            human.mkdir(parents=True)
            (human / "SKILL.md").write_text("humanizer")
            prompt = build_rewrite_prompt("draft", str(skill), [str(human)])
            self.assertIn(str(skill / "SKILL.md"), prompt)
            self.assertIn(str(human / "SKILL.md"), prompt)
            self.assertNotIn("ai-patterns.md", prompt)
            self.assertNotIn("patterns 1-35", prompt)
            self.assertIn("humanizer", prompt.lower())

    def test_after_setup_names_patterns(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "skills" / "plain-voice"
            (skill / "references").mkdir(parents=True)
            (skill / "SKILL.md").write_text("plain voice")
            (skill / "references" / "ai-patterns.md").write_text("patterns")
            prompt = build_rewrite_prompt("draft", str(skill), [])
            self.assertIn("ai-patterns.md", prompt)
            self.assertIn("patterns 1-35", prompt)

    def test_worktree_recopied_not_cached(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "after"
            first = materialize_pi("WORKTREE", dest)
            self.assertTrue(Path(first["skill"]).exists())
            marker = Path(first["skill"]) / "STALE.md"
            marker.write_text("stale")
            second = materialize_pi("WORKTREE", dest)
            self.assertFalse((Path(second["skill"]) / "STALE.md").exists())

    def test_fingerprint_changes_with_skill(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text("v1")
            setup = {"skill": str(skill), "extension": str(skill / "missing.ts")}
            f1 = fingerprint_setup(setup)
            (skill / "SKILL.md").write_text("v2")
            self.assertNotEqual(f1, fingerprint_setup(setup))


class TestReport(unittest.TestCase):
    def payload(self):
        before = {"nonpass": 1, "hits": 1, "facts_kept": 10, "facts_total": 12,
                  "facts_added": 0, "wins": 0, "losses": 0, "ties": 2,
                  "median_seconds": 3.0, "mean_tokens": 500.0,
                  "rewrite_errors": 0, "facts_errors": 0, "pair_errors": 0,
                  "rewrites": 2, "skill_reads": 2, "pattern_reads": 2,
                  "humanizer_reads": 1, "tool_calls": 8}
        after = dict(before)
        return {"before_ref": "b", "before_sha": "bsha", "after_ref": "a",
                "after_sha": "asha",
                "humanizer": {"url": "u", "ref": "r", "for": "before"},
                "model": "m", "thinking": "low", "judge_model": "j",
                "judge_thinking": "low", "repeats": 1,
                "summary": {"before": before, "after": after},
                "reasons": ["gate: ok"], "verdict": "PASS",
                "records": {"before": [], "after": []}}

    def test_no_hardcoded_numbers_or_triple_spaces(self):
        drafts = [{"id": "d", "facts": ["f"]}]
        report = render_report(self.payload(), drafts)
        self.assertNotIn("here:", report)
        self.assertNotIn("   ", report)
        self.assertIn("Rewrite errors", report)
        self.assertIn("Skill reads", report)

    def test_report_shows_second_before_and_aa_gap(self):
        payload = self.payload()
        baseline = dict(payload["summary"]["before"])
        baseline["wins"] = 16
        baseline["losses"] = 18
        baseline["ties"] = 0
        payload["summary"]["baseline"] = baseline
        payload["records"]["baseline"] = []
        report = render_report(payload, [{"id": "d", "facts": ["f"]}])
        self.assertIn("Second before", report)
        self.assertIn("A/A gap", report)
        self.assertIn("second before vs before", report)
        self.assertNotIn("   ", report)


if __name__ == "__main__":
    unittest.main()
