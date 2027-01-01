"""Tests for the insider-word record, through both real programs.

bin/plain-voice-reword is run with a stand-in pi on PATH, so a test hands
it one chosen plain version (and the insider words the model named) through
a reply file, or makes pi fail or sleep. bin/plain-voice-words is run as a
program against the record in the same temporary config folder. All
messages and insider words here are made up.
"""

import json
import os
import signal
import sqlite3
import stat
import subprocess
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REWORD = ROOT / "bin" / "plain-voice-reword"
WORDS = ROOT / "bin" / "plain-voice-words"
MODEL = "fake-provider/fake-model-1"

FAKE_PI = r'''#!/usr/bin/env python3
import json, os, sys, time

stdin_text = sys.stdin.read()
log = os.environ.get("FAKE_PI_LOG")
if log:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"argv": sys.argv[1:], "stdin": stdin_text}) + "\n")

mode = os.environ.get("FAKE_PI_MODE", "ok")
if mode == "sleep":
    pid_path = os.environ.get("FAKE_PI_PID")
    if pid_path:
        with open(pid_path, "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    time.sleep(60)
    sys.exit(0)

delay = float(os.environ.get("FAKE_PI_DELAY") or 0)
if delay:
    time.sleep(delay)
if mode == "wait-release":
    release_file = os.environ["FAKE_PI_RELEASE_FILE"]
    deadline = None
    while deadline is None:
        try:
            with open(release_file, encoding="utf-8") as fh:
                deadline = float(fh.read().strip())
        except (OSError, ValueError):
            time.sleep(0.001)
    time.sleep(max(0, deadline - time.time()))

if mode == "fail":
    sys.stderr.write("stand-in pi failed\n")
    sys.exit(7)

reply_file = os.environ.get("FAKE_PI_REPLY_FILE")
if reply_file:
    with open(reply_file, encoding="utf-8") as fh:
        text = fh.read()
else:
    parts = {}
    lines = stdin_text.splitlines()
    for i, line in enumerate(lines):
        if line == "Parts:" and i + 1 < len(lines):
            parts = json.loads(lines[i + 1])
            break
    text = json.dumps({"parts": parts, "insider_words": []})

event = {
    "type": "turn_end",
    "message": {
        "role": "assistant",
        "content": [{"type": "text", "text": text}],
        "usage": {"input": 10, "output": 5, "cacheRead": 0, "cacheWrite": 0},
    },
}
print(json.dumps(event))
'''


class WordsRecordTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.bin_dir = base / "standin-bin"
        self.bin_dir.mkdir()
        fake = self.bin_dir / "pi"
        fake.write_text(FAKE_PI, encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.config_dir = base / "config"
        self.config_dir.mkdir()
        (self.config_dir / "settings.json").write_text(
            json.dumps({"model": MODEL, "thinking": "low"}), encoding="utf-8")
        self.log = base / "pi-calls.jsonl"
        self.reply_counter = 0

    # -- running the two real programs ------------------------------------

    def record_path(self):
        return self.config_dir / "words.sqlite3"

    def run_words(self, *args):
        env = dict(os.environ)
        env["PI_PLAIN_VOICE_CONFIG_DIR"] = str(self.config_dir)
        return subprocess.run(
            [str(WORDS), *args], capture_output=True, env=env)

    def words_list(self):
        proc = self.run_words()
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        out = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(list(out), ["words"])
        return out["words"]

    def find_word(self, word):
        for item in self.words_list():
            if item["word"].casefold() == word.casefold():
                return item
        return None

    def env_for(self, mode="ok", extra=None):
        env = dict(os.environ)
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["PI_PLAIN_VOICE_CONFIG_DIR"] = str(self.config_dir)
        env["FAKE_PI_LOG"] = str(self.log)
        env["FAKE_PI_MODE"] = mode
        env.update(extra or {})
        return env

    def run_reword(self, original, plain, insider_words="omit", mode="ok",
                   extra_env=None):
        self.reply_counter += 1
        reply = {"parts": plain}
        if insider_words != "omit":
            reply["insider_words"] = insider_words
        reply_file = Path(self.tmp.name) / ("reply-%d.txt" % self.reply_counter)
        reply_file.write_text(json.dumps(reply), encoding="utf-8")
        env = self.env_for(mode, {"FAKE_PI_REPLY_FILE": str(reply_file)})
        env.update(extra_env or {})
        message = {"parts": original, "background": "", "keep": []}
        proc = subprocess.run(
            [str(REWORD)], input=json.dumps(message).encode("utf-8"),
            capture_output=True, env=env)
        return types.SimpleNamespace(
            returncode=proc.returncode,
            stdout=proc.stdout.decode("utf-8", "replace"),
            stderr=proc.stderr.decode("utf-8", "replace"))

    def rewrite_replacing(self, word, sentence=None, plain_sentence=None):
        original = {"body": sentence or ("The %s saved the note." % word)}
        plain = {"body": plain_sentence or "The helper saved the note."}
        return self.run_reword(original, plain, [word])

    def pi_calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line)
                for line in self.log.read_text(encoding="utf-8").splitlines()
                if line.strip()]

    # -- recording ---------------------------------------------------------

    def test_two_rewrites_replacing_the_same_word_count_twice(self):
        first = self.rewrite_replacing(
            "Zorblax",
            "The Zorblax saved the note. The Zorblax checked the copy. "
            "Both stayed safe.",
            "The helper saved the note. The helper checked the copy. "
            "Both stayed safe.")
        self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
        after_first = self.find_word("zorblax")
        self.assertEqual(after_first["reworded"], 1)

        second = self.rewrite_replacing(
            "zorblax",
            "The zorblax sorted the list. The zorblax marked the page. "
            "Both stayed safe.",
            "The helper sorted the list. The helper marked the page. "
            "Both stayed safe.")
        self.assertEqual(second.returncode, 0, second.stderr + second.stdout)

        item = self.find_word("ZORBLAX")
        self.assertIsNotNone(item)
        self.assertEqual(item["word"], "Zorblax")
        self.assertEqual(item["reworded"], 2)
        self.assertEqual(item["kept"], 0)
        self.assertIsNone(item["mark"])
        self.assertIsNotNone(item["last"])
        self.assertGreaterEqual(item["last"], after_first["last"])
        self.assertEqual(item["examples"], [
            "The zorblax sorted the list.",
            "The zorblax marked the page.",
            "The Zorblax saved the note.",
        ])

    def test_words_are_printed_most_often_reworded_first(self):
        for _ in range(2):
            proc = self.rewrite_replacing("alpha")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        proc = self.rewrite_replacing("beta")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        words = self.words_list()
        self.assertEqual([w["word"] for w in words], ["alpha", "beta"])
        self.assertEqual([w["reworded"] for w in words], [2, 1])

    def test_same_word_named_twice_in_one_rewrite_counts_once(self):
        proc = self.run_reword(
            {"body": "The Zorblax saved the note."},
            {"body": "The helper saved the note."},
            ["Zorblax", "zorblax", " Zorblax "])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.find_word("zorblax")["reworded"], 1)

    def test_everyday_word_named_and_gone_is_recorded(self):
        proc = self.run_reword(
            {"body": "Run zq9 saved the note."},
            {"body": "The scheduled task saved the note."},
            ["Run"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("run")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 0)

    def test_word_not_in_the_original_is_not_recorded(self):
        proc = self.run_reword(
            {"body": "The helper saved the note safely."},
            {"body": "The assistant saved the note safely."},
            ["Phantomterm"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNone(self.find_word("phantomterm"))

    def test_named_word_still_in_the_plain_version_is_not_counted_reworded(self):
        proc = self.run_reword(
            {"body": "The Map service saved the note."},
            {"body": "The Map service saved the note safely."},
            ["Map"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNone(self.find_word("map"))

    def test_recorded_word_standing_in_both_versions_counts_as_kept(self):
        first = self.run_reword(
            {"body": "The Map service saved the note."},
            {"body": "The guide service saved the note."},
            ["Map"])
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

        second = self.run_reword(
            {"body": "The Map service checked the copy."},
            {"body": "The Map service checked the copy safely."},
            [])
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)

        item = self.find_word("map")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 1)
        self.assertEqual(item["examples"][0],
                         "The Map service checked the copy.")

    def test_run_counts_as_replaced_while_an_ordinary_run_stays_in_both(self):
        proc = self.run_reword(
            {"body": "Run zq9 finished. Please run the tests."},
            {"body": "The build finished. Please run the tests."},
            ["Run"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("run")
        self.assertIsNotNone(item)
        self.assertEqual(item["word"], "Run")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 0)
        self.assertEqual(item["examples"], ["Run zq9 finished."])

    def test_a_word_named_in_a_case_it_never_stands_in_is_not_recorded(self):
        proc = self.run_reword(
            {"body": "Please run the tests."},
            {"body": "Please do the tests."},
            ["Run"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNone(self.find_word("run"))

    def test_a_recorded_run_gains_no_kept_from_an_ordinary_run(self):
        first = self.run_reword(
            {"body": "Run zq9 saved the note."},
            {"body": "The scheduled task saved the note."},
            ["Run"])
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self.run_reword(
            {"body": "Please run the tests."},
            {"body": "Please run the tests safely."},
            [])
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        item = self.find_word("run")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 0)

    def test_a_word_marked_in_small_letters_counts_as_kept_in_capitals(self):
        marked = self.run_words("--explain", "spec")
        self.assertEqual(marked.returncode, 0, marked.stderr.decode("utf-8"))
        named = self.run_reword(
            {"body": "The Spec is done."},
            {"body": "The plan (Spec) is done."},
            ["Spec"])
        self.assertEqual(named.returncode, 0, named.stdout + named.stderr)
        item = self.find_word("spec")
        self.assertEqual(item["word"], "spec")
        self.assertEqual(item["reworded"], 0)
        self.assertEqual(item["kept"], 1)
        self.assertIsNotNone(item["last"])
        self.assertEqual(item["examples"], ["The Spec is done."])

        unnamed = self.run_reword(
            {"body": "The Spec is finished."},
            {"body": "The Spec is finished safely."},
            [])
        self.assertEqual(unnamed.returncode, 0, unnamed.stdout + unnamed.stderr)
        item = self.find_word("spec")
        self.assertEqual(item["kept"], 2)
        self.assertEqual(item["examples"][0], "The Spec is finished.")

    def test_a_marked_word_keeps_counting_after_it_is_first_replaced(self):
        explained = self.run_words("--explain", "spec")
        self.assertEqual(explained.returncode, 0,
                         explained.stderr.decode("utf-8"))
        replaced = self.run_reword(
            {"body": "The Spec is done."},
            {"body": "The plan is done."},
            ["Spec"])
        self.assertEqual(replaced.returncode, 0,
                         replaced.stdout + replaced.stderr)
        item = self.find_word("spec")
        self.assertEqual(item["word"], "Spec")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["mark"], "explain")

        known = self.run_words("--know", "spec")
        self.assertEqual(known.returncode, 0, known.stderr.decode("utf-8"))
        self.assertEqual(json.loads(known.stdout.decode("utf-8"))["mark"],
                         "known")

        first_kept = self.run_reword(
            {"body": "The Spec is late."},
            {"body": "The Spec is not ready."},
            [])
        self.assertEqual(first_kept.returncode, 0,
                         first_kept.stdout + first_kept.stderr)
        second_kept = self.run_reword(
            {"body": "The Spec moved."},
            {"body": "The Spec changed."},
            [])
        self.assertEqual(second_kept.returncode, 0,
                         second_kept.stdout + second_kept.stderr)
        item = self.find_word("spec")
        self.assertEqual(item["word"], "Spec")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 2)
        self.assertEqual(item["examples"], [
            "The Spec moved.",
            "The Spec is late.",
            "The Spec is done.",
        ])

    def test_a_kept_count_follows_the_spelling_named_in_this_rewrite(self):
        first = self.run_reword(
            {"body": "Importer ran."},
            {"body": "The reader ran."},
            ["Importer"])
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self.run_reword(
            {"body": "The importer ran."},
            {"body": "The reader (importer) ran."},
            ["importer"])
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        item = self.find_word("importer")
        self.assertEqual(item["word"], "Importer")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 1)
        self.assertEqual(item["examples"][0], "The importer ran.")

    def test_a_word_named_in_two_spellings_counts_the_replaced_one(self):
        proc = self.run_reword(
            {"body": "Run zq9 failed. Please run it."},
            {"body": "The job failed. Please run it."},
            ["run", "Run"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("run")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 0)
        self.assertEqual(item["examples"], ["Run zq9 failed."])

    def test_an_unclosed_fence_in_one_part_hides_no_word_in_another(self):
        proc = self.run_reword(
            {"head": "See:\n```\nls", "body": "The zorblax ran.\n```\nls"},
            {"head": "See:\n```\nls", "body": "The helper ran.\n```\nls"},
            ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["examples"], ["The zorblax ran."])

    def test_a_word_only_in_a_link_address_does_not_block_recording(self):
        # The link must stay exactly as it is, word inside it and all,
        # so matching leaves the address out. Spec in the prose is replaced.
        proc = self.run_reword(
            {"body": "The Spec is at https://x.test/spec/1."},
            {"body": "The plan is at https://x.test/spec/1."},
            ["Spec"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("spec")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)

    def test_a_word_in_backticks_in_the_original_counts_as_standing_there(self):
        proc = self.run_reword(
            {"body": "The `zorblax` saved the note."},
            {"body": "The helper saved the note."},
            ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)

    def test_a_word_left_in_backticks_in_the_plain_version_still_stands(self):
        proc = self.run_reword(
            {"body": "The zorblax saved the note."},
            {"body": "The helper (`zorblax`) saved the note."},
            ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIsNone(self.find_word("zorblax"))

    def test_a_recorded_word_in_backticks_in_both_versions_counts_as_kept(self):
        first = self.rewrite_replacing("zorblax")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self.run_reword(
            {"body": "The `zorblax` ran."},
            {"body": "The `zorblax` ran well."},
            [])
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        item = self.find_word("zorblax")
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["kept"], 1)

    def test_an_example_from_a_bulleted_message_is_the_bullet_that_used_the_word(self):
        original = {"body": (
            "## What changed\n\n"
            "- The importer reads the new file\n"
            "- The zorblax saved the note\n"
            "- The tests pass\n\n"
            "## What is next\n\n"
            "- Look at the page\n"
            "- Say yes or no")}
        plain = {"body": (
            "## What changed\n\n"
            "- The importer reads the new file\n"
            "- The helper saved the note\n"
            "- The tests pass\n\n"
            "## What is next\n\n"
            "- Look at the page\n"
            "- Say yes or no")}
        proc = self.run_reword(original, plain, ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["examples"], ["- The zorblax saved the note"])

    def test_a_term_split_across_two_lines_counts_but_gives_no_example(self):
        proc = self.run_reword(
            {"body": "The zorblax\nkeeper saved the note."},
            {"body": "The helper saved the note."},
            ["zorblax keeper"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax keeper")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["examples"], [])

    def test_an_example_from_a_table_is_the_row_that_used_the_word(self):
        original = {"body": (
            "| Part | What it does |\n"
            "| --- | --- |\n"
            "| importer | reads the file |\n"
            "| zorblax | saves the note |\n"
            "| viewer | shows the page |")}
        plain = {"body": (
            "| Part | What it does |\n"
            "| --- | --- |\n"
            "| importer | reads the file |\n"
            "| helper | saves the note |\n"
            "| viewer | shows the page |")}
        proc = self.run_reword(original, plain, ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["examples"], ["| zorblax | saves the note |"])

    def test_an_example_beside_a_fenced_block_is_the_sentence_line(self):
        # The block must stay exactly as written, word inside it and
        # all, so matching leaves fenced blocks out: the word counts
        # as replaced in the prose, and the example is the sentence.
        original = {"body": (
            "The zorblax saved the note.\n\n"
            "```\nzorblax go\n```\n")}
        plain = {"body": (
            "The helper saved the note.\n\n"
            "```\nzorblax go\n```\n")}
        proc = self.run_reword(original, plain, ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["examples"], ["The zorblax saved the note."])

    def test_an_example_from_short_lines_without_punctuation_is_one_line(self):
        original = {"body": (
            "**Done**\n"
            "The zorblax saves the note\n"
            "It passed safely")}
        plain = {"body": (
            "**Done**\n"
            "The helper saves the note\n"
            "It passed safely")}
        proc = self.run_reword(original, plain, ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["examples"], ["The zorblax saves the note"])

    def test_an_example_from_a_long_line_is_cut_to_200_with_the_word_inside(self):
        filler = "saved the note and kept it safe for the reader "
        line = filler * 7 + "zorblax saved the day " + filler * 4
        self.assertGreater(len(line), 500)
        proc = self.run_reword(
            {"body": line},
            {"body": line.replace("zorblax", "helper")},
            ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(len(item["examples"]), 1)
        example = item["examples"][0]
        self.assertLessEqual(len(example), 200)
        self.assertNotIn("\n", example)
        self.assertIn("zorblax", example)
        self.assertIn(example, line)

    def test_a_half_emoji_in_the_sentence_does_not_stop_recording(self):
        proc = self.run_reword(
            {"body": "The zorblax saved the note \ud83d today."},
            {"body": "The helper saved the note today."},
            ["zorblax"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        item = self.find_word("zorblax")
        self.assertIsNotNone(item)
        self.assertEqual(item["reworded"], 1)
        self.assertEqual(item["examples"],
                         ["The zorblax saved the note \ufffd today."])

    def test_a_reply_without_insider_words_still_rewords_and_records_nothing(self):
        proc = self.run_reword(
            {"body": "The zorblax saved the note."},
            {"body": "The helper saved the note."})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.words_list(), [])

    def test_a_malformed_insider_words_list_never_costs_the_plain_version(self):
        # The list only feeds the record. Null, a bare string, or
        # entries that are not strings count as naming nothing (or,
        # for a mixed list, name only the string entries); the plain
        # version goes back either way.
        for insider_words in (None, "zorblax"):
            with self.subTest(insider_words=insider_words):
                proc = self.run_reword(
                    {"body": "The zorblax saved the note."},
                    {"body": "The helper saved the note."},
                    insider_words)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(self.words_list(), [])
        proc = self.run_reword(
            {"body": "The zorblax saved the note."},
            {"body": "The helper saved the note."},
            ["zorblax", 3, None])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(self.find_word("zorblax")["reworded"], 1)

    def test_two_rewrites_ending_together_both_reach_the_record(self):
        # Both stand-in pi processes are held until both have started,
        # then released at one shared instant in the future, so the two
        # rewrites end together. Half the tries start with no record at
        # all, which is where a lost count hides, and half with the
        # word already recorded, which exercises the update path; the
        # tries repeat because one pair could still miss a race by luck.
        release = Path(self.tmp.name) / "release.txt"
        for attempt in range(20):
            for suffix in ("", "-wal", "-shm", "-journal"):
                Path(str(self.record_path()) + suffix).unlink(missing_ok=True)
            release.unlink(missing_ok=True)
            if attempt % 2:
                seeded = self.run_words("--know", "zorblax")
                self.assertEqual(seeded.returncode, 0)
            baseline = len(self.pi_calls())
            procs = []
            try:
                for tag in ("one", "two"):
                    original = {"body": "The zorblax saved the %s note." % tag}
                    plain = {"body": "The helper saved the %s note." % tag}
                    reply_file = Path(self.tmp.name) / (
                        "race-%d-%s.txt" % (attempt, tag))
                    reply_file.write_text(json.dumps(
                        {"parts": plain, "insider_words": ["zorblax"]}),
                        encoding="utf-8")
                    message = {"parts": original, "background": "", "keep": []}
                    env = self.env_for("wait-release", {
                        "FAKE_PI_REPLY_FILE": str(reply_file),
                        "FAKE_PI_RELEASE_FILE": str(release),
                    })
                    procs.append(subprocess.Popen(
                        [str(REWORD)], stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env))
                    procs[-1].stdin.write(json.dumps(message).encode("utf-8"))
                    procs[-1].stdin.close()
                started_deadline = time.time() + 15
                while time.time() < started_deadline:
                    try:
                        started = len(self.pi_calls())
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        started = baseline
                    if started >= baseline + 2:
                        break
                    for proc in procs:
                        self.assertIsNone(proc.poll())
                    time.sleep(0.005)
                self.assertGreaterEqual(len(self.pi_calls()), baseline + 2)
                staged = release.with_suffix(".tmp")
                staged.write_text(repr(time.time() + 0.05), encoding="utf-8")
                staged.replace(release)
                for proc in procs:
                    out, err = proc.communicate(timeout=30)
                    self.assertEqual(proc.returncode, 0,
                                     err.decode("utf-8", "replace"))
                    self.assertEqual(json.loads(out)["reason"], "")
            finally:
                for proc in procs:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=10)
            item = self.find_word("zorblax")
            self.assertIsNotNone(item, "attempt %d" % attempt)
            self.assertEqual(item["reworded"], 2, "attempt %d" % attempt)
            self.assertEqual(item["mark"],
                             "known" if attempt % 2 else None,
                             "attempt %d" % attempt)
            self.assertEqual(sorted(item["examples"]), sorted([
                "The zorblax saved the one note.",
                "The zorblax saved the two note.",
            ]), "attempt %d" % attempt)

    # -- marks --------------------------------------------------------------

    def test_know_adds_an_unrecorded_word_with_zero_counts(self):
        proc = self.run_words("--know", "zorblax")
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        item = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(item, {
            "word": "zorblax", "reworded": 0, "kept": 0,
            "mark": "known", "last": None, "examples": [],
        })

    def test_know_and_explain_match_whatever_the_case(self):
        proc = self.rewrite_replacing("Blorple")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        item = json.loads(self.run_words("--KNOW", "bLoRpLe").stdout.decode("utf-8"))
        self.assertEqual(item["word"], "Blorple")
        self.assertEqual(item["mark"], "known")
        self.assertEqual(item["reworded"], 1)

        item = json.loads(
            self.run_words("--Explain", "BLORPLE").stdout.decode("utf-8"))
        self.assertEqual(item["word"], "Blorple")
        self.assertEqual(item["mark"], "explain")
        self.assertEqual(item["reworded"], 1)

        item = json.loads(
            self.run_words("--explain", "Newterm").stdout.decode("utf-8"))
        self.assertEqual(item, {
            "word": "Newterm", "reworded": 0, "kept": 0,
            "mark": "explain", "last": None, "examples": [],
        })

    def test_the_next_rewrite_prompt_follows_the_marks(self):
        self.assertEqual(self.run_words("--know", "Zorblax").returncode, 0)
        self.assertEqual(self.run_words("--explain", "Map").returncode, 0)
        proc = self.rewrite_replacing("blorple")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        if self.log.exists():
            self.log.unlink()

        proc = self.run_reword(
            {"body": "The zorblax and the Map and the blorple rested."},
            {"body": "Everything rested."},
            [])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        stdin_text = self.pi_calls()[-1]["stdin"]
        self.assertIn("A word marked known stays as it is", stdin_text)
        self.assertIn("A word marked explain is explained", stdin_text)
        self.assertIn('"known": ["Zorblax"]', stdin_text)
        # Only words he marked are sent: blorple has no mark, so it is
        # not listed at all, and the prompt's rule for every other
        # insider word is what explains it.
        self.assertIn('"explain": ["Map"]', stdin_text)
        self.assertNotIn('"blorple"', stdin_text.split("Insider word marks:")[1].split("Parts:")[0])
        self.assertIn('"insider_words"', stdin_text)

    # -- only an accepted rewrite writes ------------------------------------

    def seed_and_snapshot(self):
        self.assertEqual(self.run_words("--know", "Seedword").returncode, 0)
        listed = self.run_words()
        self.assertEqual(listed.returncode, 0)
        return listed.stdout, self.record_path().read_bytes()

    def assert_record_unchanged(self, snapshot):
        listed, data = snapshot
        proc = self.run_words()
        self.assertEqual(proc.stdout, listed)
        self.assertEqual(self.record_path().read_bytes(), data)

    def test_a_refused_rewrite_leaves_the_record_as_it_was(self):
        snapshot = self.seed_and_snapshot()
        proc = self.run_reword(
            {"body": "The zorblax returned 503 in the night."},
            {"body": "The helper failed in the night."},
            ["zorblax"])
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assert_record_unchanged(snapshot)

    def test_a_failed_rewrite_leaves_the_record_as_it_was(self):
        snapshot = self.seed_and_snapshot()
        proc = self.run_reword(
            {"body": "The zorblax saved the note."},
            {"body": "The helper saved the note."},
            ["zorblax"], mode="fail")
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assert_record_unchanged(snapshot)

    def test_a_rewrite_ended_from_outside_leaves_the_record_as_it_was(self):
        snapshot = self.seed_and_snapshot()
        pid_file = Path(self.tmp.name) / "standin-pi.pid"
        env = self.env_for("sleep", {"FAKE_PI_PID": str(pid_file)})
        message = {"parts": {"body": "The zorblax saved the note."},
                   "background": "", "keep": []}
        proc = subprocess.Popen(
            [str(REWORD)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=env)
        standin_pid = None
        try:
            proc.stdin.write(json.dumps(message).encode("utf-8"))
            proc.stdin.close()
            deadline = time.time() + 10
            while not pid_file.exists() and time.time() < deadline:
                self.assertIsNone(proc.poll())
                time.sleep(0.05)
            self.assertTrue(pid_file.exists(), "stand-in pi never started")
            standin_pid = int(pid_file.read_text(encoding="utf-8"))
            proc.send_signal(signal.SIGTERM)
            self.assertEqual(proc.wait(timeout=10), 128 + signal.SIGTERM)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
            proc.stdout.close()
            proc.stderr.close()
            if standin_pid is not None:
                try:
                    os.kill(standin_pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        self.assert_record_unchanged(snapshot)

    # -- empty, wrong arguments, unusable record -----------------------------

    def test_an_empty_record_prints_an_empty_list_exit_0(self):
        proc = self.run_words()
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        self.assertEqual(json.loads(proc.stdout.decode("utf-8")), {"words": []})

    def test_wrong_arguments_end_with_2(self):
        for args in (["--know"], ["--explain"], ["--bogus"], ["oneword"],
                     ["--know", "a", "extra"], ["--know", ""],
                     ["--know", "   "], ["--know=zorblax"]):
            with self.subTest(args=args):
                proc = self.run_words(*args)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, b"")

    def test_an_unusable_record_ends_the_words_program_with_1(self):
        self.record_path().write_bytes(b"this is not a sqlite record")
        for args in ((), ("--know", "zorblax")):
            with self.subTest(args=args):
                proc = self.run_words(*args)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stdout, b"")

    def test_a_words_table_without_the_expected_columns_ends_with_1(self):
        conn = sqlite3.connect(str(self.record_path()))
        try:
            # Every column the listing sorts by is here; the examples
            # column the item is built from is the one missing.
            conn.execute(
                "CREATE TABLE words (word TEXT, reworded INTEGER,"
                " kept INTEGER, mark TEXT, last TEXT)")
            conn.execute(
                "INSERT INTO words VALUES ('zorblax', 1, 0, NULL, NULL)")
            conn.commit()
        finally:
            conn.close()
        proc = self.run_words()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")
        self.assertNotIn(b"Traceback", proc.stderr)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                     "root reads the folder anyway")
    def test_an_unreadable_config_folder_ends_words_with_1(self):
        self.assertEqual(self.run_words("--know", "zorblax").returncode, 0)
        os.chmod(self.config_dir, 0o000)
        try:
            proc = self.run_words()
        finally:
            os.chmod(self.config_dir, 0o700)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout, b"")

    def test_an_unusable_record_does_not_stop_the_rewriter(self):
        self.record_path().write_bytes(b"this is not a sqlite record")
        proc = self.rewrite_replacing("zorblax")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["parts"],
                         {"body": "The helper saved the note."})
        self.assertEqual(out["reason"], "")
        self.assertEqual(self.record_path().read_bytes(),
                         b"this is not a sqlite record")


if __name__ == "__main__":
    unittest.main()
