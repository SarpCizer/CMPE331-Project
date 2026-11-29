# Safe Cloudflare HTTP 429 diagnostic regression

Base: `5b0e7e60e1892352a1849e6826e2dea34d39b7bd`.
Test-first commit: `347847270c26cbccab1199e04ce06de87fff7759`.

Before correction, all 11 new cases failed in 0.07s because the warning discarded the numeric upstream rejection code. The original local result SHA-256 is `166a39a13614f2200bf80c2d78985ba6d51f103e8d773e0e1e3121b56072d1b2`. Raw local machine metadata is not published.

After correction, the 11 diagnostic cases and 23 related existing Cloudflare host/parallel cases passed: **34 passed in 1.94s**. The retained local result SHA-256 is `deb924c7dc641319ed80481446387b1c0bc4a3ca524cd576f2e6cdccbd984ecd`.

The tests distinguish documented daily-allocation code 3036, capacity code 3040, other bounded integers, boolean/string/float/oversized values, malformed errors, missing codes, oversized bodies and HTML. Every 429 still uses one outbound call without an immediate retry. Logs must exclude message text, credentials, account identifiers and headers.

[Cloudflare's official error table](https://developers.cloudflare.com/workers-ai/platform/errors/) distinguishes daily allocation and model capacity despite both using HTTP429. Parsing is capped at 16KiB and only a bounded integer plus a fixed category can enter a warning. No raw payload is logged.

These are controlled-provider regression results, not successful live inference. This diagnostic change does not claim to fix the underlying external refusal. Actual provider verification remains required after legitimate review and automatic rollout. No recipe schema, prompt, model, response DTO, persistence, inventory deduction, billing or retry behavior is changed.

Prepared by Berfin Gökgöz with Codex assistance. No independent approval is implied.
