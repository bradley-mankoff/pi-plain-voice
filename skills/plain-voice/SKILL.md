---
name: plain-voice
description: >
  Write documents and chat output in plain artifact voice: full sentences,
  full words, concrete actors and actions, each claim beside its evidence.
  Use when drafting or reviewing docs, commit messages, PR bodies, chat
  summaries, or any prose that must read clean six months out. Replaces
  terse compressed modes for anything another person will read later.
license: MIT
metadata:
  version: "0.2.4"
---

# Plain voice

Write for a stranger opening this cold: full sentences, full words,
concrete actors and actions. Keep each artifact self-contained, with
context restated inside. State each claim beside its evidence, number,
or file path. Match wording and detail to the reader's stated level.
In code comments, give the reason behind the choice and the alternative
passed over.

Deeper checks live in references/ai-patterns.md beside this file. Fast checks run through
the hygiene gate below. Neither replaces the paragraph above; both
enforce it.

## Rewrite process

1. Read the source and mark each AI pattern (patterns 1-38 in references/ai-patterns.md, and its false-positive list before flagging anything).
2. Write a draft. Read it aloud. Check rhythm, details, simple verbs
   such as is and has, and the right level of formality.
3. Ask two questions: what still sounds AI-generated, and did the
   rewrite add or remove any fact, name, number, date, quote,
   citation, ranking, or other claim. Treat any unsupported addition
   or lost claim as an error.
4. Write the final version. State each point naturally instead of
   patching one flagged phrase at a time.

## Chat output

Chat replies follow the same voice. Conclusion first, then evidence.
Fragments only when clearer than a full sentence. No ceremony, no
hedging, no summary paragraph restating what the reply already said.
The final rewrite must not contain em dashes or en dashes; use a
period, comma, colon, or parentheses instead.

## Name things fully

Chat and documents follow the same rule about names. Project wording comes in two kinds.

1. Durable, specific names that earn a place in a glossary, such as "the
five-round test" or "abnormal sales". Define each one, in the glossary or
in the message, before its first use.
2. Throwaway, vague labels coined on the spot, such as "the gap", "the
difference", "lower", "the issue", "the fix". These are forbidden. Write
out the full thing the label stands for instead, every time.

The rule applies to itself: a nickname for wording of the second kind
described above is itself wording of the second kind described above, so use
"wording of the second kind described above" instead of coining a nickname
for that wording.

Two practical tests catch violations of this section. First, every comparison
names both things the comparison compares ("the forward-in-time test error
of 0.094 against the five-round test error of 0.106", never "lower" alone).
Second, a pronoun or a label points only at something named earlier in the
same message or document.

Before:
> The error comes out lower, at 0.094. My claim is that foreclosures cause
> the gap.

After:
> The forward-in-time test error is 0.094, against the five-round test error
> of 0.106. My claim is that foreclosures cause the forward-in-time test
> error of 0.094 to sit below the five-round test error of 0.106.

No hygiene gate rule checks this section: a regex for comparatives without
"than" would flag correct sentences such as "lower bound", so false
positives would cost more than the check earns.

## State the outcome, not the planning

Documents, notebooks, reports, and chat replies state the outcome the reader
needs to trust or use the deliverable, not the planning that led to the
outcome. A planning consideration stays out of the deliverable unless the
reader needs that planning consideration to trust or use the deliverable.
Keep each artifact self-contained for a reader opening the artifact cold, and
keep each sentence in the section whose subject the sentence covers, with any
other section linking to that sentence instead of repeating that sentence.
Code comments keep the reason behind the choice and the alternative passed
over, because that reason is what the reader of the code needs, and code
comments drop the rest of the planning.

Before:
> Sale Condition is one of those 68: it is known before listing and is an input.

After:
> The model uses Sale Condition as one of 68 model inputs.

The After sentence states the outcome the reader of the notebook needs, and
the planning detail about when Sale Condition is known stays out of the
deliverable.

## State the chosen thing only

An artifact for an outside reader states the chosen result and names no rejected result and no project process word. The rejected result and the project process words stay in the project records that hold the decision, such as Beads and planning notes. The Limitations section of the same artifact is the one place that names what the analysis does not cover, and that section uses words the reader uses for the result.

Before:
> The Q-Q plot and the Jarque-Bera p-value are shown, not gated.

After:
> The notebook shows the Q-Q plot and the Jarque-Bera p-value.

The instruction about the reason behind the choice and the alternative passed over applies in code comments only.
No hygiene gate rule checks the chosen thing only rule because each project uses its own project process words and a broad denial pattern would flag correct sentences.

## Hygiene gate

The gate keeps markdown artifacts in plain voice: direct wording,
specific terms, canonical phrasing. It scans files or piped prose and
reports rule ids with repair hints.

```sh
python3 scripts/hygiene_gate.py notes.md
cat draft.md | python3 scripts/hygiene_gate.py
python3 scripts/hygiene_gate.py --staged
python3 scripts/hygiene_gate.py --msg COMMIT_MSG --body COMMIT_BODY
```

| Verdict | Meaning                       | Exit |
| ------- | ----------------------------- | ---- |
| PASS    | artifact reads in plain voice | 0    |
| REVIEW  | polish flagged wording, retry | 2    |
| FAIL    | rework flagged lines, re-run  | 1    |

A FAIL result blocks the change: a residue hit, or more than 3
wording hits, stops the line. For repairs, use the rewrite process
above.

Terms live in `scripts/deny-phrases.txt` (`--terms` overrides the
path); the runner is `scripts/hygiene_gate.py`. The gate uses the
standard library only with a 50 ms budget (`--budget-ms`);
over-budget runs report REVIEW with `over_budget:true`. JSON output
carries rule ids and hints only, so draft text stays private.
