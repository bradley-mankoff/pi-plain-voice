# pi-plain-voice

Plain artifact voice for Pi. One extension plus one skill. The extension
injects the voice rules into chat; the skill rewrites drafts and checks
them with a fast stdlib-only gate.

This package replaces the earlier caveman terse mode. Caveman compressed
prose by dropping articles and filler. That saved tokens but read as
compressed chat, not as a document. Plain voice keeps full sentences and
full words, stated for a stranger opening the artifact cold. It reads
slower to write and faster to reuse six months out.

## What it contains

- `extensions/plain-voice.ts`: appends the voice rules to the system
  prompt on `before_agent_start`; adds a `/voice` command to check or
  relax enforcement for one turn.
- `skills/plain-voice/SKILL.md`: the same rules as a loadable skill,
  plus rewrite and gate instructions. Used by the extension and by
  other agents that read skills instead of extensions.
- `skills/plain-voice/scripts/hygiene_gate.py`: the stdlib-only gate.
  Reads files or stdin, reports PASS, REVIEW, or FAIL as JSON. Rule
  ids and hints only, so draft text stays on the machine.
- `skills/plain-voice/scripts/deny-phrases.txt`: the gate term lists.

## Install

Local path, for development:

```sh
pi install /Users/bradley_mankoff/Developer/personal_code/pi-plain-voice
```

Git, once published:

```sh
pi install git:github.com/bradley-mankoff/pi-plain-voice
```

## Wire at the root

The package is also wired outside the repo at the root, as if a future
project had said it in action. The wiring lives in `AGENTS.md` files
and points at `skill://plain-voice`, which resolves to this repo's
`skills/plain-voice/SKILL.md`:

- `~/AGENTS.md` carries the one-paragraph contract.
- `~/.omp/agent/AGENTS.md` names the same voice for factory work.

Hygiene gate scripts stay manual. No hook or extension runs them
automatically; the agent runs the gate before committing docs or
sending prose drafts.

## Before/after eval

`eval/` proves plain-voice rewrites as well and as fast without the
humanizer skill, and re-proves it after every change to the skill,
its reference file, or the extension prompt. `eval/drafts/` holds 12
deliberately AI-sounding drafts (3 commit messages, 3 PR descriptions,
3 docs sections, 3 chat replies), each with a `.facts.json` file
listing every fact the rewrite must keep. `eval/run.py` (standard
library only) rewrites each draft 3 times per setup, headless with
pi, running the before setup twice (an A/A pair) so the pass rule
can tell a real regression from run-to-run noise, then measures
hygiene gate findings, facts kept (judge model),
blind pairwise preference (judge model), and seconds plus total tokens
per rewrite (input + cacheRead + cacheWrite + output, summed over all
turns). After passes each measure when its gap from before is no worse
than the gap between the two before runs, or within 10 percent for
time and tokens, whichever is wider; pairwise compares after-vs-before
wins against second-before-vs-before wins, and the Measures table
reports the A/A gaps. Each rewrite must open its setup's own skill
files with the
read tool (the before setup: SKILL.md plus the humanizer SKILL.md it
points at; the after setup: SKILL.md plus references/ai-patterns.md);
the report counts those reads per setup, and a setup that never reads its
skill makes the verdict refuse instead of passing or failing. Judge or
rewrite errors are counted in the report and also refuse a verdict.
Rerun it whenever the skill, `ai-patterns.md`, or the
extension prompt changes:

```sh
python3 eval/run.py --jobs 6 --resume
```

Flags pick the two setups (`--before-ref`, `--after-ref`, defaulting
to the 5c89b3a baseline and the working tree), the rewrite model
(`--model`, `--thinking`), and the judge model (`--judge-model`).
The A/B order seed is stable across processes, so reruns repeat the same
pairings. The script prints a VERDICT line (PASS, FAIL, or INCONCLUSIVE
when errors or unread skills refuse a verdict), exits 0 on pass and 1
otherwise, and writes `eval/results/<date>-<before>-vs-<after>.md` with
raw outputs as the JSON file beside it. Hidden `.cache-<...>` and
`.setups-<...>` folders beside them hold resume state and stay out of git.
The eval calls models, so it stays
out of FACTORY_CHECK; committed reports are the evidence.

## License

MIT. The AI writing patterns in skills/plain-voice/references/ai-patterns.md
are adapted from the humanizer skill by Siqi Chen (MIT, Copyright (c) 2025
Siqi Chen), which draws on
[Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing),
maintained by WikiProject AI Cleanup.
