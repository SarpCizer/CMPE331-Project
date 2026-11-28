# PR105 review regressions

Under Sarp's explicit finalization instruction, new whole-recipe regressions
were run before changing implementation `9a2aa54bb1a8b2250114586094c427d2329df3cf`.
The selected cases produced **8 failures / 5 passes in 0.58 seconds**: six
explicit seasoning omissions were wrongly discarded, and generic baking after
placing only one ingredient was credited to a different raw protein in two
cases. Required unlisted seasoning and a shared named-protein baking control
already passed. The actual RED JUnit is retained with the final evidence bundle.

The correction must preserve complete recipes and original instructions,
continue rejecting required undosed seasoning, and attach generic actions to
the named preparation context. This is bounded English validation, not a
universal recipe, nutrition or food-safety certification. Refs #16 #67 #105.

After the correction, the preparation, curation and prior live-output suites
report **58 passed in 3.43 seconds**. Original recipe ingredients and measured
amounts are preserved. Explicit omissions remain in the instructions; actual
undosed seasoning still fails. Generic heating follows the named food context,
and a shared chicken/fish dish still accepts a shared cooking step.

A final contraction check against `2d27d32` produced **2 failures / 2 passes
in 0.36 seconds**, retained in a separate test-first commit: "Don't add salt"
and "Salt isn't needed" failed, while their genuine-required-ingredient
controls passed. The narrow omission handling now preserves those contractions
without accepting "Don't forget to add salt" or "Salt isn't optional". All
35 preparation cases pass after this correction; the final full-suite and CI
counts retain their own immutable source identities.
