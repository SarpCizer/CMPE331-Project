# Mobile wheel overflow: genuine regression-first correction

Task: final production verification for #105; NFR-05 responsive usability; #16.

On deployed main `94e98abf630a0b8fc3c775222f01eeb0d95d2c15`, a real 17-recipe
generation succeeded, but the following 360px browser check failed. The generated
batch was retained separately from the earlier HTTP502 attempt; neither attempt
is recorded as a completed production verification.

The failure was reproduced on an isolated SQLite app with a controlled 17-card
display batch. Each of the 17 random selections is selected deterministically in
the test, at 360, 768 and 1440px. No external AI provider is called by this test.

- Preceding application source: `94e98abf630a0b8fc3c775222f01eeb0d95d2c15`.
- Separate failing-test commit: `5559b75`.
- RED: **1 failed, 2 passed**, 6.1 seconds. At wheel position3, the document was
  362px wide in a 360px viewport. The other two viewport cases passed.
- Cause: the rotated square bounding box of the circular wheel escaped its
  fixed-size container at intermediate angles, despite the circular background.
- Fix: clip overflow inside the existing decorative 260px wheel container. The
  title, recipe list and actionable controls are outside this clipping area.
- Focused GREEN: **8 passed**, 12.7 seconds: all three new responsive cases,
  three existing wheel cases and two existing incomplete-response cases.
- Complete local browser suite: **60 passed, zero skipped**, 1.8 minutes,
  using the isolated SQLite app and Microsoft Edge. Raw results are retained in
  [mobile-wheel-browser-junit.xml](mobile-wheel-browser-junit.xml); the focused
  run is [mobile-wheel-green.xml](mobile-wheel-green.xml).

The regression checks all 17 selected titles and the horizontal bounds of each
selected-recipe button, in addition to total page width. Existing tests separately
exercise detail opening, stock preservation, wheel membership and axe audits.
This is local fixture-backed layout evidence. Protected-main approval, CI and
the subsequent actual production check must be reported separately.
