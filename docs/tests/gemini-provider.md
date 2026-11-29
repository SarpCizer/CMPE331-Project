# Optional Gemini Free recipe provider

Refs #16 and #40. Codex assisted Berfin with this implementation and validation.
The product owner explicitly authorized the alternative Free provider and the
limited food-data transfer after reviewing Google's unpaid-service data policy.

## Behavior and data boundaries

`RECIPE_PROVIDER=gemini` requires the server-only `GEMINI_API_KEY` and uses
`gemini-3.5-flash-lite` at the official Google HTTPS generateContent endpoint.
There is no automatic provider/account rotation, paid fallback or billing change.
Missing credentials fail safely even when other provider keys exist.

Each request includes the entire pantry, known quantities, requested dish and
servings when applicable, and current food constraints. Dietary choices and
excluded ingredient names are sent as `foodPreferences` and
`excludedIngredients`, without an account identity or medical label. The DTO
contains no email, password, owner ID, JWT or medical-notes field. This is field
minimization, not a claim that arbitrary personal text entered into food fields
can be automatically anonymized: only food preferences and ingredient names
belong in those fields. Google's Free service may use submitted content for
product improvement; do not submit personal or medical narratives.

Normal discovery has no fixed recipe-count target or result slicing. Quick &
Easy retains the 20-minute limit; requested weekly dishes retain their individual
portion count. The JSON schema requires complete measured ingredients and
nonblank preparation steps. The existing service still performs semantic recipe,
allergen, amount, time, ownership and atomic-save validation before persistence.
Incomplete, blocked or malformed output is rejected. Thought parts are never
returned as recipe instructions. No database migration or stock mutation occurs.

One full-pantry call replaces complementary parallel calls for this provider.
A transient transport/500/502/503/504 failure gets at most one retry after 0.5s.
Each call has a 12s timeout within the existing 28s service deadline. Permission,
authentication and quota errors are not immediately retried. Logs never include
keys, headers, response bodies or raw upstream messages.

## Genuine regression-first evidence

Test-only commit `d2e206e2a0138fef9858ae0e8236dc56e2ca9d73` records the regression
before production implementation. Against preceding main
`36eb8a04e60c1e94f1be45282e38f5513367f286`, 19 cases failed and the missing-key
guard passed in 2.67s. Final focused local execution: **48 passed in 5.50s**,
including 20 Gemini host/wire scenarios and 28 relevant existing provider cases.
Those transports are controlled, separate from the actual API checks below.
Unrelated previously passing full suites were not repeated locally.

## Actual Free API checks before deployment

Real provider access was established before application changes. The isolated
synthetic access call returned HTTP200, finishReason STOP, a complete smoothie
JSON object in 1.241s. An earlier actual HTTP503/UNAVAILABLE is retained as a
failure, not relabelled a pass. No paid service was enabled.

The new adapter was then exercised against real Gemini using a synthetic
14-item measured pantry and the existing server recipe validator:

| Mode | Actual response | Validated recipes | Elapsed | Constraints |
| --- | --- | --- | --- | --- |
| Normal | One HTTP200 | 4 | 3.293s | Full pantry, known quantities, no fixed count |
| Quick & Easy | One HTTP200 | 3 | 8.747s | Fish/peanut excluded; all accepted recipes <=20min |
| Requested weekly dish | One HTTP200 | 1 | 5.053s | Tomato pasta, exactly four portions |

Adapter SHA256 for both checks:
`9e9d1e6f23f0effa6d514cd5c9905766db5d1d2d375f754f7777f65bc63c4cbc`.
Codex reviewed all seven accepted outputs for measured ingredients, complete
preparation, raw-rice preparation/time, poultry/fish thermometer instructions,
pantry compatibility and the Quick exclusions/time constraint. No blocking
finding was identified in this bounded review; nutrition/time remain estimates.
The observed counts are not an exhaustive enumeration of every possible dish.

After these checks, response-envelope decoding was split into a small helper
for maintainability. The outbound model, prompt, schema and request code are
unchanged; the affected 20 Gemini cases were rerun on that refactor. The
pre-deployment measurements keep their original file hash rather than being
relabelled as a measurement of later source.

These are real-provider **pre-deployment** checks without database writes, not
proof that the Render site uses the new provider. Required CI, independent peer
approval, normal protected-main merge, secure credential activation, automatic
Render deployment and actual Normal/Quick UI checks remain release gates.
Update the final PDF only after actual live success is recorded.

Sources checked 29 November 2026:
[Free pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite),
[model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite),
[GenerateContent contract](https://aistudio.google.com/api-reference/generate-content),
[structured output](https://aistudio.google.com/docs/structured-output),
[data terms](https://aistudio.google.com/docs/terms#data-use-unpaid).
