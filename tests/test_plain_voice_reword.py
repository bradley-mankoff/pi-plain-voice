"""Tests for bin/plain-voice-reword, run as a real program with a stand-in pi.

The stand-in pi (a small script first on PATH) writes down its arguments and
standard input, one JSON line per start, so a test can count starts and judge
what the rewriter asked for. Its behaviour is picked by FAKE_PI_MODE: ok,
fail, empty, wrong, sleep, or u2028. All messages here are made up.
"""

import json
import os
import signal
import stat
import subprocess
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "bin" / "plain-voice-reword"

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
    "body": "A run that saves lessons was blocked for a short time, and a second route that copies the work is now in place, so nothing is lost.",
}
if mode == "wrong":
    text = "Here is a plain version written as ordinary prose, not the JSON asked for."
elif mode == "u2028":
    plain["body"] = "First part\u2028second part stays one part."
    text = json.dumps({"parts": {k: plain.get(k, "Plain words about " + k + ".") for k in parts}}, ensure_ascii=False)
else:
    text = json.dumps({"parts": {k: plain.get(k, "Plain words about " + k + ".") for k in parts}})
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

    def run_reword(self, payload, mode="ok"):
        if isinstance(payload, bytes):
            raw = payload
        elif isinstance(payload, str):
            raw = payload.encode("utf-8")
        else:
            raw = json.dumps(payload).encode("utf-8")
        proc = subprocess.run(
            [str(PROGRAM)], input=raw, capture_output=True,
            env=self.env_for(mode))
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
            "A run that saves lessons was blocked for a short time, and a second "
            "route that copies the work is now in place, so nothing is lost.")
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
                         "First part\u2028second part stays one part.")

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


if __name__ == "__main__":
    unittest.main()
