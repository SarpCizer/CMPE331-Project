# Observed recipe completeness: production capture and regression-first fixes

Refs #105 and #16; US-07/08, ingredient/step consistency and unchanged stock.

The actual normal-generation response on deployed main
`94e98abf630a0b8fc3c775222f01eeb0d95d2c15` contained 17 recipes. Reviewing their
ingredient amounts and preparation found seven inconsistent candidates: raw
rice assumed already cooked, an unlisted chive in a title, two egg bakes with
chopped vegetables never incorporated, and three listed cooking oils never used.
The captured DTO fixture removes generated IDs only. It retains the other ten
recipes' actual titles, quantities and instructions, including existing notes.

These are bounded English checks for observed defects, not arbitrary ingredient
NLP or a food-safety certificate. Affected candidates are withheld through the
existing curation path; no missing dose, ingredient or cooking step is invented.
Every usable choice is preserved. Provider guidance asks for consistent titles,
explicit raw-rice cooking, egg-bake assembly and use of measured cooking fat.

The first HTTP502 has a separate diagnosis: Berfin's Render log, forwarded by
Sarp, contains `00:20:08.886 Recipe validation rejected field=steps code=string_too_short`
on 29 November 2026 Europe/Istanbul; no other matching entry was reported in
00:19–00:21. The agent did not directly access those logs. The current Nonblank
schema strips whitespace and requires at least one character, so the error is
consistent with an empty/whitespace-only step; its index and raw text are unknown.
This is an expected malformed-batch rejection. Three added real-route cases
exercise empty, spaces and newline/tab steps after existing recipe/history,
favorite and shopping data have been saved. They require 502, no partial new
recipe, unchanged existing collections and the fixed sanitized diagnostic. This
already-working rejection is not presented as a new failing-first correction.
[Forwarded sanitized log](observed-completeness/render-rejection-log.json) and
[three passing atomicity cases](observed-completeness/blank-step-green.xml) are retained.

The log follow-up also found a request-contract gap: Cloudflare's full and
compact schemas allowed an empty steps array or blank step strings although
the server rejects them. Test commit `69053ec` recorded **3 failures**, 0.55s,
on preceding `990f138` across normal, parallel and requested-weekly requests.
The Cloudflare-only schemas now request at least one step matching `\S`.
The OpenAI response schema and the public DTO remain unchanged. The request
schema and existing provider/atomicity regressions then recorded **67 passes**,
5.88s. M44/M45 remove each new constraint separately; the configured campaign
now contains 45 selected mutants. No extra retry or provider call was introduced.
[Schema RED](observed-completeness/schema-red.xml) and
[focused GREEN](observed-completeness/schema-green.xml) are retained.

[Cloudflare's JSON Mode documentation](https://developers.cloudflare.com/workers-ai/features/json-mode/)
supports the configured model and JSON-schema requests, while explicitly noting
that model compliance cannot be guaranteed. Actual accepted-source live testing
is still required. Noncompliant output must continue to fail closed before any
recipe persistence; these mock-transport assertions do not certify real model
compliance or eliminate future provider failures.

## Genuine history

- On preceding main, test commit `b0e04b1`: **13 failed, 22 passed**, 1.41s.
  The first classification incorrectly treated two additional unused-oil dishes
  as positive controls. The first implementation exposed that mistake rather
  than making those cases pass by weakening the guard. Its 11-failure output is
  retained separately.
- Corrected fixture/test commit `7aafb7d`: seven bad/ten usable actual dishes.
  Against preceding main's quality module, the two additional oil cases in both
  validation modes and a boiling-water counterexample produced **5 failed**,
  33 deselected, 0.54s. Existing equipment/action controls now explicitly brush
  their listed oil onto the fish; all original assertions and case identities
  are preserved. Brushing alone does not count as cooking.
- Fix `20bbe1f`: **119 focused passes**, 3.66s; full backend **811 passed,
  402 missing-PostgreSQL skips**, 111.92s. This is a preceding source measurement.
- New serving-side counterexamples on `20bbe1f`, committed as `73097ee`:
  **2 failed, 3 passed**, 0.88s. An explicit plural tomato side was wrongly rejected;
  “Serve the egg bake without tomato” incorrectly credited the noun “bake” as
  vegetable preparation. Both counterexamples were retained before correction.
- Fix `92a05ba`: **124 focused passes**, 3.46s; full backend **816 passed,
  402 missing-PostgreSQL skips**, 117.68s; **32 acceptance passes**, 55.90s;
  **43 selected mutants killed**, zero survived/invalid/timeouts. Raw files below
  retain this exact source. M40–M43 remove the new safeguards individually.
- The final code extracts these four rules into named functions for readability;
  current-head CI and subsequent local validation are separate from the above
  source-pinned measurements. No applicable PostgreSQL case is removed or
  claimed locally executed. The final CI must execute all applicable cases.

## Independent review corrections

Berfin independently reviewed `f30d5dd`, requested changes, and supplied two
rice counterexamples: an explicitly omitted cooked-rice phrase wrongly blocked
later real cooking, while separately boiling water after rinsing rice wrongly
credited rice cooking. Her
[omission finding](https://github.com/SarpCizer/CMPE331-Project/pull/109#discussion_r4729055887)
and [separate-water finding](https://github.com/SarpCizer/CMPE331-Project/pull/109#discussion_r4729055890)
remain review evidence rather than an approval.

Main's independently approved mobile correction was already merged by Berfin at
`8f1ae5c`. This branch incorporated that main normally as `9aff1c2`, with no
conflict, before the new regressions. Test commit `61892e0` produced **8 failures,
8 passes**, 0.57s, across both validation modes. Four existing/new real cooking
and pronoun-continuation controls stayed valid. The correction checks actual
use/omission before assuming cooked rice, and ends rice focus when explicitly
separate water or equipment becomes the object. A real “boil it” continuation
and adding it to boiling water remain usable. It invents no cooking step.

The focused preparation/completeness/serving/provider-schema/curation run then
passed **146 cases**, 5.33s. [Review RED](observed-completeness/rice-review-red.xml)
and [focused GREEN](observed-completeness/rice-review-green.xml) retain the
original outcomes. M46/M47 remove the two review corrections; the configured
campaign contains 47 selected mutants. New-head CI, exact-head independent
re-review and actual production verification remain required. Review threads
are left for the independent reviewer to verify and resolve.

## Earlier retained raw results

- [Initial RED](observed-completeness/initial-red.xml)
- [Additional oil/water RED](observed-completeness/extra-red.xml)
- [First implementation's failed controls](observed-completeness/first-fix-failed.xml)
- [Serving-side RED](observed-completeness/side-red.xml)
- [92a05ba focused GREEN](observed-completeness/92a05ba-focused.xml)
- [92a05ba full backend](observed-completeness/92a05ba-backend.xml)
- [92a05ba acceptance](observed-completeness/92a05ba-acceptance.log)
- [92a05ba selected mutation campaign](observed-completeness/92a05ba-mutation.json)

Real-route tests verify usable recipes' exact persistence/detail retrieval and
unchanged stock. An all-unusable batch returns 502 before persistence and preserves
inventory, history, favorites, shopping and the owned recipe catalog. No live
model call, production mutation, provider setting, billing change, schema or
teammate port change was used to run these regressions. Codex assisted Sarp.
