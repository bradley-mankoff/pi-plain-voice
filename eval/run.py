#!/usr/bin/env python3
"""Before/after eval: does plain-voice rewrite as well and as fast without the humanizer skill?

Compares two setups on the same 12 AI-sounding drafts (eval/drafts/),
running the before setup twice to tell real regressions from run-to-run noise:

- "before": pi-plain-voice at --before-ref (default 5c89b3a, the commit
  before the humanizer patterns moved in) plus the humanizer skill at a
  pinned commit, both materialized from git history into a temp folder.
- "second before": the same files as before, fresh model runs under a
  separate cache prefix (the A/A pair).
- "after": pi-plain-voice at --after-ref (default WORKTREE, the current
  working tree) with no humanizer skill.

Each setup rewrites each draft --repeats times headless with pi, then four
measures are taken per rewrite: hygiene gate findings, facts kept (judge
model), blind pairwise preference (judge model), and speed/cost from pi's
JSON output. Quality measures use a paired two-sided sign test over
draft x repeat (p < 0.05 against after fails); pairwise also requires
after's win rate to sit below the A/A win rate. Speed and cost keep the
10 percent bound or the A/A gap, whichever is wider. A verdict line prints PASS/FAIL/INCONCLUSIVE
and the exit code matches (0 on PASS, 1 otherwise).

Standard library only. Model calls cost usage; keep --jobs up and --resume
on so a 20-minute idle timeout never loses a finished rewrite. Rewrite
progress lives in a hidden cache dir beside the report so --resume can
continue a killed run; the committed outputs are one Markdown report and
one JSON file, no raw folder.
"""

import argparse
import hashlib
import json
import math
import random
import shutil
import statistics
import subprocess
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DRAFTS_DIR = REPO / "eval" / "drafts"
GATE = REPO / "skills" / "plain-voice" / "scripts" / "hygiene_gate.py"

BEFORE_REF_DEFAULT = "5c89b3a"
HUMANIZER_URL_DEFAULT = "https://github.com/blader/humanizer"
HUMANIZER_REF_DEFAULT = "38b8890"
REWRITE_MODEL_DEFAULT = "opencode-go/deepseek-v4.1-flash"
JUDGE_MODEL_DEFAULT = "opencode-go/beam-contributor"
THINKING_DEFAULT = "low"


def mean(values):
    """Arithmetic mean of a non-empty list; 0.0 when empty."""
    return statistics.mean(values) if values else 0.0


def median(values):
    """Median of a non-empty list; 0.0 when empty."""
    return statistics.median(values) if values else 0.0


def sign_p(worse, better):
    """Two-sided sign-test p value for worse vs better counts (ties excluded).

    Null is that after and before are equally likely to win a paired
    comparison. n is worse+better, k is the smaller side. p is twice the
    lower binomial tail, capped at 1.0. n=0 gives 1.0 (no evidence).
    """
    n = worse + better
    if n == 0:
        return 1.0
    k = min(worse, better)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def paired_better_worse(before_vals, after_vals, higher_is_better=True):
    """Count paired wins for after vs before over per-rewrite values.

    Returns (better, worse, ties, p) where better counts pairs after wins,
    worse counts pairs after loses, ties counts equal pairs, and p is the
    two-sided sign-test p value from sign_p. higher_is_better selects
    whether a larger value wins (facts kept) or a smaller value wins
    (facts added, gate hits, gate non-PASS).
    """
    better = worse = ties = 0
    for b, a in zip(before_vals, after_vals):
        if a == b:
            ties += 1
        elif (a > b) if higher_is_better else (a < b):
            better += 1
        else:
            worse += 1
    return better, worse, ties, sign_p(worse, better)


def records_by_key(records):
    """Index rewrite records by (draft, repeat) for paired comparison."""
    return {(r.get("draft"), r.get("repeat")): r for r in records or []}


def decide_verdict(before, after, baseline=None, before_records=None, after_records=None):
    """Apply the statistical pass rule. Returns (passed: bool, reasons: [str]).

    Blockers such as judge errors or unread skills are handled separately
    by verdict_blockers; this function only applies the five comparisons.

    baseline is the second run of the before setup (the A/A pair). Pairwise
    passes unless after loses to before with a two-sided sign-test p < 0.05
    and after's win rate sits below the A/A win rate. Facts kept, facts
    added, and gate use a paired sign test over per-rewrite differences when
    before_records and after_records are given (p < 0.05 against after fails);
    without records they fall back to the old A/A-gap comparison so old unit
    tests without per-rewrite data still run. Speed and cost keep the 10%
    bound or the A/A gap, whichever is wider.
    """
    reasons = []

    use_pairs = bool(before_records) and bool(after_records)
    if use_pairs:
        b_map = records_by_key(before_records)
        a_map = records_by_key(after_records)
        keys = sorted(set(b_map) & set(a_map))
        kept_b = [b_map[k].get("facts_kept", 0) or 0 for k in keys]
        kept_a = [a_map[k].get("facts_kept", 0) or 0 for k in keys]
        added_b = [b_map[k].get("facts_added", 0) or 0 for k in keys]
        added_a = [a_map[k].get("facts_added", 0) or 0 for k in keys]
        hits_b = [b_map[k].get("gate_hits", 0) or 0 for k in keys]
        hits_a = [a_map[k].get("gate_hits", 0) or 0 for k in keys]
        np_b = [0 if b_map[k].get("gate") == "PASS" else 1 for k in keys]
        np_a = [0 if a_map[k].get("gate") == "PASS" else 1 for k in keys]
        kept_better, kept_worse, kept_ties, kept_p = paired_better_worse(
            kept_b, kept_a, higher_is_better=True)
        added_better, added_worse, added_ties, added_p = paired_better_worse(
            added_b, added_a, higher_is_better=False)
        hits_better, hits_worse, hits_ties, hits_p = paired_better_worse(
            hits_b, hits_a, higher_is_better=False)
        np_better, np_worse, np_ties, np_p = paired_better_worse(
            np_b, np_a, higher_is_better=False)
        kept_ok = not (kept_worse > kept_better and kept_p < 0.05)
        added_ok = not (added_worse > added_better and added_p < 0.05)
        facts_ok = kept_ok and added_ok
        reasons.append(
            "facts kept: after better %d worse %d ties %d p=%.4g vs before "
            "(totals after %d/%d before %d/%d)" % (
                kept_better, kept_worse, kept_ties, kept_p,
                after["facts_kept"], after["facts_total"],
                before["facts_kept"], before["facts_total"]))
        reasons.append(
            "facts added: after better %d worse %d ties %d p=%.4g vs before "
            "(totals after %d before %d)" % (
                added_better, added_worse, added_ties, added_p,
                after["facts_added"], before["facts_added"]))
        hits_ok = not (hits_worse > hits_better and hits_p < 0.05)
        np_ok = not (np_worse > np_better and np_p < 0.05)
        gate_ok = hits_ok and np_ok
        reasons.append(
            "gate hits: after better %d worse %d ties %d p=%.4g vs before "
            "(totals after %d before %d)" % (
                hits_better, hits_worse, hits_ties, hits_p,
                after["hits"], before["hits"]))
        reasons.append(
            "gate non-PASS: after better %d worse %d ties %d p=%.4g vs before "
            "(totals after %d before %d)" % (
                np_better, np_worse, np_ties, np_p,
                after["nonpass"], before["nonpass"]))
    else:
        aa_nonpass = abs(before["nonpass"] - baseline["nonpass"]) if baseline is not None else 0
        aa_hits = abs(before["hits"] - baseline["hits"]) if baseline is not None else 0
        gate_ok = (after["nonpass"] <= before["nonpass"] + aa_nonpass
                   and after["hits"] <= before["hits"] + aa_hits)
        reasons.append(
            "gate: after %d non-PASS/%d hits vs before %d non-PASS/%d hits (A/A gap %d/%d)"
            % (after["nonpass"], after["hits"], before["nonpass"], before["hits"],
               aa_nonpass, aa_hits)
        )
        aa_kept = abs(before["facts_kept"] - baseline["facts_kept"]) if baseline is not None else 0
        aa_added = abs(before["facts_added"] - baseline["facts_added"]) if baseline is not None else 0
        facts_ok = (after["facts_kept"] >= before["facts_kept"] - aa_kept
                    and after["facts_added"] <= before["facts_added"] + aa_added)
        reasons.append(
            "facts: after kept %d/%d added %d vs before kept %d/%d added %d (A/A gap kept %d added %d)"
            % (
                after["facts_kept"], after["facts_total"], after["facts_added"],
                before["facts_kept"], before["facts_total"], before["facts_added"],
                aa_kept, aa_added,
            )
        )

    pair_p = sign_p(after["losses"], after["wins"])
    total_after = after["wins"] + after["losses"] + after["ties"]
    if baseline is None:
        pair_ok = not (after["losses"] > after["wins"] and pair_p < 0.05)
        reasons.append(
            "pairwise: after wins %d losses %d ties %d p=%.4g (sign test, no A/A)"
            % (after["wins"], after["losses"], after["ties"], pair_p)
        )
    else:
        total_base = baseline["wins"] + baseline["losses"] + baseline["ties"]
        rate_after = (after["wins"] / total_after) if total_after else 0.0
        rate_base = (baseline["wins"] / total_base) if total_base else 0.0
        pair_ok = not (after["losses"] > after["wins"] and pair_p < 0.05
                       and rate_after < rate_base)
        reasons.append(
            "pairwise: after-vs-before wins %d (losses %d ties %d p=%.4g rate %.3f) vs "
            "second-before-vs-before wins %d (losses %d ties %d rate %.3f)" % (
                after["wins"], after["losses"], after["ties"], pair_p, rate_after,
                baseline["wins"], baseline["losses"], baseline["ties"], rate_base))

    aa_time = abs(before["median_seconds"] - baseline["median_seconds"]) if baseline is not None else 0
    time_tol = max(aa_time, before["median_seconds"] * 0.1)
    time_ok = after["median_seconds"] <= before["median_seconds"] + time_tol
    reasons.append(
        "speed: after median %.1fs vs before median %.1fs (A/A gap %.1fs, limit %.1fs)"
        % (after["median_seconds"], before["median_seconds"], aa_time,
           before["median_seconds"] + time_tol)
    )

    aa_tokens = abs(before["mean_tokens"] - baseline["mean_tokens"]) if baseline is not None else 0
    tokens_tol = max(aa_tokens, before["mean_tokens"] * 0.1)
    tokens_ok = after["mean_tokens"] <= before["mean_tokens"] + tokens_tol
    reasons.append(
        "cost: after mean %.0f tokens vs before mean %.0f (A/A gap %.0f, limit %.0f)"
        % (after["mean_tokens"], before["mean_tokens"], aa_tokens,
           before["mean_tokens"] + tokens_tol)
    )

    return gate_ok and facts_ok and pair_ok and time_ok and tokens_ok, reasons


def verdict_blockers(summary_before, summary_after, before_needs_humanizer,
                       after_needs_humanizer, before_needs_patterns=True,
                       after_needs_patterns=True, summary_baseline=None):
    """Reasons the verdict must refuse to pass or fail. Empty means proceed.

    before/after_needs_patterns is False for setups whose skill tree has no
    references/ai-patterns.md (the 5c89b3a baseline): such a setup cannot
    read a file it does not have, so the pattern check does not apply.
    summary_baseline is the second run of the before setup; it holds the
    same files as before, so it is checked with before's humanizer and
    pattern needs."""
    blockers = []
    setups = [
        ("before", summary_before, before_needs_humanizer, before_needs_patterns),
        ("after", summary_after, after_needs_humanizer, after_needs_patterns),
    ]
    if summary_baseline is not None:
        setups.append(("second-before", summary_baseline,
                       before_needs_humanizer, before_needs_patterns))
    for name, summary, needs_humanizer, needs_patterns in setups:
        if summary.get("rewrite_errors"):
            blockers.append(
                "%s has %d rewrite errors; rerun with --resume" % (name, summary["rewrite_errors"]))
        if summary.get("facts_errors"):
            blockers.append(
                "%s has %d facts-judge errors; rerun with --resume" % (name, summary["facts_errors"]))
        if summary.get("pair_errors"):
            blockers.append(
                "pairwise judging has %d errors; rerun with --resume" % summary["pair_errors"])
        if not summary.get("skill_reads"):
            blockers.append(
                "%s rewrites never read its plain-voice SKILL.md; the eval did not test the skill" % name)
        elif needs_patterns and not summary.get("pattern_reads"):
            blockers.append(
                "%s rewrites never read references/ai-patterns.md; the eval did not test the reference" % name)
        if needs_humanizer and not summary.get("humanizer_reads"):
            blockers.append(
                "%s never read its humanizer SKILL.md; the baseline did not test the humanizer" % name)
    return blockers


def run_capture(*args, **kwargs):
    """Run a subprocess, capturing stdout/stderr as text."""
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def resolve_sha(ref):
    r = run_capture("git", "-C", str(REPO), "rev-parse", ref)
    return r.stdout.strip() if r.returncode == 0 else ref


def materialize_pi(ref, dest):
    """Extract extension + skill for a pi-plain-voice ref, or copy the worktree.

    The WORKTREE ref is always recopied so later runs test the current
    files; pinned refs are cached because their content cannot change."""
    ext = dest / "extensions"
    skill = dest / "skills" / "plain-voice"
    if ref == "WORKTREE":
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(REPO / "extensions", ext, dirs_exist_ok=True)
        shutil.copytree(REPO / "skills" / "plain-voice", skill, dirs_exist_ok=True)
        return {"extension": str(ext / "plain-voice.ts"), "skill": str(skill)}
    if (skill / "SKILL.md").exists():
        return {"extension": str(ext / "plain-voice.ts"), "skill": str(skill)}
    dest.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ["git", "-C", str(REPO), "archive", ref,
         "extensions/plain-voice.ts", "skills/plain-voice"],
        capture_output=True,
    )
    if archive.returncode != 0:
        raise SystemExit("cannot archive %s: %s" % (ref, archive.stderr.decode()[-300:]))
    tar = subprocess.run(
        ["tar", "-x", "-C", str(dest)], input=archive.stdout,
        capture_output=True,
    )
    if tar.returncode != 0:
        raise SystemExit("cannot unpack %s" % ref)
    return {"extension": str(ext / "plain-voice.ts"), "skill": str(skill)}


def materialize_humanizer(url, ref, dest):
    """Clone the humanizer repo and extract the pinned commit. Full clone on
    purpose: the server refuses fetch-by-SHA, so a shallow fetch cannot pin."""
    skill_dir = dest / "skill"
    if (skill_dir / "SKILL.md").exists():
        return str(skill_dir)
    src = dest / "src"
    if not (src / ".git").exists():
        clone = run_capture("git", "clone", "--quiet", url, str(src))
        if clone.returncode != 0:
            raise SystemExit("cannot clone %s: %s" % (url, clone.stderr.strip()[-500:]))
    check = run_capture("git", "-C", str(src), "cat-file", "-e", ref)
    if check.returncode != 0:
        raise SystemExit("humanizer ref %s not in clone of %s" % (ref, url))
    skill_dir.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "-C", str(src), "archive", ref, "SKILL.md"], capture_output=True)
    if archive.returncode != 0 or not archive.stdout:
        raise SystemExit("cannot archive humanizer SKILL.md at %s" % ref)
    tar = subprocess.run(["tar", "-x", "-C", str(skill_dir)], input=archive.stdout, capture_output=True)
    if tar.returncode != 0:
        raise SystemExit("cannot unpack humanizer skill")
    # git archive strips the top-level name when given a file; ensure layout.
    if not (skill_dir / "SKILL.md").exists():
        found = list(skill_dir.rglob("SKILL.md"))
        if not found:
            raise SystemExit("humanizer SKILL.md missing after unpack")
        shutil.copy(found[0], skill_dir / "SKILL.md")
    return str(skill_dir)


def skill_has_patterns(skill_dir):
    """Whether this setup's skill tree holds references/ai-patterns.md."""
    return (Path(skill_dir) / "references" / "ai-patterns.md").exists()


def build_rewrite_prompt(draft_text, skill_dir, humanizer_dirs=()):
    """Prompt that forces the model to read this setup's own skill files.

    Each setup names only the files it actually has: the before setup
    (5c89b3a) has its own SKILL.md plus the humanizer SKILL.md it points
    at; the after setup has its SKILL.md plus references/ai-patterns.md.
    The wording follows the same split so the before prompt never
    mentions patterns 1-36 in a file that does not exist there. The model
    then follows whichever skill it opened, so the eval measures the
    skill as written."""
    skill_path = Path(skill_dir) / "SKILL.md"
    patterns_path = Path(skill_dir) / "references" / "ai-patterns.md"
    has_patterns = skill_has_patterns(skill_dir)
    files = [str(skill_path)]
    if has_patterns:
        files.append(str(patterns_path))
    for h in humanizer_dirs:
        files.append(str(Path(h) / "SKILL.md"))
    read_list = "\n".join("- %s" % f for f in files)
    if has_patterns:
        follow = ("Then follow the rewrite process in SKILL.md (and patterns 1-36 in "
                  "references/ai-patterns.md) to rewrite the draft below.\n")
    else:
        follow = ("Then follow the rewrite process in SKILL.md (and sections 1-35 in "
                  "the humanizer skill it points to) to rewrite the draft below.\n")
    return (
        "You are rewriting with the plain-voice skill. Before writing, use the read tool "
        "to open each of these files:\n%s\n"
        "%s"
        "Rewrite the following draft in plain artifact voice: full sentences, full words, "
        "concrete actors and actions, each claim beside its evidence. "
        "Keep every fact, name, number, date, and claim. Add none. "
        "Return only the final text, with no explanation and no surrounding quotes.\n\n---\n%s"
        % (read_list, follow, draft_text)
    )


def parse_pi_output(stdout):
    """Parse pi --mode json output. Sums usage over all turns and collects tool calls.

    Counts input + cacheRead + cacheWrite + output across every turn_end, so
    cached prompt tokens and multi-turn reads are not lost. Text is the last
    non-empty assistant text. Tool calls are deduped by id because turn_end
    repeats the message_end that already carried them. Tool results ride in
    turn_end.toolResults, tool_execution_end, and role=toolResult messages;
    per-call success is collected alongside so a failed read (ENOENT) is not
    counted as a read.
    Returns dict with text, input_tokens (input-side sum), output_tokens,
    total_tokens, tool_calls (dict id -> call), tool_ok (dict id -> bool),
    in order of first sight.
    """
    text = ""
    in_sum, out_sum, read_sum, write_sum = 0, 0, 0, 0
    calls = {}
    ok = {}
    def mark(tid, is_error):
        if not tid:
            return
        if is_error:
            ok[tid] = False
        else:
            ok.setdefault(tid, True)
    for line in stdout.splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        mtype = obj.get("type")
        if mtype == "tool_execution_end":
            mark(obj.get("toolCallId"), bool(obj.get("isError")))
            continue
        msg = obj.get("message")
        if not isinstance(msg, dict):
            continue
        if msg.get("role") == "toolResult" and msg.get("toolCallId"):
            mark(msg.get("toolCallId"), bool(msg.get("isError")))
            content = msg.get("content") or []
            # Some harnesses embed the error only in the text.
            if not msg.get("isError") and isinstance(content, list):
                joined = " ".join(
                    str(p.get("text", "")) for p in content if isinstance(p, dict))
                if "ENOENT" in joined or "no such file" in joined.lower():
                    ok[msg.get("toolCallId")] = False
            continue
        if mtype == "turn_end":
            usage = msg.get("usage") or {}
            try:
                in_sum += int(usage.get("input", 0) or 0)
                out_sum += int(usage.get("output", 0) or 0)
                read_sum += int(usage.get("cacheRead", 0) or 0)
                write_sum += int(usage.get("cacheWrite", 0) or 0)
            except (TypeError, ValueError):
                pass
            parts = msg.get("content") or []
            chunks = [p.get("text", "") for p in parts
                      if isinstance(p, dict) and p.get("type") == "text"]
            joined = "\n".join(chunks).strip()
            if joined:
                text = joined
            for p in parts:
                if isinstance(p, dict) and p.get("type") == "toolCall" and p.get("id"):
                    calls.setdefault(p["id"], p)
        elif mtype == "message_end":
            for p in msg.get("content") or []:
                if isinstance(p, dict) and p.get("type") == "toolCall" and p.get("id"):
                    calls.setdefault(p["id"], p)
            continue
        if mtype == "turn_end":
            for tr in obj.get("toolResults") or []:
                if isinstance(tr, dict) and tr.get("toolCallId"):
                    mark(tr.get("toolCallId"), bool(tr.get("isError")))
    input_side = in_sum + read_sum + write_sum
    return {
        "text": text,
        "input_tokens": input_side,
        "output_tokens": out_sum,
        "total_tokens": input_side + out_sum,
        "tool_calls": calls,
        "tool_ok": ok,
    }


def classify_reads(tool_calls, tool_ok=None):
    """Which skill files the model opened with the read tool.

    A read counts only when its tool result has no error: tool_ok maps
    call id -> True/False from parse_pi_output. When tool_ok is None
    (unit tests that build calls by hand), every call counts as before.
    Returns (paths, read_skill, read_patterns, read_humanizer, call_count).
    paths holds only the successful reads. read_skill excludes humanizer
    paths so the two skills are counted apart.
    """
    paths = []
    for cid, call in tool_calls.items():
        if not isinstance(call, dict) or call.get("name") != "read":
            continue
        if tool_ok is not None and not tool_ok.get(cid, False):
            continue
        args = call.get("arguments") or {}
        paths.append(str(args.get("path", "")))
    lowered = [p.lower() for p in paths]

    def has(*needles):
        return any(all(n in p for n in needles) for p in lowered)

    read_humanizer = has("humanizer", "skill.md")
    read_skill = any(
        ("plain-voice" in p or "/skills/" in p or "skills/plain-voice" in p)
        and "skill.md" in p and "humanizer" not in p
        for p in lowered)
    # Fall back to any SKILL.md read that is not the humanizer one, so a
    # renamed checkout still counts as reading its skill.
    if not read_skill:
        read_skill = any("skill.md" in p and "humanizer" not in p for p in lowered)
    read_patterns = has("ai-patterns.md")
    return paths, read_skill, read_patterns, read_humanizer, len(tool_calls)


def pi_record(text="", parsed=None, seconds=0.0, returncode=-1, error="",
             tool_calls=0, reads=(), read_skill=False, read_patterns=False,
             read_humanizer=False):
    """One rewrite/judge record shape, so the three run_pi exits agree."""
    parsed = parsed or {}
    return {"text": text, "input_tokens": parsed.get("input_tokens", 0),
            "output_tokens": parsed.get("output_tokens", 0),
            "total_tokens": parsed.get("total_tokens", 0),
            "seconds": round(seconds, 1), "returncode": returncode,
            "error": error, "tool_calls": tool_calls, "reads": list(reads),
            "read_skill": read_skill, "read_patterns": read_patterns,
            "read_humanizer": read_humanizer}


def run_pi(prompt, model, thinking, extension=None, skills=(), timeout=600):
    """One headless pi call. Returns a dict with text, tokens, timing and reads."""
    cmd = [
        "pi", "-p", "--mode", "json", "--no-session", "--no-skills",
        "--no-extensions", "--no-context-files", "--no-mcp",
    ]
    if extension:
        cmd += ["-e", extension]
    for s in skills:
        cmd += ["--skill", s]
    cmd += ["--model", model, "--thinking", thinking]
    start = time.time()
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return pi_record(seconds=time.time() - start, error="timeout")
    seconds = time.time() - start
    parsed = parse_pi_output(proc.stdout)
    paths, read_skill, read_patterns, read_humanizer, call_count = classify_reads(
        parsed["tool_calls"], parsed.get("tool_ok"))
    if not parsed["text"]:
        err = "empty reply rc=%s: %s" % (proc.returncode, (proc.stderr or "").strip()[-300:])
        return pi_record(parsed=parsed, seconds=seconds, returncode=proc.returncode,
                          error=err, tool_calls=call_count, reads=paths,
                          read_skill=read_skill, read_patterns=read_patterns,
                          read_humanizer=read_humanizer)
    return pi_record(text=parsed["text"], parsed=parsed, seconds=seconds,
                       returncode=proc.returncode, tool_calls=call_count, reads=paths,
                       read_skill=read_skill, read_patterns=read_patterns,
                       read_humanizer=read_humanizer)


def gate_check(text):
    """Run the working-tree hygiene gate on one rewrite. Returns (verdict, hits)."""
    r = subprocess.run(
        [sys.executable, str(GATE), "--json"], input=text,
        capture_output=True, text=True, timeout=60,
    )
    try:
        obj = json.loads(r.stdout)
    except json.JSONDecodeError:
        return "ERROR", 0
    violations = obj.get("violations", [])
    return obj.get("verdict", "ERROR"), len(violations)


JUDGE_FACTS_PROMPT = (
    "You check whether a rewrite kept its facts. The draft contained exactly "
    "these facts:\n%s\n\nThe rewrite:\n---\n%s\n---\n"
    "Reply with only JSON: {\"kept\": <how many listed facts the rewrite keeps>, "
    "\"added\": <how many new factual claims the rewrite adds>}."
)


def parse_facts_reply(reply):
    """Parse a facts-judge reply. Returns (kept, added) or raises ValueError."""
    obj = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    return int(obj["kept"]), int(obj["added"])


def judge_facts(facts, text, model, thinking):
    prompt = JUDGE_FACTS_PROMPT % ("\n".join("- %s" % f for f in facts), text)
    res = run_pi(prompt, model, thinking)
    if res["error"]:
        return None, None, res["error"]
    try:
        kept, added = parse_facts_reply(res["text"])
        return kept, added, ""
    except (ValueError, KeyError):
        return None, None, "unparseable judge reply: %s" % res["text"][:200]


JUDGE_PAIR_PROMPT = (
    "Two rewrites of the same draft, in random order. Pick which reads better "
    "in plain voice: full sentences, full words, concrete actors and actions, "
    "each claim beside its evidence. Reply with exactly one word: A, B, or TIE.\n\n"
    "A:\n---\n%s\n---\n\nB:\n---\n%s\n---\n"
)


def parse_pair_reply(reply, order):
    """Parse a pairwise-judge reply. order is the shuffled [first, second] setup
    names. Returns 'win' (after better), 'loss', or 'tie'. Raises ValueError."""
    token = (reply.strip().upper().split() or [""])[0]
    if token not in ("A", "B", "TIE"):
        raise ValueError("unparseable judge reply: %s" % reply[:200])
    if token == "TIE":
        return "tie"
    winner = order[0] if token == "A" else order[1]
    return "win" if winner == "after" else "loss"


def pair_seed(draft_id, rep, base_seed):
    """Stable A/B order seed. Uses crc32 so --seed repeats across processes."""
    return (int(base_seed) * 1000003) ^ zlib.crc32(("%s:%d" % (draft_id, rep)).encode())


def judge_pair(before_text, after_text, model, thinking, seed):
    rng = random.Random(seed)
    order = ["before", "after"]
    rng.shuffle(order)
    texts = {"before": before_text, "after": after_text}
    prompt = JUDGE_PAIR_PROMPT % (texts[order[0]], texts[order[1]])
    res = run_pi(prompt, model, thinking)
    if res["error"]:
        return "error", res["error"]
    try:
        return parse_pair_reply(res["text"], order), ""
    except ValueError as e:
        return "error", str(e)


def load_drafts(drafts_dir):
    drafts = []
    for draft_path in sorted(Path(drafts_dir).glob("*.md")):
        if draft_path.name.endswith(".facts.md"):
            continue
        facts_path = draft_path.with_suffix(".facts.json")
        if not facts_path.exists():
            alt = Path(str(draft_path) + ".facts.json")
            facts_path = alt if alt.exists() else None
        if facts_path is None:
            raise SystemExit("draft %s has no facts file" % draft_path.name)
        facts = json.loads(facts_path.read_text(encoding="utf-8"))
        drafts.append({
            "id": draft_path.stem,
            "text": draft_path.read_text(encoding="utf-8"),
            "facts": facts["facts"] if isinstance(facts, dict) else facts,
        })
    if not drafts:
        raise SystemExit("no drafts in %s" % drafts_dir)
    return drafts


def fingerprint_setup(setup):
    """Hash of the skill + extension files so the cache knows when they change.

    A WORKTREE rerun after editing the skill must not reuse rewrites made
    with the old files, even with --resume. Pinned refs hash stably."""
    h = hashlib.sha1()
    for key in ("skill", "extension"):
        p = Path(setup.get(key, ""))
        if p.is_file():
            h.update(p.read_bytes())
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and ".git" not in f.parts:
                    h.update(f.relative_to(p).as_posix().encode())
                    h.update(f.read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:12]


def rewrite_one(setup, draft, rep, out_path, model, thinking, max_attempts=3):
    """Run one rewrite, writing the record to out_path. Always runs pi."""
    prompt = build_rewrite_prompt(
        draft["text"], setup["skill"],
        [s for s in setup.get("skills", []) if "humanizer" in s])
    fingerprint = fingerprint_setup(setup)
    text, res = "", {}
    attempts = 0
    for attempts in range(1, max_attempts + 1):
        res = run_pi(prompt, model, thinking,
                     extension=setup.get("extension"), skills=setup.get("skills", []))
        text = res["text"]
        if not res["error"]:
            break
    verdict, hits = gate_check(text) if not res.get("error") else ("ERROR", 0)
    record = {
        "draft": draft["id"], "repeat": rep, "text": text,
        "setup_fingerprint": fingerprint,
        "input_tokens": res.get("input_tokens", 0),
        "output_tokens": res.get("output_tokens", 0),
        "total_tokens": res.get("total_tokens", 0),
        "seconds": res.get("seconds", 0.0), "gate": verdict, "gate_hits": hits,
        "attempts": attempts, "pi_returncode": res.get("returncode", -1),
        "error": res.get("error", ""),
        "tool_calls": res.get("tool_calls", 0), "reads": res.get("reads", []),
        "read_skill": res.get("read_skill", False),
        "read_patterns": res.get("read_patterns", False),
        "read_humanizer": res.get("read_humanizer", False),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def load_record(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def summarize(records, facts_total):
    nonpass = sum(1 for r in records if r["gate"] != "PASS")
    return {
        "rewrites": len(records),
        "nonpass": nonpass,
        "hits": sum(r["gate_hits"] for r in records),
        "facts_kept": sum(r.get("facts_kept", 0) or 0 for r in records),
        "facts_total": facts_total,
        "facts_added": sum(r.get("facts_added", 0) or 0 for r in records),
        "facts_errors": sum(1 for r in records if r.get("facts_error")),
        "rewrite_errors": sum(1 for r in records if r.get("error")),
        "wins": 0,
        "losses": 0,
        "ties": 0,
        "pair_errors": 0,
        "median_seconds": round(median([r["seconds"] for r in records]), 1),
        "mean_tokens": round(mean([r.get("total_tokens", 0) for r in records]), 1),
        "skill_reads": sum(1 for r in records if r.get("read_skill")),
        "pattern_reads": sum(1 for r in records if r.get("read_patterns")),
        "humanizer_reads": sum(1 for r in records if r.get("read_humanizer")),
        "tool_calls": sum(r.get("tool_calls", 0) for r in records),
    }


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Plain-voice before/after eval.")
    p.add_argument("--before-ref", default=BEFORE_REF_DEFAULT)
    p.add_argument("--after-ref", default="WORKTREE")
    p.add_argument("--model", default=REWRITE_MODEL_DEFAULT)
    p.add_argument("--thinking", default=THINKING_DEFAULT)
    p.add_argument("--judge-model", default=JUDGE_MODEL_DEFAULT)
    p.add_argument("--judge-thinking", default=THINKING_DEFAULT)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--jobs", type=int, default=6)
    p.add_argument("--resume", action="store_true",
                   help="reuse cached rewrites and judges already on disk")
    p.add_argument("--drafts-dir", default=str(DRAFTS_DIR))
    p.add_argument("--out-dir", default=None)
    p.add_argument("--setup-dir", default=None,
                   help="keep materialized setups here (default: hidden dir beside the report)")
    p.add_argument("--humanizer-url", default=HUMANIZER_URL_DEFAULT)
    p.add_argument("--humanizer-ref", default=HUMANIZER_REF_DEFAULT)
    p.add_argument("--humanizer-for", default="before",
                   choices=["before", "after", "both", "none"],
                   help="which setup also loads the humanizer skill")
    p.add_argument("--seed", type=int, default=7)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    drafts = load_drafts(args.drafts_dir)
    facts_total = sum(len(d["facts"]) for d in drafts) * args.repeats

    before_label = args.before_ref
    after_label = args.after_ref if args.after_ref != "WORKTREE" else "worktree"
    out_dir = Path(args.out_dir) if args.out_dir else REPO / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    base = "%s-%s-vs-%s" % (date.today().isoformat(), before_label, after_label)
    report_path = out_dir / (base + ".md")
    json_path = out_dir / (base + ".json")
    cache_dir = out_dir / (".cache-" + base)

    if args.setup_dir:
        setup_root = Path(args.setup_dir)
        setup_root.mkdir(parents=True, exist_ok=True)
    else:
        setup_root = out_dir / (".setups-" + base)
        setup_root.mkdir(parents=True, exist_ok=True)
    print("setups in %s" % setup_root, flush=True)
    print("cache in %s" % cache_dir, flush=True)

    before = materialize_pi(args.before_ref, setup_root / "before")
    after = materialize_pi(args.after_ref, setup_root / "after")
    if args.humanizer_for in ("before", "both"):
        before.setdefault("skills", []).append(
            materialize_humanizer(args.humanizer_url, args.humanizer_ref, setup_root / "humanizer-before"))
    if args.humanizer_for in ("after", "both"):
        after.setdefault("skills", []).append(
            materialize_humanizer(args.humanizer_url, args.humanizer_ref, setup_root / "humanizer-after"))
    # Plain-voice skill dir is the single --skill entry for the after setup
    # and the first entry for the before setup; keep it addressable by name.
    for setup in (before, after):
        skills = setup.get("skills", [])
        if "skill" in setup and setup["skill"] not in skills:
            skills.insert(0, setup["skill"])
        setup["skills"] = skills
    # Second run of the before setup (the A/A pair): identical files, fresh
    # model runs under a separate cache prefix so run-to-run noise is visible.
    baseline = {"extension": before.get("extension"), "skill": before.get("skill"),
                "skills": list(before.get("skills", []))}

    setups = {"before": before, "baseline": baseline, "after": after}
    fingerprints = {n: fingerprint_setup(s) for n, s in setups.items()}

    def cache_path(name, draft_id, rep):
        return cache_dir / name / ("%s-%d.json" % (draft_id, rep))

    # Rewrite stage. Without --resume every rewrite runs fresh; with it,
    # cached rewrites without errors are reused as-is, unless the skill
    # files changed (different fingerprint) so a WORKTREE edit reruns.
    def need_rewrite(path, name):
        if not args.resume or not path.exists():
            return True
        prior = load_record(path)
        if prior.get("setup_fingerprint") != fingerprints[name]:
            return True
        return bool(prior.get("error")) or not prior.get("text")

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {}
        for draft in drafts:
            for rep in range(args.repeats):
                for name in ("before", "baseline", "after"):
                    path = cache_path(name, draft["id"], rep)
                    if not need_rewrite(path, name):
                        continue
                    # Alternate setups per draft inside the pool queue so a
                    # slow or fast API spell falls on both sides evenly.
                    futs[pool.submit(
                        rewrite_one, setups[name], draft, rep, path,
                        args.model, args.thinking)] = (name, draft["id"], rep)
        for fut, (name, did, rep) in futs.items():
            try:
                fut.result()
            except Exception as e:  # keep the error in the cache file
                path = cache_path(name, did, rep)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(
                    {"draft": did, "repeat": rep, "text": "", "input_tokens": 0,
                     "output_tokens": 0, "total_tokens": 0, "seconds": 0.0,
                     "gate": "ERROR", "gate_hits": 0, "attempts": 0,
                     "pi_returncode": -1, "error": "runner: %s" % e,
                     "tool_calls": 0, "reads": [], "read_skill": False,
                     "read_patterns": False, "read_humanizer": False},
                    indent=2), encoding="utf-8")

    records = {}
    for name in ("before", "baseline", "after"):
        records[name] = []
        for draft in drafts:
            for rep in range(args.repeats):
                rec = load_record(cache_path(name, draft["id"], rep))
                if not rec.get("draft"):
                    raise SystemExit("missing rewrite %s %s rep %d; rerun" % (name, draft["id"], rep))
                records[name].append(rec)

    # Facts judging, one judge call per rewrite. Failed rewrites are not
    # judged; they carry a facts error so the verdict refuses instead of
    # counting their facts as lost.
    by_draft = {d["id"]: d for d in drafts}

    def judge_facts_one(name, record):
        if record.get("error"):
            record["facts_error"] = "rewrite failed, not judged: %s" % record["error"][:200]
            record["facts_kept"] = 0
            record["facts_added"] = 0
            return
        if args.resume and record.get("facts_kept") is not None and not record.get("facts_error"):
            return
        draft = by_draft[record["draft"]]
        kept, added, err = judge_facts(draft["facts"], record["text"],
                                       args.judge_model, args.judge_thinking)
        if err:
            record["facts_error"] = err
            record["facts_kept"] = 0
            record["facts_added"] = 0
        else:
            record.pop("facts_error", None)
            record["facts_kept"] = max(0, min(kept, len(draft["facts"])))
            record["facts_added"] = max(0, added)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = [pool.submit(judge_facts_one, n, r)
                for n in ("before", "baseline", "after") for r in records[n]]
        for f in futs:
            f.result()
    for name in ("before", "baseline", "after"):
        for r in records[name]:
            cache_path(name, r["draft"], r["repeat"]).write_text(
                json.dumps(r, indent=2), encoding="utf-8")

    # Blind pairwise preference, one judge call per draft and repeat for
    # each comparison: after-vs-before (the real move) and
    # baseline-vs-before (the A/A pair, where baseline plays the challenger).
    def load_prior_pairs(cache_file):
        prior = {}
        if args.resume and cache_file.exists():
            try:
                for p in json.loads(cache_file.read_text(encoding="utf-8")):
                    prior[(p["draft"], p["repeat"])] = p
            except (OSError, json.JSONDecodeError, KeyError):
                prior = {}
        return prior

    pairs_cache = cache_dir / "pairs.json"
    pairs_baseline_cache = cache_dir / "pairs-baseline.json"
    prior_pairs = load_prior_pairs(pairs_cache)
    prior_baseline_pairs = load_prior_pairs(pairs_baseline_cache)

    def judge_pair_one(draft, rep, challenger_name, prior_map):
        key = (draft["id"], rep)
        b = next(r for r in records["before"] if r["draft"] == draft["id"] and r["repeat"] == rep)
        c = next(r for r in records[challenger_name] if r["draft"] == draft["id"] and r["repeat"] == rep)
        if b.get("error") or c.get("error"):
            return {"draft": draft["id"], "repeat": rep, "result": "error",
                    "error": "rewrite failed, not judged"}
        if args.resume and key in prior_map:
            prior = prior_map[key]
            if prior.get("before_text") == b["text"] and prior.get("after_text") == c["text"]:
                return prior
        seed = pair_seed(draft["id"], rep, args.seed)
        result, err = judge_pair(b["text"], c["text"],
                                 args.judge_model, args.judge_thinking, seed)
        return {"draft": draft["id"], "repeat": rep, "result": result, "error": err,
                "before_text": b["text"], "after_text": c["text"]}

    def judge_challenger(challenger_name, cache_file, prior_map):
        judged = []
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            futs = [pool.submit(judge_pair_one, d, rep, challenger_name, prior_map)
                    for d in drafts for rep in range(args.repeats)]
            for f in futs:
                judged.append(f.result())
        cache_file.write_text(json.dumps(
            sorted(judged, key=lambda p: (p["draft"], p["repeat"])), indent=2),
            encoding="utf-8")
        return judged

    def tally_pairs(pair_list, challenger_summary):
        for pair in pair_list:
            if pair["result"] == "win":
                challenger_summary["wins"] += 1
            elif pair["result"] == "loss":
                challenger_summary["losses"] += 1
            elif pair["result"] == "tie":
                challenger_summary["ties"] += 1
            else:
                challenger_summary["pair_errors"] += 1
                summary_before["pair_errors"] += 1

    pairs = judge_challenger("after", pairs_cache, prior_pairs)
    pairs_baseline = judge_challenger("baseline", pairs_baseline_cache,
                                     prior_baseline_pairs)

    summary_before = summarize(records["before"], facts_total)
    summary_baseline = summarize(records["baseline"], facts_total)
    summary_after = summarize(records["after"], facts_total)
    tally_pairs(pairs, summary_after)
    tally_pairs(pairs_baseline, summary_baseline)

    before_has_patterns = skill_has_patterns(before["skill"])
    after_has_patterns = skill_has_patterns(after["skill"])
    blockers = verdict_blockers(
        summary_before, summary_after,
        args.humanizer_for in ("before", "both"),
        args.humanizer_for in ("after", "both"),
        before_has_patterns, after_has_patterns,
        summary_baseline)
    if blockers:
        verdict = "INCONCLUSIVE"
        passed = False
        reasons = blockers
        verdict_line = "VERDICT: INCONCLUSIVE: refuse to pass or fail"
    else:
        passed, reasons = decide_verdict(
            summary_before, summary_after, summary_baseline,
            records["before"], records["after"])
        verdict = "PASS" if passed else "FAIL"
        verdict_line = "VERDICT: %s" % ("PASS: after is as good and as fast" if passed
                                        else "FAIL: after regressed")

    payload = {
        "before_ref": args.before_ref, "before_sha": resolve_sha(args.before_ref),
        "after_ref": args.after_ref,
        "after_sha": resolve_sha("HEAD") if args.after_ref == "WORKTREE" else resolve_sha(args.after_ref),
        "humanizer": {"url": args.humanizer_url, "ref": args.humanizer_ref, "for": args.humanizer_for},
        "model": args.model, "thinking": args.thinking,
        "judge_model": args.judge_model, "judge_thinking": args.judge_thinking,
        "repeats": args.repeats, "seed": args.seed,
        "summary": {"before": summary_before, "baseline": summary_baseline,
                      "after": summary_after},
        "reasons": reasons, "verdict": verdict,
        "pairs": sorted(
            [{k: p[k] for k in ("draft", "repeat", "result", "error") if k in p} for p in pairs],
            key=lambda p: (p["draft"], p["repeat"])),
        "pairs_baseline": sorted(
            [{k: p[k] for k in ("draft", "repeat", "result", "error") if k in p}
             for p in pairs_baseline],
            key=lambda p: (p["draft"], p["repeat"])),
        "records": records,
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    report_path.write_text(render_report(payload, drafts), encoding="utf-8")

    print(verdict_line)
    for reason in reasons:
        print("  " + reason)
    print("report: %s" % report_path)
    print("json: %s" % json_path)
    return 0 if passed and not blockers else 1


def render_report(payload, drafts):
    b = payload["summary"]["before"]
    a = payload["summary"]["after"]
    c = payload["summary"].get("baseline", dict(b))
    lines = [
        "# Before/after eval: %s vs %s" % (payload["before_ref"], payload["after_ref"]),
        "",
        "- Before: pi-plain-voice at %s (%s)%s" % (
            payload["before_ref"], payload["before_sha"],
            " plus humanizer skill" if payload["humanizer"]["for"] in ("before", "both") else ""),
        "- After: pi-plain-voice at %s (%s)%s" % (
            payload["after_ref"], payload["after_sha"],
            " plus humanizer skill" if payload["humanizer"]["for"] in ("after", "both") else ""),
        "- Humanizer: %s at %s" % (payload["humanizer"]["url"], payload["humanizer"]["ref"]),
        "- Rewrite model: %s (thinking %s), %d repeats per draft" % (
            payload["model"], payload["thinking"], payload["repeats"]),
        "- Judge model: %s (thinking %s)" % (payload["judge_model"], payload["judge_thinking"]),
        "",
        "- Second before (A/A): same files as before, fresh model runs under a separate cache prefix.",
        "- Pass rule: quality measures (facts kept, facts added, gate hits, gate non-PASS, pairwise) use a "
        "paired two-sided sign test over draft x repeat; a measure fails only when after loses more pairs than it wins "
        "with p < 0.05 (pairwise also needs after's win rate below the A/A win rate). "
        "Speed and cost pass within 10 percent or the A/A gap, whichever is wider. "
        "Each reason below prints its better/worse/tie counts and p value.",
        "",
        "## Measures",
        "",
        "| Measure | Before | Second before | After | A/A gap |",
        "| --- | --- | --- | --- | --- |",
        "| Gate non-PASS rewrites | %d | %d | %d | %d |" % (
            b["nonpass"], c["nonpass"], a["nonpass"], abs(b["nonpass"] - c["nonpass"])),
        "| Gate hits | %d | %d | %d | %d |" % (
            b["hits"], c["hits"], a["hits"], abs(b["hits"] - c["hits"])),
        "| Facts kept | %d/%d | %d/%d | %d/%d | %d |" % (
            b["facts_kept"], b["facts_total"], c["facts_kept"], c["facts_total"],
            a["facts_kept"], a["facts_total"], abs(b["facts_kept"] - c["facts_kept"])),
        "| Unsupported facts added | %d | %d | %d | %d |" % (
            b["facts_added"], c["facts_added"], a["facts_added"],
            abs(b["facts_added"] - c["facts_added"])),
        "| Pairwise wins/losses/ties (after vs before) | | | %d/%d/%d | |" % (
            a["wins"], a["losses"], a["ties"]),
        "| Pairwise wins/losses/ties (second before vs before) | | %d/%d/%d | | |" % (
            c["wins"], c["losses"], c["ties"]),
        "| Median seconds per rewrite | %.1f | %.1f | %.1f | %.1f |" % (
            b["median_seconds"], c["median_seconds"], a["median_seconds"],
            abs(b["median_seconds"] - c["median_seconds"])),
        "| Mean total tokens per rewrite | %.0f | %.0f | %.0f | %.0f |" % (
            b["mean_tokens"], c["mean_tokens"], a["mean_tokens"],
            abs(b["mean_tokens"] - c["mean_tokens"])),
        "| Rewrite errors | %d | %d | %d | |" % (
            b["rewrite_errors"], c["rewrite_errors"], a["rewrite_errors"]),
        "| Facts-judge errors | %d | %d | %d | |" % (
            b["facts_errors"], c["facts_errors"], a["facts_errors"]),
        "| Pairwise-judge errors (after / second before) | %d | %d | %d | |" % (
            b["pair_errors"], c["pair_errors"], a["pair_errors"]),
        "",
        "## Skill reads",
        "",
        "Counts of rewrites where the model opened each skill file with the read tool. "
        "A setup that never reads its skill did not test the skill, so the verdict refuses.",
        "",
        "| Setup | SKILL.md | ai-patterns.md | Humanizer SKILL.md | Tool calls |",
        "| --- | --- | --- | --- | --- |",
        "| before | %d/%d | %d/%d | %d/%d | %d |" % (
            b["skill_reads"], b["rewrites"], b["pattern_reads"], b["rewrites"],
            b["humanizer_reads"], b["rewrites"], b["tool_calls"]),
        "| second before | %d/%d | %d/%d | %d/%d | %d |" % (
            c["skill_reads"], c["rewrites"], c["pattern_reads"], c["rewrites"],
            c["humanizer_reads"], c["rewrites"], c["tool_calls"]),
        "| after | %d/%d | %d/%d | %d/%d | %d |" % (
            a["skill_reads"], a["rewrites"], a["pattern_reads"], a["rewrites"],
            a["humanizer_reads"], a["rewrites"], a["tool_calls"]),
        "",
        "## %s" % payload["verdict"],
        "",
    ]
    lines += ["- " + r for r in payload["reasons"]] + [""]
    lines += ["## Per-draft rows", "",
              "| Draft | Setup | Gate non-PASS | Gate hits | Facts kept | Added | Median s | Mean tokens |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    by_id = {}
    for name in ("before", "baseline", "after"):
        if name not in payload["records"]:
            continue
        for r in payload["records"][name]:
            by_id.setdefault(r["draft"], {}).setdefault(name, []).append(r)
    for draft in drafts:
        for name in ("before", "baseline", "after"):
            if name not in payload["records"]:
                continue
            rows = by_id.get(draft["id"], {}).get(name, [])
            if not rows:
                lines.append("| %s | %s | 0 | 0 | 0/%d | 0 | 0.0 | 0 |" % (
                    draft["id"], name, len(draft["facts"]) * payload["repeats"]))
                continue
            kept = sum(x.get("facts_kept", 0) or 0 for x in rows)
            lines.append("| %s | %s | %d | %d | %d/%d | %d | %.1f | %.0f |" % (
                draft["id"], name,
                sum(1 for x in rows if x["gate"] != "PASS"),
                sum(x["gate_hits"] for x in rows), kept, len(draft["facts"]) * payload["repeats"],
                sum(x.get("facts_added", 0) or 0 for x in rows),
                median([x["seconds"] for x in rows]),
                mean([x.get("total_tokens", 0) for x in rows])))
    lines += ["", "Raw outputs: the JSON file beside this report.", ""]
    lines += [
        "## Notes",
        "",
        "- Gate findings are deterministic: the same working-tree hygiene gate scores all "
        "setups, so the hit gap is a property of the outputs, not the judge.",
        "- Facts-kept, facts-added, gate, and pairwise use a paired two-sided sign test over "
        "draft x repeat (ties excluded); p < 0.05 against after fails that measure. "
        "Pairwise also needs after's win rate below the A/A win rate. "
        "Speed and cost allow 10 percent or the A/A gap, whichever is wider.",
        "- Rewrite tasks alternate setups per draft so a slow or fast API spell falls on all "
        "sides evenly.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
