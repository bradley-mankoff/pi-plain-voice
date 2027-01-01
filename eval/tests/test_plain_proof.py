"""Unit tests for the plain words proof (eval/plain_proof.py pure functions).

The proof itself calls models and cannot run as a unit test. These tests
cover the decision logic the Bead specifies on made-up results: the verdict
for one model (fewer unclear phrases, every fact kept, rewrites over eight
seconds, missing measurements never counted as good), internal-name
counting, judge reply parsing, message validation, and the report sections
that list lost facts and repeated content. The rewording and judging calls
are passed in as stand-ins at the proof's own seam; no model is called here.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plain_proof import (
    count_internal_names,
    load_messages,
    parse_facts_reply,
    parse_unclear_reply,
    render_report,
    run_proof,
    validate_messages,
    verdict_for,
)

MESSAGES_PATH = Path(__file__).resolve().parents[2] / "eval" / "plain-proof" / "messages.json"


def message(mid="msg-one", kind="closing-reply"):
    return {
        "id": mid,
        "kind": kind,
        "parts": {"body": "The zqx-3.7 indexer stopped for 4 minutes."},
        "background": "A notes app saves lessons from finished work.",
        "keep": [],
        "facts": ["the zqx-3.7 indexer stopped", "the stop lasted 4 minutes"],
        "internal_names": ["zqx-3.7", "Map service"],
    }


def record(mid="msg-one", seconds=5.0, unclear_before=3, unclear_after=1,
           facts_kept=2, facts_total=2, lost=(), changed=(), duplicated=(),
           errors=(), exit_code=0):
    return {
        "id": mid,
        "kind": "closing-reply",
        "original_parts": {"body": "The zqx-3.7 indexer stopped for 4 minutes."},
        "plain_parts": {"body": "The notes list stopped for 4 minutes."},
        "original_text": "The zqx-3.7 indexer stopped for 4 minutes.",
        "plain_text": "The notes list stopped for 4 minutes.",
        "exit_code": exit_code,
        "reason": "",
        "seconds": seconds,
        "tokens": {"input": 100, "output": 20},
        "model_returned": "fake-provider/fake-model-1",
        "internal_before": 1,
        "internal_after": 0,
        "facts_total": facts_total,
        "facts_kept": facts_kept,
        "lost": list(lost),
        "changed": list(changed),
        "added": [],
        "duplicated": list(duplicated),
        "unclear_before": None if unclear_before is None else ["unclear phrase"] * unclear_before,
        "unclear_after": None if unclear_after is None else ["unclear phrase"] * unclear_after,
        "errors": list(errors),
    }


class TestInternalNames(unittest.TestCase):
    def test_counts_each_listed_name_wherever_it_stands(self):
        text = "The zqx-3.7 indexer stopped. The Map service and the zqx-3.7 log agreed."
        self.assertEqual(count_internal_names(text, ["zqx-3.7", "Map service"]), 3)

    def test_count_ignores_case_of_letters(self):
        self.assertEqual(count_internal_names("the map service failed", ["Map service"]), 1)

    def test_no_listed_name_left_counts_zero(self):
        self.assertEqual(count_internal_names("The notes list stopped.", ["zqx-3.7"]), 0)

    def test_a_bare_id_left_alone_counts_when_the_phrase_is_also_listed(self):
        text = "The notes list stopped [zqx-3.7] and the task [k7] waited."
        names = ["zqx-3.7 indexer", "zqx-3.7", "Run k7", "k7"]
        self.assertEqual(count_internal_names(text, names), 2)

    def test_a_phrase_and_its_id_count_one_occurrence_once(self):
        text = "The zqx-3.7 indexer stopped."
        self.assertEqual(
            count_internal_names(text, ["zqx-3.7 indexer", "zqx-3.7"]), 1)

    def test_a_capitalised_bare_name_counts_only_with_its_capital(self):
        self.assertEqual(count_internal_names("The service stopped [Map].", ["Map"]), 1)
        self.assertEqual(count_internal_names("A map of the service stopped.", ["Map"]), 0)


class TestReplyParsing(unittest.TestCase):
    def test_unclear_reply_lists_the_phrases(self):
        reply = 'Here is the list: {"unclear": ["zqx-3.7 indexer", "Run k7"]}'
        self.assertEqual(parse_unclear_reply(reply), ["zqx-3.7 indexer", "Run k7"])

    def test_unclear_reply_without_json_raises(self):
        with self.assertRaises(ValueError):
            parse_unclear_reply("all clear, nothing to list")

    def test_unclear_reply_without_the_unclear_field_raises(self):
        with self.assertRaises(ValueError):
            parse_unclear_reply('{}')
        with self.assertRaises(ValueError):
            parse_unclear_reply('{"phrases": ["zqx-3.7 indexer"]}')

    def test_facts_reply_reads_kept_lost_changed_and_duplicated(self):
        reply = ('{"kept": 1, "lost": ["the stop lasted 4 minutes"], '
                 '"changed": [], "added": [], "duplicated": ["the stop, repeated"]}')
        got = parse_facts_reply(reply)
        self.assertEqual(got["kept"], 1)
        self.assertEqual(got["lost"], ["the stop lasted 4 minutes"])
        self.assertEqual(got["duplicated"], ["the stop, repeated"])

    def test_facts_reply_without_a_kept_count_raises(self):
        with self.assertRaises(ValueError):
            parse_facts_reply('{"lost": []}')

    def test_facts_reply_with_only_a_kept_count_raises(self):
        with self.assertRaises(ValueError):
            parse_facts_reply('{"kept": 2}')


class TestVerdict(unittest.TestCase):
    def test_fewer_unclear_and_every_fact_kept_pass(self):
        verdict = verdict_for([record(unclear_before=4, unclear_after=1)])
        self.assertTrue(verdict["fewer_unclear"])
        self.assertTrue(verdict["every_fact_kept"])
        self.assertEqual(verdict["over_8_seconds"], 0)

    def test_as_many_unclear_after_as_before_is_not_fewer(self):
        verdict = verdict_for([record(unclear_before=2, unclear_after=2)])
        self.assertFalse(verdict["fewer_unclear"])

    def test_a_lost_fact_means_not_every_fact_kept(self):
        verdict = verdict_for([record(facts_kept=1, lost=["the stop lasted 4 minutes"])])
        self.assertFalse(verdict["every_fact_kept"])

    def test_a_changed_meaning_means_not_every_fact_kept(self):
        verdict = verdict_for([record(facts_kept=2, changed=["4 minutes became a short time"])])
        self.assertFalse(verdict["every_fact_kept"])

    def test_missing_reader_measurement_is_never_counted_as_good(self):
        verdict = verdict_for([record(unclear_after=None)])
        self.assertFalse(verdict["fewer_unclear"])
        self.assertTrue(any("msg-one" in item for item in verdict["missing"]))

    def test_missing_facts_measurement_is_never_counted_as_good(self):
        verdict = verdict_for([record(facts_kept=None)])
        self.assertFalse(verdict["every_fact_kept"])
        self.assertTrue(any("msg-one" in item for item in verdict["missing"]))

    def test_missing_seconds_are_named_as_missing(self):
        verdict = verdict_for([record(seconds=None)])
        self.assertEqual(verdict["over_8_seconds"], 0)
        self.assertTrue(any("seconds" in item for item in verdict["missing"]))

    def test_only_rewrites_longer_than_eight_seconds_count(self):
        verdict = verdict_for([
            record("msg-one", seconds=8.0),
            record("msg-two", seconds=9.5),
            record("msg-three", seconds=3.0),
        ])
        self.assertEqual(verdict["over_8_seconds"], 1)


class TestMessagesFile(unittest.TestCase):
    def test_saved_messages_cover_every_kind_and_number_at_least_twelve(self):
        messages = load_messages(MESSAGES_PATH)
        self.assertGreaterEqual(len(messages), 12)
        kinds = {m["kind"] for m in messages}
        self.assertEqual(
            kinds, {"closing-reply", "question", "plan", "release-question", "news"})

    def test_a_set_without_a_plan_is_refused(self):
        messages = [message("msg-%02d" % i) for i in range(12)]
        with self.assertRaises(ValueError):
            validate_messages(messages)


class TestRunProofWithStandIns(unittest.TestCase):
    def test_a_refused_rewrite_is_missing_not_good_and_counts_as_refused(self):
        def reword(msg):
            return ({"parts": msg["parts"], "reason": "refused for the test",
                    "tokens": {"input": 10, "output": 2}, "model": "fake/model",
                    "exit_code": 3, "seconds": 2.0}, "")

        def unclear(text):
            return (["zqx-3.7 indexer"], "")

        def facts(facts_list, original_text, plain_text):
            raise AssertionError("a refused rewrite must not be fact-judged")

        payload = run_proof(
            [message()], model="fake/model", thinking="off",
            judge_model="fake/model", judge_thinking="off",
            reword_fn=reword, unclear_fn=unclear, facts_fn=facts)
        rec = payload["records"][0]
        self.assertEqual(payload["summary"]["refused"], 1)
        self.assertIsNone(rec["facts_kept"])
        self.assertFalse(payload["verdict"]["every_fact_kept"])
        self.assertTrue(any("msg-one" in e for e in rec["errors"]))
        self.assertTrue(any("repeats" in e for e in rec["errors"]))

    def test_a_lost_fact_from_the_judge_reaches_the_record_and_report(self):
        def reword(msg):
            return ({"parts": {"body": "The notes list stopped."}, "reason": "",
                    "tokens": {"input": 10, "output": 2}, "model": "fake/model",
                    "exit_code": 0, "seconds": 2.0}, "")

        def unclear(text):
            return ([], "")

        def facts(facts_list, original_text, plain_text):
            return ({"kept": 1, "lost": ["the stop lasted 4 minutes"],
                     "changed": [], "added": ["one new claim"], "duplicated": []}, "")

        payload = run_proof(
            [message()], model="fake/model", thinking="off",
            judge_model="fake/model", judge_thinking="off",
            reword_fn=reword, unclear_fn=unclear, facts_fn=facts)
        self.assertEqual(payload["records"][0]["lost"], ["the stop lasted 4 minutes"])
        report = render_report(payload, prompt_text="PROMPT TEXT", date_str="2027-01-01")
        self.assertIn("the stop lasted 4 minutes", report)
        self.assertIn("one new claim", report)

    def _stand_in_payload(self, facts_result):
        def reword(msg):
            return ({"parts": {"body": "The notes list stopped."}, "reason": "",
                     "tokens": {"input": 10, "output": 2}, "model": "fake/model",
                     "exit_code": 0, "seconds": 2.0}, "")

        def unclear(text):
            return ([], "")

        def facts(facts_list, original_text, plain_text):
            if facts_result is None:
                return (None, "the judge timed out")
            return (facts_result, "")

        return run_proof(
            [message()], model="fake/model", thinking="off",
            judge_model="fake/model", judge_thinking="off",
            reword_fn=reword, unclear_fn=unclear, facts_fn=facts)

    def test_a_kept_count_below_its_total_is_listed_even_with_empty_lists(self):
        payload = self._stand_in_payload(
            {"kept": 1, "lost": [], "changed": [], "added": [], "duplicated": []})
        report = render_report(payload, prompt_text="PROMPT TEXT", date_str="2027-01-01")
        self.assertIn("The zqx-3.7 indexer stopped for 4 minutes.", report)
        self.assertIn("counted only 1 of the 2 listed facts", report)

    def test_unmeasured_facts_are_not_reported_as_none_in_either_fault_section(self):
        payload = self._stand_in_payload(None)
        report = render_report(payload, prompt_text="PROMPT TEXT", date_str="2027-01-01")
        self.assertNotIn("None. Every measurement was made.", report)
        lost_section = report.split("## Plain versions that lost a fact")[1] \
            .split("## Plain versions that say the same content twice")[0]
        self.assertIn("not measured for msg-one", lost_section)
        dup_section = report.split("## Plain versions that say the same content twice")[1] \
            .split("## Per-message results")[0]
        self.assertIn("not measured for msg-one", dup_section)
        self.assertIn("The zqx-3.7 indexer stopped for 4 minutes.", report)
        self.assertIn("PROMPT TEXT", report)


if __name__ == "__main__":
    unittest.main()
