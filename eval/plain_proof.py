#!/usr/bin/env python3
"""Before/after proof: does rewording make messages easier to follow without
changing what they say?

Beside the present evaluation in eval/run.py, this proof rewords at least
12 made-up messages (closing replies, questions, a plan, a release
question, news; eval/plain-proof/messages.json) with the real rewording
program, bin/plain-voice-reword, and a model named on the command line.
For each message it records, for the original and the plain version, the
internal names left, the listed facts kept, and the phrases a reader
model that knows nothing could not follow. It also records the middle
(median) and slowest seconds, the tokens, and how many rewrites its own
check refused or the model failed.

The model named on the command line is written into a temporary settings
file for the rewriter, so the one program ran unchanged decides nothing
itself. Reader and facts judging run through pi with no tools, skills,
context files or session, so the reader knows nothing but the text in
front of it; the original and the plain version are judged in separate
calls. One judge model (GPT Terra 6.1 on low by default, the same for
every rewording model, so the reports are comparable) does both jobs:
a model marking its own rewrites missed changed meanings another judge
found. Leftover internal names are counted by this program against the
names each made-up message lists -- the full name with its noun and the
bare id itself, overlapping spans counted once -- not by a model.

The report (one Markdown file, with the raw JSON beside it) says for the
model whether fewer phrases were unclear after than before, whether
every listed fact was kept, and how many rewrites took longer than 8
seconds. A measurement that could not be made is named in the report and
never counted as good. Plain versions that lost a fact or changed a
meaning, and plain versions that say the same content twice (once in
plain words and again nearly as in the original), are listed with their
originals. The report ends with the rewording prompt verbatim, so a
saved report shows the exact prompt its run used.

Standard library only. Model calls cost usage; rerun it after a change
to the prompt or the model named:

    python3 eval/plain_proof.py --model anthropic/claude-haiku-5-5 --thinking off
    python3 eval/plain_proof.py --model openrouter/openai/gpt-6.1-terra --thinking low
    python3 eval/plain_proof.py --model muse-sdk/muse-ember-1.1 --thinking off \
        --extension ~/.pi/agent/npm/node_modules/@pipod/pi-muse-subscription

All runs above use the same judge by default.

Terra is reached through the OpenRouter login on this Mac. The muse-sdk
provider needs its one extension loaded, as in the rewriter's settings
file; models whose provider pi carries built in need none.
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run import parse_pi_output

REPO = Path(__file__).resolve().parents[1]
REWRITER = REPO / "bin" / "plain-voice-reword"
PROMPT_PATH = REPO / "bin" / "plain-voice-reword.prompt.txt"
DEFAULT_MESSAGES = REPO / "eval" / "plain-proof" / "messages.json"
DEFAULT_RESULTS = REPO / "eval" / "plain-proof" / "results"
REQUIRED_KINDS = {"closing-reply", "question", "plan", "release-question", "news"}
# One judge for both models, so the two reports are comparable: a model
# marking its own rewrites missed changed meanings another judge found.
JUDGE_MODEL_DEFAULT = "openrouter/openai/gpt-6.1-terra"
JUDGE_THINKING_DEFAULT = "low"
SLOW_SECONDS = 8.0

UNCLEAR_PROMPT = (
    "You know nothing about the project or person this text comes from, and "
    "nothing in it is explained to you. List each phrase you could not follow "
    "without insider knowledge: a name, abbreviation, project word or "
    "reference whose meaning you cannot tell from the text itself. Copy each "
    "phrase exactly as written. Reply with only JSON: "
    "{\"unclear\": [\"phrase\"]}. Use an empty list when every phrase is clear.\n\n"
    "Text:\n---\n%s\n---"
)

FACTS_PROMPT = (
    "You check whether a plain rewrite kept its facts and changed no meaning. "
    "The original contained exactly these listed facts:\n%s\n\n"
    "Original:\n---\n%s\n---\n\nPlain version:\n---\n%s\n---\n"
    "Reply with only JSON: {\"kept\": <how many listed facts the plain version "
    "keeps, counting a fact as kept when a reader of the plain version learns "
    "the same thing: dropping an internal name or label, explaining what a "
    "thing does, or saying it in different ordinary words does not by itself "
    "lose or change a fact. Count a fact changed only when the plain version "
    "would lead the reader to believe something different, such as a "
    "different criterion, a narrower or wider set, or a different condition>, "
    "\"lost\": [listed facts, copied as listed, that the plain version drops], "
    "\"changed\": [short notes on listed facts whose meaning the plain version "
    "changes], \"added\": [new factual claims the plain version adds], "
    "\"duplicated\": [short quoted passages where the plain version states "
    "the same fact or claim twice, once in plain words and again in words "
    "nearly as in the original, so the second statement closely resembles "
    "the original's own wording. Explaining a fact again in new plain words, "
    "or an internal name left once in brackets after its explanation, is "
    "not a repetition, and neither is a noun phrase that names or explains "
    "the subject of a sentence: a repetition is the same fact stated in "
    "two statements]}."
)


def parts_display(parts):
    """Part texts under their names, for judges and for the report."""
    if not isinstance(parts, dict):
        return ""
    return "\n\n".join("%s:\n%s" % (name, text) for name, text in parts.items())


def count_internal_names(text, names):
    """Occurrences of the listed internal names in text.

    Each message lists a name with its noun ("zqx-3.7 indexer", "Run k7")
    and the bare id or name itself ("zqx-3.7", "k7"), because a plain
    version may leave the bare id standing in brackets where the full
    phrase no longer stands. Overlapping spans merge, so one occurrence
    of the phrase and its id inside it counts once, not twice. A single
    capitalised word ("Map") counts only with that capital, so the
    ordinary word in an explanation does not count as the name; every
    other name matches whatever the case of its letters."""
    spans = []
    lowered = text.lower()
    for name in names or []:
        if not isinstance(name, str) or not name.strip():
            continue
        needle = name.strip()
        capitalised = len(needle.split()) == 1 and needle.isalpha() \
            and needle[0].isupper() and needle[1:].islower()
        haystack = text if capitalised else lowered
        target = needle if capitalised else needle.lower()
        start = 0
        while True:
            found = haystack.find(target, start)
            if found < 0:
                break
            spans.append((found, found + len(target)))
            start = found + len(target)
    spans.sort()
    total = 0
    end = -1
    for span_start, span_end in spans:
        if span_start >= end:
            total += 1
            end = span_end
        elif span_end > end:
            end = span_end
    return total


def _json_object(reply):
    """The JSON object inside a model reply, or raise ValueError."""
    try:
        start = reply.index("{")
        end = reply.rindex("}") + 1
        obj = json.loads(reply[start:end])
    except (ValueError, RecursionError) as exc:
        raise ValueError("no JSON object in reply: %s" % reply[:200]) from exc
    if not isinstance(obj, dict):
        raise ValueError("reply JSON is not an object: %s" % reply[:200])
    return obj


def _string_list(obj, key):
    if key not in obj:
        raise ValueError("reply has no %r field" % key)
    value = obj[key]
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError("reply field %r is not a list of strings" % key)
    return [item.strip() for item in value if item.strip()]


def parse_unclear_reply(reply):
    """Phrases a reader that knows nothing could not follow. Raises ValueError."""
    return _string_list(_json_object(reply), "unclear")


def parse_facts_reply(reply):
    """Kept count plus lost, changed, added and duplicated lists. Raises ValueError."""
    obj = _json_object(reply)
    kept = obj.get("kept")
    if not isinstance(kept, int) or isinstance(kept, bool) or kept < 0:
        raise ValueError("reply field 'kept' is not a non-negative count")
    return {
        "kept": kept,
        "lost": _string_list(obj, "lost"),
        "changed": _string_list(obj, "changed"),
        "added": _string_list(obj, "added"),
        "duplicated": _string_list(obj, "duplicated"),
    }


def load_messages(path):
    """Made-up messages from a JSON file: a list, or an object holding one."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    messages = data.get("messages") if isinstance(data, dict) else data
    if not isinstance(messages, list):
        raise ValueError("messages file holds no list of messages")
    validate_messages(messages)
    return messages


def validate_messages(messages):
    """The proof's floor: at least 12 messages covering every required kind.

    Raises ValueError naming the first fault found."""
    if len(messages) < 12:
        raise ValueError("the proof needs at least 12 made-up messages, got %d"
                         % len(messages))
    ids = set()
    kinds = set()
    for msg in messages:
        if not isinstance(msg, dict):
            raise ValueError("a message is not a JSON object")
        mid = msg.get("id")
        if not isinstance(mid, str) or not mid.strip():
            raise ValueError("a message has no id")
        if mid in ids:
            raise ValueError("two messages share the id %r" % mid)
        ids.add(mid)
        kind = msg.get("kind")
        if kind not in REQUIRED_KINDS:
            raise ValueError("message %r has kind %r, not one of %s"
                             % (mid, kind, sorted(REQUIRED_KINDS)))
        kinds.add(kind)
        parts = msg.get("parts")
        if not isinstance(parts, dict) or not parts or \
                any(not isinstance(v, str) or not v.strip() for v in parts.values()):
            raise ValueError("message %r holds no readable part texts" % mid)
        if not isinstance(msg.get("background", ""), str):
            raise ValueError("message %r has a background that is not text" % mid)
        keep = msg.get("keep", [])
        if not isinstance(keep, list) or any(not isinstance(k, str) for k in keep):
            raise ValueError("message %r has keep passages that are not text" % mid)
        facts = msg.get("facts")
        if not isinstance(facts, list) or not facts or \
                any(not isinstance(f, str) or not f.strip() for f in facts):
            raise ValueError("message %r lists no facts" % mid)
        names = msg.get("internal_names")
        if not isinstance(names, list) or not names or \
                any(not isinstance(n, str) or not n.strip() for n in names):
            raise ValueError("message %r lists no internal names" % mid)
    missing = REQUIRED_KINDS - kinds
    if missing:
        raise ValueError("the proof needs messages of every kind; missing %s"
                         % sorted(missing))


def _measured(records, key):
    """Values of key over the records where it was measured."""
    return [r[key] for r in records if r.get(key) is not None]


def verdict_for(records):
    """The three verdict questions for one model, on made-up or real records.

    A missing measurement makes its question not good, never good: fewer
    unclear phrases needs every message measured on both versions, and
    every fact kept needs every facts count measured and equal to its
    total with nothing lost or changed.
    """
    missing = []
    for rec in records:
        missing.extend(rec.get("errors") or [])
        derived = (
            ("unclear_before", "could not follow in the original",
             "the phrases a reader could not follow in the original were "
             "not measured"),
            ("unclear_after", "could not follow in the plain version",
             "the phrases a reader could not follow in the plain version "
             "were not measured"),
            ("facts_kept", "listed facts were kept",
             "whether the listed facts were kept was not measured, and "
             "neither was whether it repeats the same content twice"),
            ("seconds", "seconds were not measured",
             "the rewrite seconds were not measured"),
        )
        for key, fragment, words in derived:
            if rec.get(key) is None:
                note = "%s: %s" % (rec["id"], words)
                if not any(m.startswith(rec["id"] + ":") and fragment in m
                           for m in missing):
                    missing.append(note)
    unclear_b = [len(r["unclear_before"]) for r in records
                 if r.get("unclear_before") is not None]
    unclear_a = [len(r["unclear_after"]) for r in records
                 if r.get("unclear_after") is not None]
    all_unclear = bool(records) and len(unclear_b) == len(records) \
        and len(unclear_a) == len(records)
    every_kept = bool(records) and all(
        rec.get("facts_kept") is not None
        and rec["facts_kept"] == rec.get("facts_total")
        and not rec.get("lost") and not rec.get("changed")
        for rec in records)
    return {
        "unclear_before_total": sum(unclear_b) if all_unclear else None,
        "unclear_after_total": sum(unclear_a) if all_unclear else None,
        "fewer_unclear": bool(all_unclear and sum(unclear_a) < sum(unclear_b)),
        "unclear_measured": all_unclear,
        "every_fact_kept": bool(every_kept),
        "over_8_seconds": sum(1 for r in records if (r.get("seconds") or 0) > SLOW_SECONDS),
        "missing": missing,
    }


def summarize(records):
    """Totals for the report, each over the messages where it was measured."""
    seconds = [r["seconds"] for r in records if r.get("seconds") is not None]
    token_records = [r for r in records if r.get("tokens")]
    return {
        "messages": len(records),
        "internal_before": sum(r.get("internal_before") or 0 for r in records),
        "internal_after": sum(r["internal_after"] for r in records
                               if r.get("internal_after") is not None),
        "internal_after_measured": len(_measured(records, "internal_after")),
        "facts_total": sum(r.get("facts_total") or 0 for r in records),
        "facts_kept": sum(r["facts_kept"] for r in records
                           if r.get("facts_kept") is not None),
        "facts_measured": len(_measured(records, "facts_kept")),
        "unclear_before": sum(len(r["unclear_before"]) for r in records
                               if r.get("unclear_before") is not None),
        "unclear_before_measured": len(_measured(records, "unclear_before")),
        "unclear_after": sum(len(r["unclear_after"]) for r in records
                              if r.get("unclear_after") is not None),
        "unclear_after_measured": len(_measured(records, "unclear_after")),
        "median_seconds": statistics.median(seconds) if seconds else None,
        "slowest_seconds": max(seconds) if seconds else None,
        "over_8_seconds": sum(1 for s in seconds if s > SLOW_SECONDS),
        "tokens_input": sum((r["tokens"].get("input") or 0) for r in token_records),
        "tokens_output": sum((r["tokens"].get("output") or 0) for r in token_records),
        "tokens_measured": len(token_records),
        "refused": sum(1 for r in records if r.get("exit_code") == 3),
        "failed": sum(1 for r in records if r.get("exit_code") not in (0, 3)),
    }


def _call(fn, *args):
    """One stand-in or real call as (result, error); a raise becomes missing."""
    try:
        result, error = fn(*args)
        return result, error or ""
    except Exception as exc:  # a judge that raises measured nothing
        return None, str(exc)


def _parallel(fn, items, jobs):
    if jobs and jobs > 1 and len(items) > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            return list(pool.map(fn, items))
    return [fn(item) for item in items]


def run_proof(messages, model, thinking, judge_model, judge_thinking,
              reword_fn, unclear_fn, facts_fn, jobs=1):
    """Reword every message, judge every version, and return the payload.

    reword_fn(msg) returns (dict, error) with parts, reason, tokens, model,
    exit_code and seconds. unclear_fn(display_text) returns (phrases, error).
    facts_fn(facts, original_display, plain_display) returns (dict, error)
    as parse_facts_reply gives. A refused (exit 3) or failed rewrite has no
    plain version to judge: its plain measurements stay missing and named.
    The at-least-12 floor is enforced when messages are loaded, so a caller
    may prove a smaller made-up set through this seam.
    """

    def reword_one(msg):
        return _call(reword_fn, msg)

    rewrites = _parallel(reword_one, messages, jobs)
    records = []
    for msg, (rewrite, error) in zip(messages, rewrites):
        rewrite = rewrite or {}
        errors = []
        if error:
            errors.append("%s: the rewrite could not be run: %s" % (msg["id"], error))
        exit_code = rewrite.get("exit_code")
        if exit_code == 3:
            errors.append("%s: no plain version was produced, because the rewrite "
                          "was refused (%s), so whether it repeats the same "
                          "content twice was not measured"
                          % (msg["id"], rewrite.get("reason") or "no reason"))
        elif exit_code != 0:
            errors.append("%s: no plain version was produced, because the rewrite "
                          "failed (%s), so whether it repeats the same content "
                          "twice was not measured"
                          % (msg["id"], rewrite.get("reason") or error or "no reason"))
        if rewrite.get("tokens") is None:
            errors.append("%s: the tokens for this rewrite were not reported"
                          % msg["id"])
        original_text = parts_display(msg["parts"])
        plain_parts = rewrite.get("parts") if exit_code == 0 else None
        records.append({
            "id": msg["id"],
            "kind": msg["kind"],
            "original_parts": msg["parts"],
            "plain_parts": plain_parts,
            "original_text": original_text,
            "plain_text": parts_display(plain_parts) if plain_parts else None,
            "exit_code": exit_code,
            "reason": rewrite.get("reason") or "",
            "seconds": rewrite.get("seconds"),
            "tokens": rewrite.get("tokens"),
            "model_returned": rewrite.get("model"),
            "internal_before": count_internal_names(
                " ".join(msg["parts"].values()), msg.get("internal_names")),
            "internal_after": count_internal_names(
                " ".join(plain_parts.values()), msg.get("internal_names"))
            if plain_parts else None,
            "facts_total": len(msg["facts"]),
            "facts_kept": None,
            "lost": [],
            "changed": [],
            "added": [],
            "duplicated": [],
            "unclear_before": None,
            "unclear_after": None,
            "errors": errors,
        })

    def unclear_original(rec):
        phrases, error = _call(unclear_fn, rec["original_text"])
        return rec["id"], phrases, error

    for mid, phrases, error in _parallel(unclear_original, records, jobs):
        rec = next(r for r in records if r["id"] == mid)
        if phrases is None:
            rec["errors"].append(
                "%s: the phrases a reader could not follow in the original were "
                "not measured%s" % (mid, ": " + error if error else ""))
        else:
            rec["unclear_before"] = phrases

    def judge_plain(rec):
        phrases, perr = _call(unclear_fn, rec["plain_text"])
        facts_result, ferr = _call(
            facts_fn, [m["facts"] for m in messages if m["id"] == rec["id"]][0],
            rec["original_text"], rec["plain_text"])
        return rec["id"], phrases, perr, facts_result, ferr

    plain_records = [r for r in records if r["plain_parts"]]
    for mid, phrases, perr, facts_result, ferr in _parallel(judge_plain, plain_records, jobs):
        rec = next(r for r in records if r["id"] == mid)
        if phrases is None:
            rec["errors"].append(
                "%s: the phrases a reader could not follow in the plain version "
                "were not measured%s" % (mid, ": " + perr if perr else ""))
        else:
            rec["unclear_after"] = phrases
        if facts_result is None:
            rec["errors"].append(
                "%s: whether the listed facts were kept was not measured, and "
                "neither was whether it repeats the same content twice%s"
                % (mid, ": " + ferr if ferr else ""))
        elif not isinstance(facts_result.get("kept"), int) \
                or not 0 <= facts_result["kept"] <= rec["facts_total"]:
            rec["errors"].append(
                "%s: whether the listed facts were kept was not measured, and "
                "neither was whether it repeats the same content twice: the "
                "judge kept count %r is outside the listed facts"
                % (mid, facts_result.get("kept")))
        else:
            rec["facts_kept"] = facts_result["kept"]
            rec["lost"] = facts_result.get("lost") or []
            rec["changed"] = facts_result.get("changed") or []
            rec["added"] = facts_result.get("added") or []
            rec["duplicated"] = facts_result.get("duplicated") or []

    return {
        "model": model,
        "thinking": thinking,
        "judge_model": judge_model,
        "judge_thinking": judge_thinking,
        "records": records,
        "summary": summarize(records),
        "verdict": verdict_for(records),
    }


def _fmt_seconds(value):
    return "not measured" if value is None else "%.1f" % value


def render_report(payload, prompt_text, date_str):
    """One model's Markdown report. Missing measurements are named, not hidden."""
    summary = payload["summary"]
    verdict = payload["verdict"]
    records = payload["records"]
    lines = [
        "# Plain words proof: %s (thinking %s)" % (payload["model"], payload["thinking"]),
        "",
        "- Date: %s" % date_str,
        "- Messages: %d made-up messages in `eval/plain-proof/messages.json` "
        "(closing replies, questions, a plan, a release question, news). "
        "No real project, client or conversation is in them." % summary["messages"],
        "- Rewording program: `bin/plain-voice-reword`, with the model above "
        "written into a temporary settings file for the run.",
        "- Reader and facts judge model: %s (thinking %s), called fresh with "
        "no tools, skills or context files, so it knows nothing but the text "
        "in front of it. The original and the plain version were judged in "
        "separate calls." % (payload["judge_model"], payload["judge_thinking"]),
        "- The original holds every fact listed for it, by construction. "
        "Whether the plain version kept each listed fact was judged by the "
        "facts judge.",
        "",
        "## Original and plain version",
        "",
        "| Measure | Original | Plain version |",
        "| --- | --- | --- |",
        "| Internal names left | %d | %d%s |" % (
            summary["internal_before"], summary["internal_after"],
            "" if summary["internal_after_measured"] == summary["messages"]
            else " (measured for %d of %d messages)" % (
                summary["internal_after_measured"], summary["messages"])),
        "| Listed facts kept | %d/%d | %d/%d%s |" % (
            summary["facts_total"], summary["facts_total"],
            summary["facts_kept"],
            sum(r["facts_total"] for r in records if r.get("facts_kept") is not None),
            "" if summary["facts_measured"] == summary["messages"]
            else " (measured for %d of %d messages)" % (
                summary["facts_measured"], summary["messages"])),
        "| Phrases a reader that knows nothing could not follow | %d%s | %d%s |" % (
            summary["unclear_before"],
            "" if summary["unclear_before_measured"] == summary["messages"]
            else " (measured for %d of %d)" % (
                summary["unclear_before_measured"], summary["messages"]),
            summary["unclear_after"],
            "" if summary["unclear_after_measured"] == summary["messages"]
            else " (measured for %d of %d)" % (
                summary["unclear_after_measured"], summary["messages"])),
        "",
        "## Timing, tokens, refusals and failures",
        "",
        "- Median seconds per rewrite: %s" % _fmt_seconds(summary["median_seconds"]),
        "- Slowest rewrite: %s seconds" % _fmt_seconds(summary["slowest_seconds"]),
        "- Tokens over measured rewrites: %d input, %d output (%d measured, %d not reported)"
        % (summary["tokens_input"], summary["tokens_output"],
           summary["tokens_measured"], summary["messages"] - summary["tokens_measured"]),
        "- Rewrites refused by the rewriter's own check: %d" % summary["refused"],
        "- Rewrites that failed: %d" % summary["failed"],
        "",
        "## Verdict for this model",
        "",
    ]
    if verdict["unclear_measured"]:
        lines.append("- Fewer phrases were unclear after than before: %s (%d before, %d after)"
                     % ("yes" if verdict["fewer_unclear"] else "no",
                        verdict["unclear_before_total"], verdict["unclear_after_total"]))
    else:
        lines.append("- Fewer phrases were unclear after than before: not measured "
                     "(see the missing measurements below; never counted as good)")
    if summary["facts_measured"] < summary["messages"]:
        facts_line = ("not measured (see the missing measurements below; "
                      "never counted as good)")
    else:
        facts_line = "yes" if verdict["every_fact_kept"] else "no"
    lines.append("- Every listed fact was kept in the plain version: %s" % facts_line)
    lines.append("- Rewrites longer than 8 seconds: %d" % verdict["over_8_seconds"])
    lines.append("")
    lines.append("Missing measurements (named here, and never counted as good above):")
    lines.append("")
    if verdict["missing"]:
        lines += ["- " + item for item in verdict["missing"]]
    else:
        lines.append("None. Every measurement was made.")
    lines.append("")

    def _shortfall(rec):
        return rec.get("facts_kept") is not None \
            and rec["facts_kept"] < (rec.get("facts_total") or 0)

    lost_records = [r for r in records
                    if r["lost"] or r["changed"] or r["added"] or _shortfall(r)]
    unmeasured_facts = [r["id"] for r in records if r.get("facts_kept") is None]
    lines += ["## Plain versions that lost a fact or changed a meaning", ""]
    if not lost_records:
        if unmeasured_facts:
            lines.append("None were found, but lost facts and changed meanings "
                         "were not measured for %s, so this says nothing about "
                         "those plain versions." % ", ".join(unmeasured_facts))
        else:
            lines.append("None.")
        lines.append("")
    for rec in lost_records:
        lines.append("### %s (%s)" % (rec["id"], rec["kind"]))
        lines.append("")
        lines.append("Original:")
        lines.append("")
        lines.append(rec["original_text"])
        lines.append("")
        lines.append("Plain version:")
        lines.append("")
        lines.append(rec["plain_text"] or "")
        lines.append("")
        if rec["lost"]:
            lines.append("- Facts lost: %s" % "; ".join(rec["lost"]))
        if rec["changed"]:
            lines.append("- Meanings changed: %s" % "; ".join(rec["changed"]))
        if rec["added"]:
            lines.append("- Facts added that the original does not hold: %s"
                         % "; ".join(rec["added"]))
        if _shortfall(rec) and not rec["lost"] and not rec["changed"]:
            lines.append("- The judge counted only %d of the %d listed facts "
                         "as kept, but named none lost or changed."
                         % (rec["facts_kept"], rec["facts_total"]))
        lines.append("")

    dup_records = [r for r in records if r["duplicated"]]
    lines += ["## Plain versions that say the same content twice", ""]
    if not dup_records:
        if unmeasured_facts:
            lines.append("None were found, but whether a plain version repeats "
                         "the same content was not measured for %s, so this is "
                         "not evidence that this run has none."
                         % ", ".join(unmeasured_facts))
        else:
            lines.append("None. No plain version in this run repeats the same "
                         "content in plain words and again nearly as in the "
                         "original.")
        lines.append("")
    for rec in dup_records:
        lines.append("### %s (%s)" % (rec["id"], rec["kind"]))
        lines.append("")
        lines.append("Original:")
        lines.append("")
        lines.append(rec["original_text"])
        lines.append("")
        lines.append("Plain version:")
        lines.append("")
        lines.append(rec["plain_text"] or "")
        lines.append("")
        lines.append("- Repeated content: %s" % "; ".join(rec["duplicated"]))
        lines.append("")

    lines += ["## Per-message results", "",
              "| Message | Kind | Rewrite | Seconds | Tokens in/out | Internal names | "
              "Facts kept | Unclear phrases |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for rec in records:
        status = {0: "reworded", 3: "refused"}.get(rec["exit_code"], "failed")
        tokens = rec["tokens"] or {}
        lines.append("| %s | %s | %s | %s | %s | %s -> %s | %s | %s |" % (
            rec["id"], rec["kind"], status, _fmt_seconds(rec["seconds"]),
            "%s/%s" % (tokens.get("input"), tokens.get("output"))
            if rec["tokens"] else "not reported",
            rec["internal_before"],
            rec["internal_after"] if rec["internal_after"] is not None else "not measured",
            "%d/%d" % (rec["facts_kept"], rec["facts_total"])
            if rec["facts_kept"] is not None else "not measured",
            "%d -> %s" % (len(rec["unclear_before"]), len(rec["unclear_after"]))
            if rec["unclear_before"] is not None and rec["unclear_after"] is not None
            else "not measured"))
    lines.append("")

    lines += ["## Original and plain texts", ""]
    for rec in records:
        lines.append("### %s (%s)" % (rec["id"], rec["kind"]))
        lines.append("")
        lines.append("Original:")
        lines.append("")
        lines.append(rec["original_text"])
        lines.append("")
        lines.append("Plain version:")
        lines.append("")
        lines.append(rec["plain_text"] if rec["plain_text"] else
                     "No plain version: %s" % (rec["reason"] or "the rewrite did not succeed"))
        if rec["unclear_before"] is not None:
            lines.append("")
            lines.append("Phrases a reader that knows nothing could not follow in the "
                         "original: %s" % ("; ".join(rec["unclear_before"]) or "none"))
        if rec["unclear_after"] is not None:
            lines.append("")
            lines.append("Phrases a reader that knows nothing could not follow in the "
                         "plain version: %s" % ("; ".join(rec["unclear_after"]) or "none"))
        lines.append("")

    lines += ["## Prompt used", "",
              "The rewording prompt in `bin/plain-voice-reword.prompt.txt`, verbatim "
              "as this run used it:", "", "````text", prompt_text.rstrip("\n"), "````", ""]
    return "\n".join(lines)


def make_reword_fn(config_dir, timeout):
    """The real rewriter as a stand-in-shaped call: (result, error) per message."""
    env = dict(os.environ)
    env["PI_PLAIN_VOICE_CONFIG_DIR"] = str(config_dir)

    def reword(msg):
        payload = json.dumps({"parts": msg["parts"],
                              "background": msg.get("background", ""),
                              "keep": msg.get("keep", [])})
        start = time.monotonic()
        try:
            proc = subprocess.run([str(REWRITER)], input=payload, capture_output=True,
                                  text=True, timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            return ({"parts": msg["parts"],
                     "reason": "the rewrite timed out after %d seconds" % timeout,
                     "tokens": None, "model": None, "exit_code": -1,
                     "seconds": round(time.monotonic() - start, 3)}, "")
        seconds = round(time.monotonic() - start, 3)
        parsed = {}
        try:
            parsed = json.loads(proc.stdout)
        except (json.JSONDecodeError, RecursionError):
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}
        return ({"parts": parsed.get("parts") or msg["parts"],
                 "reason": parsed.get("reason") or "",
                 "tokens": parsed.get("tokens"),
                 "model": parsed.get("model"),
                 "exit_code": proc.returncode,
                 "seconds": seconds},
                "" if parsed else (proc.stderr or "").strip()[-300:])

    return reword


def make_pi_fn(model, thinking, extension, timeout):
    """One fresh pi call with no tools, skills, context or session."""

    def call(prompt):
        cmd = ["pi", "-p", "--mode", "json", "--no-session", "--no-tools",
               "--no-skills", "--no-extensions", "--no-context-files",
               "--no-prompt-templates", "--no-mcp", "--no-approve"]
        if extension:
            cmd += ["-e", extension]
        cmd += ["--model", model, "--thinking", thinking]
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True,
                                  text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "the judge call timed out after %d seconds" % timeout
        except OSError as exc:
            return None, "pi could not be started: %s" % exc
        text = parse_pi_output(proc.stdout).get("text") or ""
        if not text:
            detail = (proc.stderr or "").strip().split("\n")[0][:200]
            return None, "pi gave no reply (code %d%s)" % (
                proc.returncode, ": " + detail if detail else "")
        return text, ""

    return call


def make_unclear_fn(call):
    def unclear(display_text):
        reply, error = call(UNCLEAR_PROMPT % display_text)
        if reply is None:
            return None, error
        try:
            return parse_unclear_reply(reply), ""
        except ValueError as exc:
            return None, str(exc)

    return unclear


def make_facts_fn(call):
    def facts(facts_list, original_display, plain_display):
        prompt = FACTS_PROMPT % ("\n".join("- %s" % f for f in facts_list),
                                 original_display, plain_display)
        reply, error = call(prompt)
        if reply is None:
            return None, error
        try:
            return parse_facts_reply(reply), ""
        except ValueError as exc:
            return None, str(exc)

    return facts


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Reword the made-up messages with bin/plain-voice-reword "
                    "and a model named here, and write the before/after proof.")
    parser.add_argument("--model", required=True,
                        help="the rewording model, as pi names it (for example "
                             "anthropic/claude-haiku-5-5)")
    parser.add_argument("--thinking", required=True,
                        help="its thinking level (for example off or low); "
                             "there is no default")
    parser.add_argument("--extension",
                        help="the one pi extension the model's provider needs, "
                             "loaded for the rewriter and, unless "
                             "--judge-extension is given, for the judge only "
                             "when the judge model is the same model")
    parser.add_argument("--judge-model", default=JUDGE_MODEL_DEFAULT,
                        help="the one reader/facts judge model for every "
                             "rewording model (default: %(default)s)")
    parser.add_argument("--judge-thinking", default=JUDGE_THINKING_DEFAULT,
                        help="the judge thinking level (default: %(default)s)")
    parser.add_argument("--judge-extension",
                        help="the one pi extension the judge model's provider "
                             "needs, where pi does not carry it")
    parser.add_argument("--messages", default=str(DEFAULT_MESSAGES),
                        help="made-up messages JSON (default: %(default)s)")
    parser.add_argument("--results-dir", default=str(DEFAULT_RESULTS),
                        help="where the report .md and raw .json are written")
    parser.add_argument("--name", help="report file stem (default: date, model, thinking)")
    parser.add_argument("--jobs", type=int, default=4,
                        help="model calls at once (default: %(default)s)")
    parser.add_argument("--timeout", type=int, default=180,
                        help="seconds one model call may take (default: %(default)s)")
    args = parser.parse_args(argv)

    try:
        messages = load_messages(args.messages)
        prompt_text = PROMPT_PATH.read_text(encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("plain_proof: %s" % exc, file=sys.stderr)
        return 2

    judge_model = args.judge_model
    judge_thinking = args.judge_thinking
    extension = str(Path(args.extension).expanduser()) if args.extension else ""
    if args.judge_extension:
        judge_extension = str(Path(args.judge_extension).expanduser())
    else:
        judge_extension = extension if judge_model == args.model else ""

    with tempfile.TemporaryDirectory(prefix="plain-proof-config-") as tmp:
        config_dir = Path(tmp)
        settings = {"model": args.model, "thinking": args.thinking}
        if extension:
            settings["extension"] = extension
        (config_dir / "settings.json").write_text(json.dumps(settings),
                                                  encoding="utf-8")
        call = make_pi_fn(judge_model, judge_thinking, judge_extension, args.timeout)
        payload = run_proof(
            messages, model=args.model, thinking=args.thinking,
            judge_model=judge_model, judge_thinking=judge_thinking,
            reword_fn=make_reword_fn(config_dir, args.timeout),
            unclear_fn=make_unclear_fn(call),
            facts_fn=make_facts_fn(call),
            jobs=max(1, args.jobs))

    date_str = date.today().isoformat()
    payload["date"] = date_str
    payload["prompt_path"] = "bin/plain-voice-reword.prompt.txt"
    try:
        payload["messages_path"] = str(
            Path(args.messages).resolve().relative_to(REPO))
    except ValueError:
        payload["messages_path"] = str(Path(args.messages))
    stem = args.name or "%s-%s-%s" % (
        date_str,
        args.model.replace("/", "-").replace(":", "-"),
        args.thinking)
    results_dir = Path(args.results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    report_path = results_dir / (stem + ".md")
    raw_path = results_dir / (stem + ".json")
    report_path.write_text(render_report(payload, prompt_text, date_str),
                           encoding="utf-8")
    raw_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    verdict = payload["verdict"]
    print("Wrote %s" % report_path)
    print("Wrote %s" % raw_path)
    print("fewer unclear: %s; every fact kept: %s; over 8 seconds: %d; missing: %d"
          % ("yes" if verdict["fewer_unclear"] else "no",
             "yes" if verdict["every_fact_kept"] else "no",
             verdict["over_8_seconds"], len(verdict["missing"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
