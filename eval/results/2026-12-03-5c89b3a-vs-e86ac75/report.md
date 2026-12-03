# Before/after eval: 5c89b3a vs e86ac75

- Before: pi-plain-voice at 5c89b3a (5c89b3ae7a0ccbe8b09b0d2135aca193075eed88) plus humanizer skill
- After: pi-plain-voice at e86ac75 (e86ac757ba2b4fa4362e808003d841ff3dfcd301)
- Humanizer: https://github.com/blader/humanizer at 38b8890
- Rewrite model: opencode-go/deepseek-v4.1-flash (thinking low), 3 repeats per draft
- Judge model: opencode-go/beam-contributor (thinking low)

## Measures

| Measure | Before | After |
| --- | --- | --- |
| Gate non-PASS rewrites | 7 | 7 |
| Gate hits | 9 | 11 |
| Facts kept | 256/258 | 257/258 |
| Unsupported facts added | 71 | 73 |
| Pairwise wins/losses/ties (after) | | 23/13/0 |
| Median seconds per rewrite | 4.2 | 3.2 |
| Mean tokens per rewrite | 1291 | 1442 |

## FAIL

- gate: after 7 non-PASS/11 hits vs before 7 non-PASS/9 hits
- facts: after kept 257/258 added 73 vs before kept 256/258 added 71
- pairwise: after wins 23 losses 13 ties 0
- speed: after median 3.2s vs before median 4.2s (limit 4.6s)
- cost: after mean 1442 tokens vs before mean 1291 (limit 1420)

## Per-draft rows

| Draft | Setup | Gate non-PASS | Gate hits | Facts kept | Added | Median s | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| chat-deadline | before | 0 | 0 | 18/18 | 1 | 3.1 | 399 |
| chat-deadline | after | 0 | 0 | 18/18 | 3 | 2.5 | 867 |
| chat-outage | before | 0 | 0 | 21/21 | 1 | 2.7 | 1027 |
| chat-outage | after | 0 | 0 | 21/21 | 1 | 2.5 | 905 |
| chat-review | before | 1 | 1 | 24/24 | 3 | 4.3 | 1159 |
| chat-review | after | 0 | 0 | 24/24 | 1 | 2.7 | 1993 |
| commit-cache-key | before | 0 | 0 | 17/18 | 5 | 4.6 | 1759 |
| commit-cache-key | after | 0 | 0 | 18/18 | 8 | 4.0 | 2078 |
| commit-retry-backoff | before | 3 | 4 | 23/24 | 7 | 7.6 | 1476 |
| commit-retry-backoff | after | 1 | 2 | 23/24 | 10 | 3.5 | 1659 |
| commit-timezone | before | 1 | 1 | 21/21 | 7 | 2.4 | 850 |
| commit-timezone | after | 0 | 0 | 21/21 | 6 | 2.3 | 1003 |
| docs-api-errors | before | 0 | 0 | 18/18 | 9 | 3.6 | 1457 |
| docs-api-errors | after | 0 | 0 | 18/18 | 12 | 4.0 | 551 |
| docs-backup | before | 0 | 0 | 24/24 | 6 | 5.2 | 1071 |
| docs-backup | after | 1 | 3 | 24/24 | 7 | 3.4 | 947 |
| docs-onboarding | before | 1 | 1 | 27/27 | 4 | 14.8 | 754 |
| docs-onboarding | after | 3 | 4 | 27/27 | 4 | 16.8 | 1915 |
| pr-dark-mode | before | 0 | 0 | 18/18 | 9 | 2.9 | 1610 |
| pr-dark-mode | after | 1 | 1 | 18/18 | 8 | 2.3 | 1614 |
| pr-export-csv | before | 1 | 2 | 18/18 | 12 | 6.6 | 2213 |
| pr-export-csv | after | 1 | 1 | 18/18 | 7 | 6.1 | 2272 |
| pr-rate-limiter | before | 0 | 0 | 27/27 | 7 | 4.9 | 1716 |
| pr-rate-limiter | after | 0 | 0 | 27/27 | 6 | 5.1 | 1498 |

Raw outputs: eval.json beside this report.

## Notes

- Gate findings are deterministic: the same working-tree hygiene gate   scores both setups, so the hit gap is a property of the outputs, not the judge.
- Facts-kept, facts-added, and pairwise wins come from one judge call per item;   small gaps (here: 2 added facts, 2 gate hits) sit inside single-judge noise,   but the pass rule counts any excess as a fail.
- Rewrite tasks alternate setups per draft so a slow or fast API spell falls   on both sides evenly; an earlier run that batched all before-rewrites first   showed a spurious after-is-slower gap that vanished once interleaved.
