# Independent PR105 preparation review

Ayşe's [current-head review](https://github.com/SarpCizer/CMPE331-Project/pull/105#pullrequestreview-6099969089)
on `31f3b4a71ffd84b6d7330ee09a18e19e5ad2960b` supplied three real validation
reproductions: a leading word before preheat bypassed setup filtering, a grill
equipment mention counted as cooking, and accented sauté was not recognized.
No real inference or production records were used for these observations.

Sarp added the reviewed examples, equipment and actual-action controls, NFC and
decomposed accent forms, and an omission-scope regression. Both strict validation
and curation are exercised. Before implementation, the 33 new executions yielded
**21 failures / 12 passes in 0.65 seconds** against the preceding implementation.
The tests are retained separately in `09a8350`; original RED JUnit is retained
for the accepted-source evidence bundle. The earlier report's 31f3b4a counts
remain historical until fresh evidence is collected; they are not this fix's results.

Matching now folds accents without rewriting stored instructions or quantities.
Equipment nouns and setup actions do not satisfy a raw protein cooking check;
actual grill/microwave commands and an action after preheating still work. The
same normalized text splits accented new imperatives so a previous omission
cannot hide a genuinely required, unlisted oil ingredient.

The preparation, candidate-curation and prior live-output regression files pass
**95 tests in 3.31 seconds** after the fix. M37/M38/M39 exercise loss of the
preheat, equipment and accent safeguards. The selected campaign now contains
39 mutations; its actual current-source result and full local/CI counts must be
reported only after they run. These remain bounded English content checks,
not universal recipe, nutrition, allergy or food-safety certification.

This implements Ayşe's requested changes; it is not her approval of a later
commit. Independent current-head re-review remains required. Refs #16 #67 #105.
