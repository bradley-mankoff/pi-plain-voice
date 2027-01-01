# pi-plain-voice

Plain artifact voice for Pi. One extension, one skill, and one
rewording program. The extension injects the voice rules into chat; the
skill rewrites drafts and checks them with a fast stdlib-only gate; the
rewording program rewrites a message in plain words with the model
chosen in its settings file.

This package replaces the earlier caveman terse mode. Caveman compressed
prose by dropping articles and filler. That saved tokens but read as
compressed chat, not as a document. Plain voice keeps full sentences and
full words, stated for a stranger opening the artifact cold. It reads
slower to write and faster to reuse six months out.

## What it contains

- `extensions/plain-voice.ts`: appends the voice rules to the system
  prompt on `before_agent_start`; adds a `/voice` command to check or
  relax enforcement for one turn. When a turn ends on a screen, it also
  hands the closing reply whole and once to `factory plain --reply`
  on standard input, in the background and unawaited, with
  `--pane <agent name>` in a Manager's pane and without one elsewhere.
  That command knows the plain-words setting and does the rest; a
  factory that hangs, fails, or is absent delays and shows nothing.
- `skills/plain-voice/SKILL.md`: the same rules as a loadable skill,
  plus rewrite and gate instructions. Used by the extension and by
  other agents that read skills instead of extensions.
- `skills/plain-voice/scripts/hygiene_gate.py`: the stdlib-only gate.
  Reads files or stdin, reports PASS, REVIEW, or FAIL as JSON. Rule
  ids and hints only, so draft text stays on the machine.
- `skills/plain-voice/scripts/deny-phrases.txt`: the gate term lists.
- `bin/plain-voice-reword`: the program that rewrites a message in plain
  words through pi, using the model chosen in its settings file. Its
  prompt stands beside it in `bin/plain-voice-reword.prompt.txt`.

## Plain words rewording

`bin/plain-voice-reword` takes a message in named parts and gives back
the same parts in plain words, for a reader who has seen neither the
plan nor the code. It reads one JSON object on standard input:

```json
{"parts": {"heading": "...", "body": "..."}, "background": "...", "keep": ["exact passage"]}
```

`parts` maps each part name to its text. `background` is a text that
gives context for the rewrite and may be empty. `keep` lists exact
passages that must stay as they are. The program prints one JSON object
with `parts` under the same names, `reason` (empty when the message was
reworded), `tokens` (`input` and `output`, or null where unknown), and
`model` (the model that was asked, or null where none was asked). It
exits 0 when the message was reworded, 2 when the input is not the JSON
shape above (nothing is printed then), 3 when its check refuses the
plain version, and 4 when the settings file names no usable model and
thinking level, or the model gives nothing usable. On exit 3 and on
exit 4 the originals come back with the reason,
and no other model is tried. The caller sets any time limit
and ends the program itself. Ending it with SIGTERM or SIGINT ends
pi too; the program then exits with 128 plus the signal number and
prints nothing. A caller that kills the program outright should
start it in its own process group and end that whole process group,
or pi can be left running.

Before the program gives back a plain version, its check compares the
plain version with the originals part by part. Exit 3, with the
originals and a reason naming what was lost or added, follows when a
part that held text is missing or empty, when a part loses a needed
number, a question number, a link address, a passage listed in `keep`
or a fenced code block exactly as written, when the plain version
adds a number or a link that stands nowhere in the whole message, or
when a {{short|long}} mark that stood whole in the original no longer
stands whole in it. A number is needed when its word begins with a
digit and is no hash or Run id, read without addresses, inline code
or fenced blocks; `Question 2` counts as Q2, each guarded thing
counts as there or not there in its part however often it stood, and
the words inside a whole folding mark may be reworded like others.
The check can refuse too much, as when q2-report.csv counts as a
question or a curly closing quote stays on an address, and a wrong
refusal gives back the original. A number, link or question that was
changed into one the message does not hold is caught whatever its
form, while digits inside a word beginning with a letter can pass,
as can two numbers already in one part changing places.

### Choosing a model

The program asks the one model named in its settings file, together
with its thinking level. There is no default model and no second model.
The settings file is `pi-plain-voice/settings.json` in the
configuration folder (`$XDG_CONFIG_HOME`, or `~/.config` when that
variable is unset):

```json
{"model": "muse-sdk/muse-ember-1.1", "thinking": "off", "extension": "~/.pi/agent/npm/node_modules/@pipod/pi-muse-subscription"}
```

The settings file must name the thinking level as well as the model.
One that names a model but no thinking level, or misspells that key,
starts nothing, prints the originals with a reason saying the thinking
level is missing, and exits 4. The `extension` key is
optional. It names the one pi extension the chosen model's provider
needs, and that one extension is loaded with `-e` while extension
discovery stays off, so no other extension loads. A `~` at the start
of the path expands to the home folder. Models whose provider pi
carries built in need no extension key. When the settings file names
a model and an extension that cannot be used, the program starts
nothing, prints the originals with a reason saying the extension
cannot be used -- not that no model is chosen -- and exits 4.

Set `PI_PLAIN_VOICE_CONFIG_DIR` to use a different folder than the
configuration folder. The tests do this. When the settings file names
no model, the program starts nothing, prints the originals with a
reason saying that no model is chosen, and exits 4.

The message, its background and the passages to keep are sent to the
chosen model, through pi, with background text included so the model
understands what the message is about. Choose the model in the settings
file with that in mind, because the text leaves this Mac for that
model's provider.

## Install

Local path, for development:

```sh
pi install /Users/bradley_mankoff/Developer/projects/pi-plain-voice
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
sending prose drafts. The closing-reply handover above is the one
automatic call the extension makes, and it never runs the gate.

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
