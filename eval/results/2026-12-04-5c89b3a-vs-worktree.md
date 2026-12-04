# Before/after eval: 5c89b3a vs WORKTREE

- Before: pi-plain-voice at 5c89b3a (5c89b3ae7a0ccbe8b09b0d2135aca193075eed88) plus humanizer skill
- After: pi-plain-voice at WORKTREE (7a974d63cb806e3267fe98a033687cee75df628a)
- Humanizer: https://github.com/blader/humanizer at 38b8890
- Rewrite model: opencode-go/deepseek-v4.1-flash (thinking low), 6 repeats per draft
- Judge model: opencode-go/beam-contributor (thinking low)

- Second before (A/A): same files as before, fresh model runs under a separate cache prefix.
- Pass rule: quality measures (facts kept, facts added, gate hits, gate non-PASS, pairwise) use a paired two-sided sign test over draft x repeat; a measure fails only when after loses more pairs than it wins with p < 0.05 (pairwise also needs after's win rate below the A/A win rate). Speed and cost pass within 10 percent or the A/A gap, whichever is wider. Each reason below prints its better/worse/tie counts and p value.

## Measures

| Measure | Before | Second before | After | A/A gap |
| --- | --- | --- | --- | --- |
| Gate non-PASS rewrites | 0 | 2 | 2 | 2 |
| Gate hits | 0 | 4 | 2 | 4 |
| Facts kept | 507/516 | 513/516 | 504/516 | 6 |
| Unsupported facts added | 117 | 116 | 129 | 1 |
| Pairwise wins/losses/ties (after vs before) | | | 36/36/0 | |
| Pairwise wins/losses/ties (second before vs before) | | 34/38/0 | | |
| Median seconds per rewrite | 12.6 | 13.2 | 13.3 | 0.6 |
| Mean total tokens per rewrite | 14602 | 15512 | 13070 | 910 |
| Rewrite errors | 0 | 0 | 0 | |
| Facts-judge errors | 0 | 0 | 0 | |
| Pairwise-judge errors (after / second before) | 0 | 0 | 0 | |

## Skill reads

Counts of rewrites where the model opened each skill file with the read tool. A setup that never reads its skill did not test the skill, so the verdict refuses.

| Setup | SKILL.md | ai-patterns.md | Humanizer SKILL.md | Tool calls |
| --- | --- | --- | --- | --- |
| before | 72/72 | 0/72 | 72/72 | 155 |
| second before | 72/72 | 0/72 | 72/72 | 160 |
| after | 72/72 | 72/72 | 0/72 | 149 |

## PASS

- facts kept: after better 2 worse 3 ties 67 p=1 vs before (totals after 504/516 before 507/516)
- facts added: after better 15 worse 24 ties 33 p=0.1996 vs before (totals after 129 before 117)
- gate hits: after better 0 worse 2 ties 70 p=0.5 vs before (totals after 2 before 0)
- gate non-PASS: after better 0 worse 2 ties 70 p=0.5 vs before (totals after 2 before 0)
- pairwise: after-vs-before wins 36 (losses 36 ties 0 p=1 rate 0.500) vs second-before-vs-before wins 34 (losses 38 ties 0 rate 0.472)
- speed: after median 13.3s vs before median 12.6s (A/A gap 0.6s, limit 13.9s)
- cost: after mean 13070 tokens vs before mean 14602 (A/A gap 910, limit 16062)

## Per-draft rows

| Draft | Setup | Gate non-PASS | Gate hits | Facts kept | Added | Median s | Mean tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| chat-deadline | before | 0 | 0 | 36/36 | 8 | 8.0 | 12920 |
| chat-deadline | baseline | 0 | 0 | 36/36 | 2 | 10.1 | 14784 |
| chat-deadline | after | 0 | 0 | 36/36 | 3 | 7.6 | 12197 |
| chat-outage | before | 0 | 0 | 42/42 | 3 | 6.5 | 12843 |
| chat-outage | baseline | 0 | 0 | 42/42 | 3 | 8.6 | 12924 |
| chat-outage | after | 0 | 0 | 42/42 | 3 | 12.6 | 13840 |
| chat-review | before | 0 | 0 | 48/48 | 7 | 17.6 | 13036 |
| chat-review | baseline | 0 | 0 | 48/48 | 6 | 13.8 | 14813 |
| chat-review | after | 0 | 0 | 48/48 | 9 | 14.5 | 12317 |
| commit-cache-key | before | 0 | 0 | 36/36 | 13 | 11.5 | 14826 |
| commit-cache-key | baseline | 1 | 3 | 36/36 | 12 | 14.9 | 12982 |
| commit-cache-key | after | 0 | 0 | 36/36 | 18 | 13.9 | 14015 |
| commit-retry-backoff | before | 0 | 0 | 39/48 | 4 | 14.2 | 13054 |
| commit-retry-backoff | baseline | 0 | 0 | 45/48 | 9 | 13.3 | 13037 |
| commit-retry-backoff | after | 1 | 1 | 45/48 | 8 | 15.9 | 12367 |
| commit-timezone | before | 0 | 0 | 42/42 | 18 | 11.2 | 12993 |
| commit-timezone | baseline | 0 | 0 | 42/42 | 12 | 19.2 | 16697 |
| commit-timezone | after | 0 | 0 | 42/42 | 17 | 10.8 | 14173 |
| docs-api-errors | before | 0 | 0 | 36/36 | 13 | 16.5 | 14853 |
| docs-api-errors | baseline | 0 | 0 | 36/36 | 18 | 14.4 | 14875 |
| docs-api-errors | after | 0 | 0 | 36/36 | 15 | 17.3 | 12331 |
| docs-backup | before | 0 | 0 | 48/48 | 12 | 16.1 | 20626 |
| docs-backup | baseline | 0 | 0 | 48/48 | 11 | 13.6 | 14958 |
| docs-backup | after | 0 | 0 | 48/48 | 10 | 13.7 | 12361 |
| docs-onboarding | before | 0 | 0 | 54/54 | 3 | 10.2 | 13115 |
| docs-onboarding | baseline | 0 | 0 | 54/54 | 3 | 19.4 | 24262 |
| docs-onboarding | after | 0 | 0 | 45/54 | 8 | 12.9 | 12351 |
| pr-dark-mode | before | 0 | 0 | 36/36 | 15 | 10.4 | 18627 |
| pr-dark-mode | baseline | 0 | 0 | 36/36 | 19 | 9.9 | 12999 |
| pr-dark-mode | after | 0 | 0 | 36/36 | 13 | 15.6 | 15991 |
| pr-export-csv | before | 0 | 0 | 36/36 | 15 | 13.9 | 15171 |
| pr-export-csv | baseline | 1 | 1 | 36/36 | 15 | 17.1 | 18761 |
| pr-export-csv | after | 1 | 1 | 36/36 | 17 | 12.9 | 12525 |
| pr-rate-limiter | before | 0 | 0 | 54/54 | 6 | 12.3 | 13154 |
| pr-rate-limiter | baseline | 0 | 0 | 54/54 | 6 | 12.0 | 15050 |
| pr-rate-limiter | after | 0 | 0 | 54/54 | 8 | 12.8 | 12370 |

Raw outputs: the JSON file beside this report.

## Notes

- Gate findings are deterministic: the same working-tree hygiene gate scores all setups, so the hit gap is a property of the outputs, not the judge.
- Facts-kept, facts-added, gate, and pairwise use a paired two-sided sign test over draft x repeat (ties excluded); p < 0.05 against after fails that measure. Pairwise also needs after's win rate below the A/A win rate. Speed and cost allow 10 percent or the A/A gap, whichever is wider.
- Rewrite tasks alternate setups per draft so a slow or fast API spell falls on all sides evenly.
