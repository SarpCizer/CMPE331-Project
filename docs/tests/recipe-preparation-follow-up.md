# Recipe preparation follow-up

Actual released source6ba6abc passed all nine main checks and returned normal18
recipes in18.44s and Quick19 in17.78s, with all eligible pantry names, persisted
details, denied anonymous access and unchanged stock/preferences. Manual review
still failed: missing mandatory salt, fish never heated, and short oven/grill
potatoes with no cutting or precooking. HTTP200 alone is not content correctness.
The sanitized exact samples are retained in backend/tests/fixtures/.

The new regressions first produced13 failures and5 passes against6ba6abc,
retained in77e9675766143deb0f4f392a83b8ab60299b568a. The fix withholds incomplete
content candidates while retaining all complete choices atomically; it never
invents a dose or adds a missing cooking step. Hard schema/measurement/allergen
failures remain whole-request failures. Requested weekly dishes remain strict.

Bounded English checks now cover salt/pepper and an actual heating instruction
for each known raw poultry/fish ingredient. Preheating an empty appliance or a
thermometer note alone is not heating food. Explicit cooked/canned ingredients
are distinguished; valid generic cooking steps remain accepted. Thermometer
notes are not duplicated. A conservative under20-minute potato review bound
requires actual cutting/precooking/microwave preparation for oven/grill dishes;
this is not a universal cooking-time or food-safety threshold. Word aliases
only detect preparation; ingredient names and quantities are not changed.
FDA temperature guidance remains separately linked in quality.py.

Provider guidance reinforces measured seasoning, explicit protein cooking and
real preparation time. Full pantry/amounts/restrictions, unrestricted useful
recipe count, token budgets, free model/plan and transport resilience are kept.
No rule certifies arbitrary language, nutrition or every future inference.

Initial focused validation:45 passes. Full SQLite/PostgreSQL CI,34 selected
mutants, independent exact-head review, main CI, automatic deployment and fresh
manual live-content review remain required before final readiness or final PDF.
Historical failed manual observations are retained, never relabelled as passed.
Refs #16 #40 #67 #104.
