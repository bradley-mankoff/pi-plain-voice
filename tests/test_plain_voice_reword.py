"""Tests for bin/plain-voice-reword, run as a real program with a stand-in pi.

The stand-in pi (a small script first on PATH) writes down its arguments and
standard input, one JSON line per start, so a test can count starts and judge
what the rewriter asked for. Its behaviour is picked by FAKE_PI_MODE: ok,
fail, empty, wrong, sleep, or u2028. A test can instead set
FAKE_PI_REPLY_FILE to a file whose text the stand-in replies with exactly,
which is how a test hands the rewriter one chosen plain version. All
messages here are made up.
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "bin" / "plain-voice-reword"

_loader = importlib.machinery.SourceFileLoader(
    "plain_voice_reword_program", str(PROGRAM))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
PROGRAM_MODULE = importlib.util.module_from_spec(_spec)
_loader.exec_module(PROGRAM_MODULE)

FAKE_PI = r'''#!/usr/bin/env python3
import json, os, sys

stdin_text = sys.stdin.read()
log = os.environ.get("FAKE_PI_LOG")
if log:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"argv": sys.argv[1:], "stdin": stdin_text}) + "\n")

mode = os.environ.get("FAKE_PI_MODE", "ok")
if mode == "sleep":
    import time
    pid_path = os.environ.get("FAKE_PI_PID")
    if pid_path:
        with open(pid_path, "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    time.sleep(60)
    sys.exit(0)
if mode == "fail":
    sys.stderr.write("stand-in pi failed\n")
    sys.exit(7)
if mode == "empty":
    print(json.dumps({"type": "turn_end", "message": {"role": "assistant", "content": [], "usage": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}}))
    sys.exit(0)

parts = {}
lines = stdin_text.splitlines()
for i, line in enumerate(lines):
    if line == "Parts:" and i + 1 < len(lines):
        parts = json.loads(lines[i + 1])
        break
plain = {
    "heading": "Your agents' notebooks have stopped saving lessons again on this Mac.",
    "body": "A run that saves lessons was blocked for a short time after the service returned 503, and a second route that copies the work is now in place, so nothing is lost.",
}
if mode == "wrong":
    text = "Here is a plain version written as ordinary prose, not the JSON asked for."
elif mode == "u2028":
    plain["body"] = "First part\u2028second part stays one part, after the service returned 503."
    text = json.dumps({"parts": {k: plain.get(k, "Plain words about " + k + ".") for k in parts}}, ensure_ascii=False)
else:
    text = json.dumps({"parts": {k: plain.get(k, "Plain words about " + k + ".") for k in parts}})
reply_file = os.environ.get("FAKE_PI_REPLY_FILE")
if reply_file:
    with open(reply_file, encoding="utf-8") as fh:
        text = fh.read()
event = {
    "type": "turn_end",
    "message": {
        "role": "assistant",
        "content": [{"type": "text", "text": text}],
        "usage": {"input": 110, "output": 25, "cacheRead": 10, "cacheWrite": 5},
    },
}
print(json.dumps(event, ensure_ascii=(mode != "u2028")))
'''

ORIGINAL = {
    "heading": "The notebooks indexer failed again in imp-3.7 on this Mac.",
    "body": "Run zq9 was blocked because the Map service returned 503 for a short time.",
}
BACKGROUND = ("The agents' notebooks save lessons from finished work so later "
              "sessions can use them. A second route with retries is being added.")
KEEP = ["nothing is lost"]
MESSAGE = {"parts": ORIGINAL, "background": BACKGROUND, "keep": KEEP}
MODEL = "fake-provider/fake-model-1"


class RewordTest(unittest.TestCase):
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
        self.log = base / "pi-calls.jsonl"
        self.write_settings({"model": MODEL, "thinking": "low"})

    def write_settings(self, obj):
        (self.config_dir / "settings.json").write_text(
            json.dumps(obj), encoding="utf-8")

    def remove_settings(self):
        (self.config_dir / "settings.json").unlink()

    def env_for(self, mode="ok", extra=None):
        env = dict(os.environ)
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["PI_PLAIN_VOICE_CONFIG_DIR"] = str(self.config_dir)
        env["FAKE_PI_LOG"] = str(self.log)
        env["FAKE_PI_MODE"] = mode
        env.update(extra or {})
        return env

    def run_reword(self, payload, mode="ok", extra_env=None):
        if isinstance(payload, bytes):
            raw = payload
        elif isinstance(payload, str):
            raw = payload.encode("utf-8")
        else:
            raw = json.dumps(payload).encode("utf-8")
        proc = subprocess.run(
            [str(PROGRAM)], input=raw, capture_output=True,
            env=self.env_for(mode, extra_env))
        return types.SimpleNamespace(
            returncode=proc.returncode,
            stdout=proc.stdout.decode("utf-8", "replace"),
            stderr=proc.stderr.decode("utf-8", "replace"))

    def pi_calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line)
                for line in self.log.read_text(encoding="utf-8").splitlines() if line.strip()]

    def assert_originals_back(self, proc, exit_code):
        self.assertEqual(proc.returncode, exit_code, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["parts"], ORIGINAL)
        self.assertTrue(out["reason"].strip())
        return out

    def run_with_plain(self, message, plain_parts):
        reply_file = Path(self.tmp.name) / "standin-reply.txt"
        reply_file.write_text(json.dumps({"parts": plain_parts}), encoding="utf-8")
        return self.run_reword(
            message, extra_env={"FAKE_PI_REPLY_FILE": str(reply_file)})

    def assert_refused(self, proc, originals, *reason_parts):
        self.assertEqual(proc.returncode, 3, proc.stderr + proc.stdout)
        out = json.loads(proc.stdout)
        self.assertEqual(out["parts"], originals)
        self.assertEqual(out["model"], MODEL)
        for part in reason_parts:
            self.assertIn(part, out["reason"])
        return out

    def assert_passes(self, proc, plain_parts):
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        out = json.loads(proc.stdout)
        self.assertEqual(out["parts"], plain_parts)
        self.assertEqual(out["reason"], "")
        return out

    def test_two_parts_reworded_with_model_and_tokens(self):
        proc = self.run_reword(MESSAGE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(list(out["parts"]), ["heading", "body"])
        self.assertEqual(
            out["parts"]["heading"],
            "Your agents' notebooks have stopped saving lessons again on this Mac.")
        self.assertEqual(
            out["parts"]["body"],
            "A run that saves lessons was blocked for a short time after the "
            "service returned 503, and a second route that copies the work is "
            "now in place, so nothing is lost.")
        self.assertEqual(out["reason"], "")
        self.assertEqual(out["model"], MODEL)
        self.assertEqual(out["tokens"], {"input": 125, "output": 25})

        calls = self.pi_calls()
        self.assertEqual(len(calls), 1)
        argv, stdin_text = calls[0]["argv"], calls[0]["stdin"]
        self.assertEqual(argv.count("--model"), 1)
        self.assertEqual(argv[argv.index("--model") + 1], MODEL)
        self.assertEqual(argv[argv.index("--thinking") + 1], "low")
        for flag in ("-p", "--no-session", "--no-tools", "--no-skills",
                     "--no-context-files", "--no-extensions"):
            self.assertIn(flag, argv)
        self.assertNotIn("-e", argv)
        self.assertIn("--mode", argv)
        self.assertIn("json", argv)
        self.assertIn("Somebody else wrote the message", stdin_text)
        self.assertIn("words inside a {{short|long}} folding mark may be "
                      "reworded like any others", stdin_text)
        self.assertIn(BACKGROUND, stdin_text)
        self.assertIn(KEEP[0], stdin_text)
        self.assertIn(ORIGINAL["heading"], stdin_text)
        self.assertIn(ORIGINAL["body"], stdin_text)

    def test_no_model_chosen_starts_nothing(self):
        for setup in (lambda: self.write_settings({}),
                      lambda: self.write_settings({"model": ""}),
                      self.remove_settings):
            with self.subTest(setup=setup):
                if self.log.exists():
                    self.log.unlink()
                setup()
                proc = self.run_reword(MESSAGE)
                out = self.assert_originals_back(proc, 4)
                self.assertIsNone(out["model"])
                self.assertIsNone(out["tokens"])
                self.assertIn("no model is chosen", out["reason"].lower())
                self.assertEqual(self.pi_calls(), [])
                self.write_settings({"model": MODEL, "thinking": "low"})

    def test_provider_extension_is_loaded_and_no_other(self):
        self.write_settings({"model": MODEL, "thinking": "low",
                             "extension": "~/fake-provider-extension"})
        proc = self.run_reword(MESSAGE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        calls = self.pi_calls()
        self.assertEqual(len(calls), 1)
        argv = calls[0]["argv"]
        self.assertIn("--no-extensions", argv)
        self.assertEqual(argv.count("-e"), 1)
        self.assertEqual(argv[argv.index("-e") + 1],
                         str(Path.home() / "fake-provider-extension"))

    def test_extension_with_unknown_home_user_gives_originals_back_exit_4(self):
        self.write_settings({"model": MODEL, "thinking": "off",
                             "extension": "~.pi/agent/npm/x"})
        proc = self.run_reword(MESSAGE)
        out = self.assert_originals_back(proc, 4)
        self.assertIsNone(out["model"])
        self.assertIn("extension", out["reason"].lower())
        self.assertIn("cannot be used", out["reason"].lower())
        self.assertNotIn("no model is chosen", out["reason"].lower())
        self.assertEqual(self.pi_calls(), [])

    def test_real_characters_reach_the_model_not_escapes(self):
        message = {"parts": {"heading": "Le café est prêt, dit-elle."},
                   "background": "", "keep": []}
        proc = self.run_reword(message)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stdin_text = self.pi_calls()[0]["stdin"]
        self.assertIn("café", stdin_text)
        self.assertNotIn("caf\\u00e9", stdin_text)

    def test_settings_not_utf8_gives_originals_back_exit_4(self):
        settings = self.config_dir / "settings.json"
        for raw in ('{"model": "café", "thinking": "off"}'.encode("utf-16"),
                    b'{"model": "caf\xe9", "thinking": "off"}'):
            with self.subTest(raw=raw[:16]):
                if self.log.exists():
                    self.log.unlink()
                settings.write_bytes(raw)
                proc = self.run_reword(MESSAGE)
                out = self.assert_originals_back(proc, 4)
                self.assertIsNone(out["model"])
                self.assertIn("no model is chosen", out["reason"].lower())
                self.assertEqual(self.pi_calls(), [])

    def test_half_an_emoji_in_the_original_comes_back_whole(self):
        self.write_settings({})
        original = "saved x \ud83d done"
        proc = self.run_reword(
            {"parts": {"heading": original}, "background": "", "keep": []})
        self.assertEqual(proc.returncode, 4, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["parts"], {"heading": original})
        self.assertIsNone(out["model"])

    def test_half_an_emoji_in_the_background_still_rewords(self):
        message = {"parts": ORIGINAL, "background": "saved x \ud83d done",
                   "keep": KEEP}
        proc = self.run_reword(message)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["reason"], "")

    def test_reply_holding_a_line_separator_character_is_kept(self):
        proc = self.run_reword(MESSAGE, mode="u2028")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["parts"]["body"],
                         "First part\u2028second part stays one part, after "
                         "the service returned 503.")

    def test_ending_the_reworder_ends_pi_too(self):
        pid_file = Path(self.tmp.name) / "standin-pi.pid"
        env = self.env_for("sleep", {"FAKE_PI_PID": str(pid_file)})
        proc = subprocess.Popen(
            [str(PROGRAM)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=env)
        standin_pid = None
        try:
            proc.stdin.write(json.dumps(MESSAGE).encode("utf-8"))
            proc.stdin.close()
            deadline = time.time() + 10
            while not pid_file.exists() and time.time() < deadline:
                self.assertIsNone(proc.poll())
                time.sleep(0.05)
            self.assertTrue(pid_file.exists(), "stand-in pi never started")
            standin_pid = int(pid_file.read_text(encoding="utf-8"))
            proc.send_signal(signal.SIGTERM)
            self.assertEqual(proc.wait(timeout=10), 128 + signal.SIGTERM)
            with self.assertRaises(ProcessLookupError):
                os.kill(standin_pid, 0)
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

    def test_pi_fails_originals_back_exit_4_started_once(self):
        proc = self.run_reword(MESSAGE, mode="fail")
        out = self.assert_originals_back(proc, 4)
        self.assertEqual(out["model"], MODEL)
        self.assertIn("stand-in pi failed", out["reason"])
        calls = self.pi_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["argv"].count("--model"), 1)
        self.assertEqual(
            calls[0]["argv"][calls[0]["argv"].index("--model") + 1], MODEL)

    def test_pi_answers_nothing_originals_back_exit_4(self):
        proc = self.run_reword(MESSAGE, mode="empty")
        out = self.assert_originals_back(proc, 4)
        self.assertEqual(out["model"], MODEL)
        self.assertIsNone(out["tokens"])
        calls = self.pi_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0]["argv"][calls[0]["argv"].index("--model") + 1], MODEL)

    def test_pi_wrong_shape_originals_back_exit_4(self):
        proc = self.run_reword(MESSAGE, mode="wrong")
        out = self.assert_originals_back(proc, 4)
        self.assertEqual(out["model"], MODEL)
        calls = self.pi_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0]["argv"][calls[0]["argv"].index("--model") + 1], MODEL)

    def test_no_pi_on_path_names_no_model_exit_4(self):
        # A PATH holding only python3, so the program can start but pi cannot.
        no_pi_bin = Path(self.tmp.name) / "no-pi-bin"
        no_pi_bin.mkdir()
        (no_pi_bin / "python3").symlink_to(sys.executable)
        proc = self.run_reword(
            MESSAGE, extra_env={"PATH": str(no_pi_bin)})
        out = self.assert_originals_back(proc, 4)
        self.assertIsNone(out["model"])
        self.assertIsNone(out["tokens"])
        self.assertIn("pi was not found on PATH", out["reason"])

    def test_unreadable_prompt_names_no_model_exit_4(self):
        # The program copied to a folder whose prompt file beside it
        # cannot be read, so reading that prompt fails before any
        # model is asked. The copy keeps the real prompt file intact.
        bare_bin = Path(self.tmp.name) / "no-prompt-bin"
        bare_bin.mkdir()
        for name in ("plain-voice-reword", "plain_voice_record.py",
                     "plain-voice-reword.prompt.txt"):
            shutil.copy(ROOT / "bin" / name, bare_bin / name)
        (bare_bin / "plain-voice-reword.prompt.txt").chmod(0)
        bare_program = bare_bin / "plain-voice-reword"
        bare_program.chmod(bare_program.stat().st_mode | stat.S_IEXEC)
        proc = subprocess.run(
            [str(bare_program)], input=json.dumps(MESSAGE).encode("utf-8"),
            capture_output=True, env=self.env_for())
        proc = types.SimpleNamespace(
            returncode=proc.returncode,
            stdout=proc.stdout.decode("utf-8", "replace"),
            stderr=proc.stderr.decode("utf-8", "replace"))
        out = self.assert_originals_back(proc, 4)
        self.assertIsNone(out["model"])
        self.assertIsNone(out["tokens"])
        self.assertIn("prompt file beside the rewriter cannot be read",
                      out["reason"])
        self.assertEqual(self.pi_calls(), [])

    def test_rewrite_that_loses_a_number_is_refused_exit_3(self):
        original = {"body": "The service returned 503 during the night."}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"body": "The service failed during the night."})
        self.assert_refused(proc, original, "number: 503")

    def test_rewrite_that_adds_a_number_is_refused_exit_3(self):
        original = {"body": "The service failed during the night."}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"body": "The service failed 503 times during the night."})
        self.assert_refused(
            proc, original, "number that was not in the message: 503")

    def test_rewrite_that_changes_a_link_is_refused_exit_3(self):
        original = {"body": "Read [the guide](https://example.com/guide) now."}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message,
            {"body": "Read [the handbook](https://example.com/handbook) now."})
        self.assert_refused(proc, original, "link: https://example.com/guide")

    def test_rewrite_that_loses_a_link_is_refused_exit_3(self):
        original = {"body": "Read [the guide](https://example.com/guide) now."}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"body": "Read the guide now."})
        self.assert_refused(proc, original, "link: https://example.com/guide")

    def test_rewrite_that_adds_a_link_is_refused_exit_3(self):
        original = {"body": "Read the guide now."}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"body": "Read https://example.com/new now."})
        self.assert_refused(
            proc, original,
            "link that was not in the message: https://example.com/new")

    def test_rewrite_that_loses_question_number_q2_is_refused_exit_3(self):
        original = {"body": "Q2: Should the savings be kept for later use?"}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"body": "Should the savings be kept for later use?"})
        self.assert_refused(proc, original, "question number: Q2")

    def test_rewrite_that_changes_a_kept_passage_is_refused_exit_3(self):
        original = {"body": "The backup copy stayed safe, so nothing is lost."}
        message = {"parts": original, "background": "", "keep": ["nothing is lost"]}
        proc = self.run_with_plain(
            message,
            {"body": "The backup copy stayed safe, so everything is safe."})
        self.assert_refused(
            proc, original, "passage to keep: nothing is lost")

    def test_rewrite_that_changes_a_fenced_code_block_is_refused_exit_3(self):
        original = {
            "body": ("Run this command:\n\n```sh\ncp notes-backup notes-copy\n```\n\n"
                     "Then check the copy.")}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message,
            {"body": ("Run this command:\n\n```sh\ncp notes-backup notes-other\n```\n\n"
                      "Then check the copy.")})
        self.assert_refused(proc, original, "code block:")

    def test_rewrite_with_an_empty_part_is_refused_exit_3(self):
        original = {
            "heading": "Saved lessons are ready.",
            "body": "The notebook saved a lesson for later.",
        }
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"heading": "The saved lessons are ready.", "body": ""})
        self.assert_refused(proc, original, "part body is missing or empty")

    def test_rewrite_with_a_missing_part_is_refused_exit_3(self):
        original = {
            "heading": "Saved lessons are ready.",
            "body": "The notebook saved a lesson for later.",
        }
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"heading": "The saved lessons are ready."})
        self.assert_refused(proc, original, "part body is missing or empty")

    def test_an_empty_part_left_out_by_the_model_comes_back_empty(self):
        original = {"a": "Hi", "b": ""}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(message, {"a": "Hello there."})
        out = self.assert_passes(proc, {"a": "Hello there.", "b": ""})
        self.assertEqual(out["model"], MODEL)

    def test_rewrite_with_a_broken_folding_mark_is_refused_exit_3(self):
        original = {"body": "Open {{the short summary|the full summary}} now."}
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(
            message, {"body": "Open {{the short summary the full summary}} now."})
        self.assert_refused(proc, original, "a folding mark is broken")

    def test_rewrite_moving_a_number_to_another_part_is_refused_exit_3(self):
        original = {
            "heading": "The service returned 503 in the night.",
            "body": "The backup stayed safe.",
        }
        message = {"parts": original, "background": "", "keep": []}
        proc = self.run_with_plain(message, {
            "heading": "The service failed in the night.",
            "body": "The backup stayed safe after 503.",
        })
        self.assert_refused(proc, original, "number: 503")

    def test_listed_ok_case_passes_through_the_real_program(self):
        original = {"body": "503 came. Again 503"}
        plain = {"body": "503 came twice"}
        message = {"parts": original, "background": "", "keep": []}
        self.assert_passes(self.run_with_plain(message, plain), plain)


    def test_settings_with_a_model_but_no_thinking_level_starts_nothing(self):
        for settings in ({"model": MODEL}, {"model": MODEL, "thinkng": "low"}):
            with self.subTest(settings=settings):
                if self.log.exists():
                    self.log.unlink()
                self.write_settings(settings)
                proc = self.run_reword(MESSAGE)
                out = self.assert_originals_back(proc, 4)
                self.assertIsNone(out["model"])
                self.assertIn("thinking level is missing", out["reason"].lower())
                self.assertEqual(self.pi_calls(), [])

    def test_input_not_agreed_json_exit_2_nothing_on_stdout(self):
        bad_inputs = [
            "{not json",
            "",
            json.dumps(["a", "list"]),
            json.dumps({"background": "", "keep": []}),
            json.dumps({"parts": ["not", "a", "dict"]}),
            json.dumps({"parts": {}}),
            json.dumps({"parts": {"heading": 3}}),
            json.dumps({"parts": ORIGINAL, "background": 4}),
            json.dumps({"parts": ORIGINAL, "keep": "nothing is lost"}),
            json.dumps({"parts": ORIGINAL, "keep": [1]}),
            b'{"parts": {"a": "caf\xe9"}, "background": "", "keep": []}',
        ]
        for payload in bad_inputs:
            with self.subTest(payload=payload[:40]):
                if self.log.exists():
                    self.log.unlink()
                proc = self.run_reword(payload)
                self.assertEqual(proc.returncode, 2)
                self.assertEqual(proc.stdout, "")
                self.assertEqual(self.pi_calls(), [])


class CheckTableTest(unittest.TestCase):
    """The Bead's listed cases, judged through the check itself."""

    BAD = [
        ("A 200-line file.", "A 900-line file."),
        ("A 200-line file.", "A file."),
        ("Due 24-Dec.", "Due 25-Dec."),
        ("It took 212 s.", "It took a while."),
        ("1,296 replies", "1,297 replies"),
        ("3.10", "3.1"),
        ("See [the {{a|b}} page](docs/a.md)",
         "See [the page](docs/b.md)"),
        ("See https://e.com/a.", "See https://e.com/b."),
        ("x", "see https://e.com"),
        ("{{12 branch|12 files}}", "{{branch|files}}"),
        ("**Q2** - keep?", "keep?"),
        ("Q2-keep the file?", "keep the file?"),
        ("{{a|b}}", "{{a|b"),
        ("{{a|b}}", "{{ab}}"),
        ("```\nx 1\n```", "```\nx  1\n```"),
        ("a", ""),
    ]
    OK = [
        ("the imp-3.7 piece", "the piece"),
        ("Work on feature/230 is ready", "Work is ready"),
        ("commit 48352bf landed", "it landed"),
        ("Run 5991507c-cfa0-4ddc-af97-11b75ee6a391 ended", "it ended"),
        ("the `zq 9` file", "the file"),
        ("503 came. Again 503", "503 came twice"),
        ("See **https://e.com/b**.", "See https://e.com/b now"),
        ("{{a|b {{c|d}}}}", "{{x|y}} z"),
        ("port `8080` now", "port 8080 now"),
        ("1,296", "1296"),
        ("**Q2**: x?", "Question 2: x?"),
        ("port 8080 now", "port `8080` now"),
    ]

    def test_every_bad_case_is_refused_by_the_check(self):
        for before, after in self.BAD:
            with self.subTest(before=before, after=after):
                reason = PROGRAM_MODULE.check(
                    {"part": before}, {"part": after}, [])
                self.assertTrue(reason, (before, after))

    def test_every_ok_case_passes_the_check(self):
        for before, after in self.OK:
            with self.subTest(before=before, after=after):
                reason = PROGRAM_MODULE.check(
                    {"part": before}, {"part": after}, [])
                self.assertEqual(reason, "", (before, after))

    def test_a_lost_passage_to_keep_is_refused_by_the_check(self):
        reason = PROGRAM_MODULE.check(
            {"part": 'he said "no way"'}, {"part": "he said no"},
            ["no way"])
        self.assertTrue(reason)


if __name__ == "__main__":
    unittest.main()
