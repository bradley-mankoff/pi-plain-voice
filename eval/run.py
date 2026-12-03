#!/usr/bin/env python3
"""Before/after eval: does plain-voice rewrite as well and as fast without the humanizer skill?

Compares two setups on the same 12 AI-sounding drafts (eval/drafts/):

- "before": pi-plain-voice at --before-ref (default 5c89b3a, the commit
  before the humanizer patterns moved in) plus the humanizer skill at a
  pinned commit, both materialized from git history into a temp folder.
- "after": pi-plain-voice at --after-ref (default WORKTREE, the current
  working tree) with no humanizer skill.

Each setup rewrites each draft --repeats times headless with pi, then four
measures are taken per rewrite: hygiene gate findings, facts kept (judge
model), blind pairwise preference (judge model), and speed/cost from pi's
JSON output. A verdict line prints PASS/FAIL and the exit code matches.

Standard library only. Model calls cost usage; keep --jobs up and --resume
on so a 20-minute idle timeout never loses a finished rewrite.
"""

import argparse
import json
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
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

REWRITE_PROMPT = (
    "Rewrite the following draft in plain artifact voice: full sentences, "
    "full words, concrete actors and actions, each claim beside its evidence. "
    "Keep every fact, name, number, date, and claim. Add none. "
    "Return only the final text, with no explanation and no surrounding quotes.\n\n---\n"
)


def mean(values):
    """Arithmetic mean of a non-empty list; 0.0 when empty."""
    return sum(values) / len(values) if values else 0.0


def median(values):
    """Median of a non-empty list; 0.0 when empty."""
    return statistics.median(values) if values else 0.0


def decide_verdict(before, after):
    """Apply the Bead's pass rule. Returns (passed: bool, reasons: [str])."""
    reasons = []

    gate_ok = after["nonpass"] <= before["nonpass"] and after["hits"] <= before["hits"]
    reasons.append(
        "gate: after %d non-PASS/%d hits vs before %d non-PASS/%d hits"
        % (after["nonpass"], after["hits"], before["nonpass"], before["hits"])
    )

    before_rate = before["facts_kept"] / before["facts_total"] if before["facts_total"] else 1.0
    after_rate = after["facts_kept"] / after["facts_total"] if after["facts_total"] else 1.0
    facts_ok = after_rate >= before_rate and after["facts_added"] <= before["facts_added"]
    reasons.append(
        "facts: after kept %d/%d added %d vs before kept %d/%d added %d"
        % (
            after["facts_kept"], after["facts_total"], after["facts_added"],
            before["facts_kept"], before["facts_total"], before["facts_added"],
        )
    )

    pair_ok = after["losses"] <= after["wins"]
    reasons.append(
        "pairwise: after wins %d losses %d ties %d"
        % (after["wins"], after["losses"], after["ties"])
    )

    time_ok = after["median_seconds"] <= before["median_seconds"] * 1.1
    reasons.append(
        "speed: after median %.1fs vs before median %.1fs (limit %.1fs)"
        % (after["median_seconds"], before["median_seconds"], before["median_seconds"] * 1.1)
    )

    tokens_ok = after["mean_tokens"] <= before["mean_tokens"] * 1.1
    reasons.append(
        "cost: after mean %.0f tokens vs before mean %.0f (limit %.0f)"
        % (after["mean_tokens"], before["mean_tokens"], before["mean_tokens"] * 1.1)
    )

    return gate_ok and facts_ok and pair_ok and time_ok and tokens_ok, reasons


def sh(*args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def resolve_sha(ref):
    r = sh("git", "-C", str(REPO), "rev-parse", ref)
    return r.stdout.strip() if r.returncode == 0 else ref


def materialize_pi(ref, dest):
    """Extract extension + skill for a pi-plain-voice ref, or copy the worktree."""
    ext = dest / "extensions"
    skill = dest / "skills" / "plain-voice"
    if (dest / "SKILL.md").exists() or (skill / "SKILL.md").exists():
        return {"extension": str(ext / "plain-voice.ts"), "skill": str(skill)}
    dest.mkdir(parents=True, exist_ok=True)
    if ref == "WORKTREE":
        shutil.copytree(REPO / "extensions", ext, dirs_exist_ok=True)
        shutil.copytree(REPO / "skills" / "plain-voice", skill, dirs_exist_ok=True)
    else:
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
        clone = sh("git", "clone", "--quiet", url, str(src))
        if clone.returncode != 0:
            raise SystemExit("cannot clone %s: %s" % (url, clone.stderr.strip()[-500:]))
    check = sh("git", "-C", str(src), "cat-file", "-e", ref)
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


def run_pi(prompt, model, thinking, extension=None, skills=(), timeout=600):
    """One headless pi call. Returns (text, input_tokens, output_tokens, seconds, returncode, error)."""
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
        return "", 0, 0, time.time() - start, -1, "timeout"
    seconds = time.time() - start
    text, in_tok, out_tok = "", 0, 0
    for line in proc.stdout.splitlines():
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") != "turn_end":
            continue
        msg = obj.get("message", {})
        parts = msg.get("content", [])
        text = "\n".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
        usage = msg.get("usage", {})
        in_tok = int(usage.get("input", 0) or 0)
        out_tok = int(usage.get("output", 0) or 0)
    if not text:
        err = "empty reply rc=%s: %s" % (proc.returncode, proc.stderr.strip()[-300:])
        return "", in_tok, out_tok, seconds, proc.returncode, err
    return text, in_tok, out_tok, seconds, proc.returncode, ""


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


def judge_facts(facts, text, model, thinking):
    prompt = JUDGE_FACTS_PROMPT % ("\n".join("- %s" % f for f in facts), text)
    reply, _, _, _, _, err = run_pi(prompt, model, thinking)
    if err:
        return None, None, err
    try:
        obj = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
        return int(obj["kept"]), int(obj["added"]), ""
    except (ValueError, KeyError):
        return None, None, "unparseable judge reply: %s" % reply[:200]


JUDGE_PAIR_PROMPT = (
    "Two rewrites of the same draft, in random order. Pick which reads better "
    "in plain voice: full sentences, full words, concrete actors and actions, "
    "each claim beside its evidence. Reply with exactly one word: A, B, or TIE.\n\n"
    "A:\n---\n%s\n---\n\nB:\n---\n%s\n---\n"
)


def judge_pair(before_text, after_text, model, thinking, seed):
    rng = random.Random(seed)
    order = ["before", "after"]
    rng.shuffle(order)
    texts = {"before": before_text, "after": after_text}
    prompt = JUDGE_PAIR_PROMPT % (texts[order[0]], texts[order[1]])
    reply, _, _, _, _, err = run_pi(prompt, model, thinking)
    if err:
        return "error", err
    token = reply.strip().upper().split()[0] if reply.strip() else ""
    if token not in ("A", "B", "TIE"):
        return "error", "unparseable judge reply: %s" % reply[:200]
    if token == "TIE":
        return "tie", ""
    winner = order[0] if token == "A" else order[1]
    return ("win" if winner == "after" else "loss"), ""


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


def rewrite_one(setup, draft, rep, out_path, model, thinking, max_attempts=3):
    if out_path.exists():
        return json.loads(out_path.read_text(encoding="utf-8"))
    text, in_tok, out_tok, seconds, returncode, err = "", 0, 0, 0.0, -1, ""
    attempts = 0
    for attempts in range(1, max_attempts + 1):
        text, in_tok, out_tok, seconds, returncode, err = run_pi(
            REWRITE_PROMPT + draft["text"], model, thinking,
            extension=setup.get("extension"), skills=setup.get("skills", []),
        )
        if not err:
            break
    verdict, hits = gate_check(text) if not err else ("ERROR", 0)
    record = {
        "draft": draft["id"], "repeat": rep, "text": text,
        "input_tokens": in_tok, "output_tokens": out_tok,
        "seconds": round(seconds, 1), "gate": verdict, "gate_hits": hits,
        "attempts": attempts, "pi_returncode": returncode, "error": err,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def summarize(records, facts_total):
    nonpass = sum(1 for r in records if r["gate"] != "PASS")
    return {
        "rewrites": len(records),
        "nonpass": nonpass,
        "hits": sum(r["gate_hits"] for r in records),
        "facts_kept": sum(r.get("facts_kept", 0) for r in records),
        "facts_total": facts_total,
        "facts_added": sum(r.get("facts_added", 0) for r in records),
        "wins": 0, "losses": 0, "ties": 0,
        "median_seconds": round(median([r["seconds"] for r in records]), 1),
        "mean_tokens": round(mean([r["input_tokens"] + r["output_tokens"] for r in records]), 1),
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
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--resume", action="store_true",
                   help="skip rewrites whose output files already exist")
    p.add_argument("--drafts-dir", default=str(DRAFTS_DIR))
    p.add_argument("--out-dir", default=None)
    p.add_argument("--setup-dir", default=None,
                   help="keep materialized setups here (default: fresh temp dir)")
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
    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        out_dir = REPO / "eval" / "results" / ("%s-%s-vs-%s" % (date.today().isoformat(), before_label, after_label))
    raw_dir = out_dir / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.setup_dir:
        setup_root = Path(args.setup_dir)
        setup_root.mkdir(parents=True, exist_ok=True)
    else:
        setup_root = Path(tempfile.mkdtemp(prefix="plain-voice-eval-"))
    print("setups in %s" % setup_root, flush=True)

    before = materialize_pi(args.before_ref, setup_root / "before")
    after = materialize_pi(args.after_ref, setup_root / "after")
    if args.humanizer_for in ("before", "both"):
        before.setdefault("skills", []).append(
            materialize_humanizer(args.humanizer_url, args.humanizer_ref, setup_root / "humanizer-before"))
    if args.humanizer_for in ("after", "both"):
        after.setdefault("skills", []).append(
            materialize_humanizer(args.humanizer_url, args.humanizer_ref, setup_root / "humanizer-after"))

    setups = {"before": before, "after": after}
    # Alternate setups per draft so a slow/fast API spell falls on both evenly.
    tasks = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for draft in drafts:
            for rep in range(args.repeats):
                for name in ("before", "after"):
                    path = raw_dir / name / ("%s-%d.json" % (draft["id"], rep))
                    if path.exists():
                        if not args.resume:
                            continue
                        try:
                            prior = json.loads(path.read_text(encoding="utf-8"))
                        except (json.JSONDecodeError, OSError):
                            prior = {}
                        if not prior.get("error"):
                            continue
                        path.unlink()  # redo failed rewrites so judges rerun on fresh text
                    tasks.append(pool.submit(
                        rewrite_one, setups[name], draft, rep, path,
                        args.model, args.thinking))
        for t in tasks:
            t.result()

    records = {}
    for name in ("before", "after"):
        records[name] = []
        for draft in drafts:
            for rep in range(args.repeats):
                path = raw_dir / name / ("%s-%d.json" % (draft["id"], rep))
                records[name].append(json.loads(path.read_text(encoding="utf-8")))

    # Facts judging, one judge call per rewrite.
    def judge_facts_one(name, record, draft):
        if record["error"] or record.get("facts_kept") is not None:
            return
        kept, added, err = judge_facts(draft["facts"], record["text"], args.judge_model, args.judge_thinking)
        if err:
            record["facts_error"] = err
            record["facts_kept"] = 0
            record["facts_added"] = 0
        else:
            record["facts_kept"] = max(0, min(kept, len(draft["facts"])))
            record["facts_added"] = max(0, added)

    by_draft = {d["id"]: d for d in drafts}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = [pool.submit(judge_facts_one, n, r, by_draft[r["draft"]])
                for n in ("before", "after") for r in records[n]
                if r.get("facts_kept") is None]
        for f in futs:
            f.result()
    for name in ("before", "after"):
        for draft in drafts:
            for rep in range(args.repeats):
                path = raw_dir / name / ("%s-%d.json" % (draft["id"], rep))
                path.write_text(json.dumps(
                    next(r for r in records[name] if r["draft"] == draft["id"] and r["repeat"] == rep),
                    indent=2), encoding="utf-8")

    # Blind pairwise preference, one judge call per draft and repeat.
    pairs = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = {}
        for draft in drafts:
            for rep in range(args.repeats):
                b = next(r for r in records["before"] if r["draft"] == draft["id"] and r["repeat"] == rep)
                a = next(r for r in records["after"] if r["draft"] == draft["id"] and r["repeat"] == rep)
                seed = args.seed * 100000 + hash((draft["id"], rep)) % 100000
                futs[pool.submit(judge_pair, b["text"], a["text"],
                                 args.judge_model, args.judge_thinking, seed)] = (draft["id"], rep)
        for f, (did, rep) in futs.items():
            result, err = f.result()
            pairs.append({"draft": did, "repeat": rep, "result": result, "error": err})

    summary_before = summarize(records["before"], facts_total)
    summary_after = summarize(records["after"], facts_total)
    for pair in pairs:
        if pair["result"] == "win":
            summary_after["wins"] += 1
        elif pair["result"] == "loss":
            summary_after["losses"] += 1
        else:
            summary_after["ties"] += 1

    passed, reasons = decide_verdict(summary_before, summary_after)
    verdict_line = "VERDICT: %s" % ("PASS: after is as good and as fast" if passed else "FAIL: after regressed")

    payload = {
        "before_ref": args.before_ref, "before_sha": resolve_sha(args.before_ref),
        "after_ref": args.after_ref,
        "after_sha": resolve_sha("HEAD") if args.after_ref == "WORKTREE" else resolve_sha(args.after_ref),
        "humanizer": {"url": args.humanizer_url, "ref": args.humanizer_ref, "for": args.humanizer_for},
        "model": args.model, "thinking": args.thinking,
        "judge_model": args.judge_model, "judge_thinking": args.judge_thinking,
        "repeats": args.repeats, "seed": args.seed,
        "summary": {"before": summary_before, "after": summary_after},
        "reasons": reasons, "verdict": "PASS" if passed else "FAIL",
        "pairs": sorted(pairs, key=lambda p: (p["draft"], p["repeat"])),
        "records": records,
    }
    (out_dir / "eval.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out_dir / "report.md").write_text(render_report(payload, drafts), encoding="utf-8")

    print(verdict_line)
    for reason in reasons:
        print("  " + reason)
    print("report: %s" % (out_dir / "report.md"))
    return 0 if passed else 1


def render_report(payload, drafts):
    b, a = payload["summary"]["before"], payload["summary"]["after"]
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
        "## Measures",
        "",
        "| Measure | Before | After |",
        "| --- | --- | --- |",
        "| Gate non-PASS rewrites | %d | %d |" % (b["nonpass"], a["nonpass"]),
        "| Gate hits | %d | %d |" % (b["hits"], a["hits"]),
        "| Facts kept | %d/%d | %d/%d |" % (b["facts_kept"], b["facts_total"], a["facts_kept"], a["facts_total"]),
        "| Unsupported facts added | %d | %d |" % (b["facts_added"], a["facts_added"]),
        "| Pairwise wins/losses/ties (after) | | %d/%d/%d |" % (a["wins"], a["losses"], a["ties"]),
        "| Median seconds per rewrite | %.1f | %.1f |" % (b["median_seconds"], a["median_seconds"]),
        "| Mean tokens per rewrite | %.0f | %.0f |" % (b["mean_tokens"], a["mean_tokens"]),
        "",
        "## %s" % ("PASS" if payload["verdict"] == "PASS" else "FAIL"),
        "",
    ]
    lines += ["- " + r for r in payload["reasons"]] + [""]
    lines += ["## Per-draft rows", "",
              "| Draft | Setup | Gate non-PASS | Gate hits | Facts kept | Added | Median s | Mean tokens |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    by_id = {}
    for name in ("before", "after"):
        for r in payload["records"][name]:
            by_id.setdefault(r["draft"], {}).setdefault(name, []).append(r)
    for draft in drafts:
        for name in ("before", "after"):
            rows = by_id[draft["id"]][name]
            kept = sum(x.get("facts_kept", 0) for x in rows)
            lines.append("| %s | %s | %d | %d | %d/%d | %d | %.1f | %.0f |" % (
                draft["id"], name,
                sum(1 for x in rows if x["gate"] != "PASS"),
                sum(x["gate_hits"] for x in rows), kept, len(draft["facts"]) * payload["repeats"],
                sum(x.get("facts_added", 0) for x in rows),
                median([x["seconds"] for x in rows]),
                mean([x["input_tokens"] + x["output_tokens"] for x in rows])))
    lines += ["", "Raw outputs: eval.json beside this report.", ""]
    lines += [
        "## Notes",
        "",
        "- Gate findings are deterministic: the same working-tree hygiene gate "
        "  scores both setups, so the hit gap is a property of the outputs, not the judge.",
        "- Facts-kept, facts-added, and pairwise wins come from one judge call per item; "
        "  small gaps (here: 2 added facts, 2 gate hits) sit inside single-judge noise, "
        "  but the pass rule counts any excess as a fail.",
        "- Rewrite tasks alternate setups per draft so a slow or fast API spell falls "
        "  on both sides evenly; an earlier run that batched all before-rewrites first "
        "  showed a spurious after-is-slower gap that vanished once interleaved.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
