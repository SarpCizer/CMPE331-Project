# Optional Free Groq recipe provider

Refs #16 and #40. The product owner explicitly authorized an alternative free
model/provider and sending ingredient names/amounts, requested dishes/servings
and dietary/allergen preferences to Groq. Account email, password, JWT and owner
ID are not part of the provider input. Codex assisted Berfin.

## Problem and behavior

The accepted Cloudflare diagnostic change does not repair an upstream allocation
gate. This opt-in adapter offers an independent provider configuration; it never
rotates accounts or automatically retries another provider to evade limits.
`RECIPE_PROVIDER=groq` requires `GROQ_API_KEY` on the server and calls only the
official HTTPS chat-completions endpoint with `openai/gpt-oss-120b`.

One bounded request receives the full pantry, known quantities and current
preferences. Normal and Quick & Easy keep the existing instructions without a
fixed recipe-count target. Requested weekly dishes retain their own portion
count. Complete responses use a strict JSON schema; incomplete/refused/malformed
responses fail safely. The existing amount, allergen, mood, cooking-quality,
ownership and atomic persistence checks remain authoritative. No migrations or
inventory/shopping/collection changes are introduced. Viewing or generating
recipes never consumes ingredients.

There is no automatic cross-provider fallback, paid tier, model/account rotation,
immediate 429 retry, or background inference. Selecting an unconfigured Groq
provider fails safely even when an OpenAI credential exists.

## Verification and boundaries

- Genuine regression-first commit: `751586bc08f39a16e5f3576e2203b35d7a909633`.
  Against preceding main `36eb8a04e60c1e94f1be45282e38f5513367f286`,
  11 regression scenarios failed and the missing-key scenario passed in 1.87s.
  During implementation the missing-key test fixture was corrected to construct
  the application after deleting the environment key; later tests add weekly
  portions, malformed envelopes and preservation of a nine-recipe batch.
- Final focused local execution: 47 passed in 4.37s, including 19 Groq cases and
  relevant existing Cloudflare/nonblank-step/diagnostic regressions. Provider
  responses are synthetic MockTransport data, not evidence of actual inference.
- No unrelated full test rerun was used to imply a real production repair.
- Real Groq Free account activation, actual Normal/Quick recipe generation,
  manual review of returned recipes, peer review, CI, protected merge and
  automatic Render rollout remain release checks. A passing controlled test
  alone must never be reported as restored live generation.

## Free limits and data handling

Groq currently documents GPT-OSS 120B Free limits of 30 RPM, 1,000 RPD,
8,000 TPM and 200,000 TPD, with actual limits available in the account console.
These are external limits, not unlimited availability. Stay on Free and do not
add a payment method or upgrade. The existing application timeout still applies.

Groq does not retain inference content by default, except limited reliability/
abuse cases; Zero Data Retention is available to all customers. Review and enable
that setting in the account before production activation. Never place the key in
chat, source, logs, local reports, browser frontend code or a public artifact.

Sources checked 29 November 2026:
[Free limits](https://console.groq.com/docs/rate-limits),
[strict structured outputs](https://console.groq.com/docs/structured-outputs),
[GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b),
[data controls](https://console.groq.com/docs/your-data),
[billing](https://console.groq.com/docs/billing-faqs).
