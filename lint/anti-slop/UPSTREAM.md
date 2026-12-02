# Vendored anti-slop rules

Source: [dmmulroy/anti-slop](https://github.com/dmmulroy/anti-slop), MIT License, copyright Dillon Mulroy. Commit `63dbb09f73438e550a6991dc6d778f979ffbf183` (2026-11-20, "docs: recommend cloudflare/oxlint-config over anti-slop"). The files come from that commit's `src/`, copied unchanged except `index.ts`.

anti-slop has no npm package. The `LICENSE` in this folder is anti-slop's, and `vendor/eslint-stylistic/LICENSE` is ESLint Stylistic's MIT notice for the padding-line rule. Keep both with every copy.

## Why only six rules are vendored

Cloudflare's preset, `@cloudflare/oxlint-config` 0.2.0, already enables twelve of anti-slop's generic rules. Its rules come from `@nkzw/oxlint-config` 4.1.0, whose `quality/` plugin is adapted from anti-slop at an older commit (`13909c9e`). The preset enables `oxc/no-accumulating-spread` natively. Vendoring those again would give two rules firing for one problem. The five Effect rules are not vendored: this project does not use Effect, and anti-slop's README says to register them only where Effect is used.

## Status of each anti-slop rule

| anti-slop rule | Status | Preset rule or reason |
| --- | --- | --- |
| `oxc/no-accumulating-spread` | Covered by preset | `oxc/no-accumulating-spread` (native Oxlint rule) |
| `no-array-filter-map` | Covered by preset | `quality/no-array-filter-map` |
| `no-reduce-accumulator-copy` | Covered by preset | `quality/no-reduce-accumulator-copy` |
| `no-chained-type-assertions` | Covered by preset | `quality/no-chained-type-assertions` |
| `no-conditional-empty-object-spread` | Covered by preset | `quality/no-conditional-empty-object-spread` |
| `no-known-value-widening` | Covered by preset | `quality/no-known-value-widening` |
| `no-object-parameters` | Covered by preset | `quality/no-object-parameters` |
| `no-reflect-apply` | Covered by preset | `quality/no-reflect-apply` |
| `no-reflect-get` | Covered by preset | `quality/no-reflect-get` |
| `no-unknown-returns` | Covered by preset | `quality/no-unknown-returns` |
| `no-unknown-type-aliases` | Covered by preset | `quality/no-unknown-type-aliases` |
| `no-unsafe-dictionary-type` | Covered by preset | `quality/no-unsafe-dictionary-type` |
| `no-widen-then-assert` | Covered by preset | `quality/no-widen-then-assert` |
| `no-module-mocking` | Vendored | No preset rule bans Vitest or Jest module mocks |
| `no-runtime-typeof` | Vendored | `unicorn/no-typeof-undefined` only flags `typeof x === "undefined"`; it does not require boundary parsing |
| `no-shape-in-symbol-names` | Vendored | No preset rule |
| `no-unknown-parameters` | Vendored | `quality/no-unknown-returns` and `quality/no-unknown-type-aliases` cover returns and aliases, not parameters |
| `require-readable-spacing` | Vendored | No preset padding rule |
| `require-safety-comment-for-type-assertion` | Vendored | `typescript/no-unsafe-type-assertion` checks the type, not for a `SAFETY:` justification comment |
| `no-manual-effect-error-tag`, `no-manual-tag-comparison`, `no-manual-tagged-construction`, `no-service-constructor-imports`, `prefer-effect-match` | Not vendored | Effect rules; this project does not use Effect |

## Vendored files

- `index.ts`: registers the six vendored rules. Upstream's `src/index.ts` registers eighteen; this copy drops the twelve the preset covers.
- `rules/`: the six rules, from `src/rules/`.
- `shared/scope.ts`, `shared/function-parameters.ts`: helpers that those rules import.
- `vendor/eslint-stylistic/`: the padding-line engine behind `require-readable-spacing`, from `src/vendor/eslint-stylistic/`. Its own `UPSTREAM.md` and `LICENSE` came with it.

Upstream's test files are not copied. Their RuleTester suites need `tsx` and the upstream test runner; this project verifies the rules through `npm run lint`.

## Updating

Fetch an explicit upstream revision, compare each file against this record, and re-copy only the files listed above. Update the commit hash and the table in this file together.
