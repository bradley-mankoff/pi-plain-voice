# pi-plain-voice

Plain artifact voice for Pi. One extension, one skill, and two
programs. The extension injects the voice rules into chat; the
skill rewrites drafts and checks them with a fast stdlib-only gate; the
rewording program rewrites a message in plain words with the model
chosen in its settings file; and the words program prints and marks
the insider words those rewrites replaced.

This package replaces the earlier caveman terse mode. Caveman compressed
prose by dropping articles and filler. That saved tokens but read as
compressed chat, not as a document. Plain voice keeps full sentences and
full words, stated for a stranger opening the artifact cold. It reads
slower to write and faster to reuse six months out.

## What it contains

- `extensions/plain-voice.ts`: appends the voice rules to the system
  prompt on `before_agent_start`; adds a `/voice` command to check or
  relax enforcement for one turn. On a screen it also shows each
  closing reply in plain words once the Factory's plain words layer
  is on. It asks `factory plain --mode` before each assistant message
  begins, so switching the layer counts from the next message. With
  the layer on, no streaming text is drawn. When a message finishes
  without a tool call, the whole reply goes to `factory plain --reply`
  on standard input, with `--pane <agent name>` in a Manager's pane
  and without one elsewhere, and the line `Writing the plain version`
  stands in its place until the answer is there. Then the plain
  version only is drawn, without a key being pressed. Where only
  part of a reply could be reworded, that mix is drawn in the
  place of the whole reply, with a `Partly reworded:` line and
  the reason below it; where the answer's text is the original
  again or no text at all, the original is drawn with
  `Not reworded:` and the reason, as a failed rewrite is. A message that
  ends in a tool call is a progress line and stands as written once
  complete. With the layer on `record` or `off`, each finished reply
  is still handed over whole and once, so the trial records unseen,
  and every reply is drawn exactly as written. A rewrite that failed,
  a failing command, or a command that gives no answer within
  10 seconds draws the original with `Not reworded` and the reason,
  but only where the layer is on. The answer is taken as soon as
  the first complete line that is a valid answer has arrived,
  and the command is left to end by itself, so a command that
  prints its line and then takes seconds to close does not hold
  the reply up, and what it does afterwards changes nothing.
  Under `record` or `off` a hanging
  reply ask is ended after 10 seconds and shows nothing new. The mode
  ask is started before a message begins and before the pane starts,
  but the pane does not wait for its answer while the last known
  setting is `record`, `off` or not yet known, and after an ask has
  gone unanswered it does not wait even while the last known setting
  is `on`. A factory that hangs, fails or is absent therefore delays
  neither the start of the pane nor any message under `record` or
  `off`, and shows nothing new there. The one wait that remains is
  while the last known setting is `on` and the last ask was
  answered: that ask is waited for up to 2 seconds, so that a
  switch off is learned before streaming text is held back.
  `/voice original` draws every reworded reply of the pane, a
  partly reworded one included, as its original, each ending with
  the line `As the agent wrote it`, and the same command again
  draws the plain versions and the mixes.
  A drawn text finds its version in one table, from its key to its
  version, by its words alone, so equal words share one version
  wherever they stand, and a progress line with a closing reply's
  words is drawn like it. After a restart on the same conversation,
  every earlier closing reply, on every branch of the session, goes
  into that table from the session's own messages, whatever the
  setting is. With the layer on, its kept version is asked of
  `factory plain --reply --kept` the first time it is drawn, in the
  words the session holds, so no model is asked to reword it again.
  The drawn change is a markdown transformer, so the messages handed
  to the model always hold the originals. `factory plain` knows the
  plain-words setting and does the rest; the extension never calls a
  model or the rewriter itself.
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
- `bin/plain-voice-words`: the program that prints the record of
  insider words the rewriter counted, and sets each word's mark to
  known or to be explained. The record itself stands in
  `bin/plain_voice_record.py`, the one module both programs use to
  open it.
- `eval/plain_proof.py`: the before/after proof for the rewording
  program. It rewords the made-up messages in
  `eval/plain-proof/messages.json` with the real rewriter and a model
  named on its command line, and writes the report described under
  Plain words proof below.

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
{"model": "anthropic/claude-haiku-5-5", "thinking": "off"}
```

The settings file must name the thinking level as well as the model.
One that names a model but no thinking level, or misspells that key,
starts nothing, prints the originals with a reason saying the thinking
level is missing, and exits 4. The `extension` key is
optional. It names the one pi extension the chosen model's provider
needs, and that one extension is loaded with `-e` while extension
discovery stays off, so no other extension loads. A `~` at the start
of the path expands to the home folder. A model whose provider pi
does not carry built in names that extension beside the model and
the thinking level, as this settings file does for
`muse-sdk/muse-ember-1.1`:

```json
{"model": "muse-sdk/muse-ember-1.1", "thinking": "off", "extension": "~/.pi/agent/npm/node_modules/@pipod/pi-muse-subscription"}
```

Models whose provider pi carries built in need no extension key, as
the settings file above shows. When the settings file names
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

### Insider words

The model also names the insider words and terms it replaced or
explained, in an `insider_words` list in its reply JSON, exactly as
they stood in the original. An everyday word used in its insider
sense counts, so "Run" for a scheduled piece of work is named like
any project term. The list only feeds the record, so a malformed one
(not a list, or holding entries that are not strings) counts as
naming nothing, or only its string entries, rather than costing the
plain version. Only a rewrite the check accepts (exit 0) reaches
the record: a refused, failed or ended rewrite, and an unreadable
input, write nothing.

The program itself checks each named word against the two versions,
matched whole and with the same capital and small letters as the model
named it in this rewrite (for a kept count where the model did not name
it, by the spelling first given, except a word with no replacement
counted yet, whose stored spelling is still the one he typed for his
mark, so capitals are ignored; such a word takes the model's spelling
when it is first counted as replaced), outside link addresses and fenced
code blocks, which are left out because both must stay exactly as
written; words in inline code count as standing text, and it counts a
word at most once in one rewrite. So "Run" counts as replaced while an
ordinary "run" stays, although "Run" and "run" are one word in the
record and for marks. A named word that stands in the original and no
longer in the plain version gains one `reworded`, with the rewrite time
as `last` and the pieces of original lines that used it as `examples`,
newest rewrite first and at most three. An example comes from one line:
the line is divided after a full stop, question mark or exclamation mark
followed by a space, and the piece that holds the word is the example,
without the spaces around it, cut to 200 characters with the word inside
when it is longer. Lines are never joined, so a table gives its one row,
a bulleted message gives the bullet that used the word, and a paragraph
wrapped by hand may give part of a sentence; a term split across two
lines still counts and gives no example. A word already in the record
that stands in both versions gains one `kept` instead, whether the model
named it this time or not, as it does when a word marked known was left
as it was, and a kept count likewise updates `last` and `examples`, so
`last` is the last counted rewrite, kept or reworded. A named word that
is not in the original is ignored, and a named word that still stands in
the plain version and is not in the record yet is not counted as
reworded and is not added either. Two rewrites that end together are
counted one after the other in a single transaction, so both reach the
record.

The record is one SQLite file, `words.sqlite3`, in the same config
folder as `settings.json`. Only the two programs open it. Before the
model is asked, the rewriter reads the marks and sends them as an
`Insider word marks` JSON list holding only the words he marked: a
word marked known stays as it is, a word marked explain is
explained, and so is every other insider word not listed as known,
recorded or not. A record that cannot be used
ends `bin/plain-voice-words` with exit 1 and nothing on standard
output, while the rewriter still gives back its plain version and
simply asks with no marks and records nothing.

```sh
bin/plain-voice-words                 # print the whole record
bin/plain-voice-words --know Run      # he knows this word
bin/plain-voice-words --explain zorblax
```

With no argument the words program prints `{"words": [...]}` on one JSON
line, most often reworded first. Each item holds `word`, `reworded`,
`kept`, `mark` (`known`, `explain` or null, null being treated as
explain), `last` and `examples`. `--know` and `--explain` set the mark
whatever the case of the letters in the flag or the word, print that one
item on its own, and add a word not yet recorded with both counts 0, no
`last` and no examples. The first spelling of a word is the one kept,
except that a word held only from a mark takes the model's spelling when
it is first counted as replaced. Exit 0 is done, 2 is wrong arguments
and 1 is a record that cannot be used; on 1 and 2 nothing is printed on
standard output.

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

## Plain words proof

`eval/plain_proof.py` shows whether rewording makes agents' messages
easier to follow without changing what they say, for one named model
at a time. It rewords the 12 made-up messages in
eval/plain-proof/messages.json (closing replies, questions, a plan, a
release question, and news; no real project or conversation) with
`bin/plain-voice-reword`, writing the command-line model and thinking
level into a temporary settings file for the run. For the original and
the plain version it reports the internal names left (counted by the
program against the names each message lists: the full name with its
noun and the bare id itself, so an id left alone in brackets counts,
with one occurrence of a name and its id counted once), the listed
facts kept
(judged by a model), and the phrases a reader model that knows nothing
could not follow (each version judged in a fresh call, with no tools,
skills, or context files). It also reports the median and slowest
rewrite seconds, the tokens, and how many rewrites were refused or
failed. The report's verdict for the model says whether fewer phrases
were unclear after than before, whether every listed fact was kept,
and how many rewrites took longer than 8 seconds; a measurement that
could not be made is named and never counted as good. Plain versions
that lost a fact, changed a meaning, added a fact, or say the same
content twice are listed with their originals, and the report ends
with the rewording prompt verbatim. Rerun it after a change to that
prompt or to the model:

```sh
python3 eval/plain_proof.py --model anthropic/claude-haiku-5-5 --thinking off
python3 eval/plain_proof.py --model openrouter/openai/gpt-6.1-terra --thinking low
```

One judge model judges both runs, so the reports are comparable: GPT
Terra 6.1 on low thinking by default, including for the Claude Haiku run,
because a model marking its own rewrites missed changed meanings
another judge found (`--judge-model`, `--judge-thinking`, and
`--judge-extension` override it). Reports land in
eval/plain-proof/results/ as one Markdown file with the raw JSON beside
it. The proof calls models, so it stays out of FACTORY_CHECK; the
committed reports are the evidence. Model outputs vary between runs, so
a refusal, a lost fact, or a repeated content in one run is counted and
listed, not hidden.

## License

MIT. The AI writing patterns in skills/plain-voice/references/ai-patterns.md
are adapted from the humanizer skill by Siqi Chen (MIT, Copyright (c) 2025
Siqi Chen), which draws on
[Wikipedia: Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing),
maintained by WikiProject AI Cleanup.
