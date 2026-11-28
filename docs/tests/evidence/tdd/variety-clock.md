# Deterministic recent-ingredient regression

The full local run at `66e1ffe397adcead08656450635e353d7e4fecfc` recorded
739 passes, 402 explicitly missing-PostgreSQL skips and one failure. The OpenAI
full-pantry case still received all 14 entries in exactly the API's order, but
its assertion that fish must be the final entry failed (chicken was last).
The raw failing JUnit is retained with final evidence.

Inventory ordering uses addition time followed by an immutable ID. A test that
requires strictly sequential addition times must not rely on real clock
resolution or scheduling; an equal timestamp permits the ID tie-breaker.
The fixture now accepts the app's existing injected clock, and this case
advances it by one millisecond per call. Every original assertion remains:
all 14 names, exact API/provider ordering, fish last, actual quantity/unit,
saved preferences/exclusions, no stock changes and persisted details.
No production clock, ordering, schema or provider behavior changed.

This is an observed test-isolation failure, not evidence that the provider
omitted an ingredient. Refs #16 #67 #105.
