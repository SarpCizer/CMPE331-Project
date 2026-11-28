# Test skip investigation

Refs #16 #67 #105. Investigation used the actual JUnit case identities and skip
messages, rather than treating every skip as unexecuted product behavior.

- The previous configured PostgreSQL CI run skipped three **PostgreSQL
  parameterizations of a SQLite-specific first-write locking test**. Its three
  applicable SQLite cases already passed in the same CI run. The fixture is now
  explicitly parameterized to SQLite for that test only; existing/empty/cleared
  slot interleavings remain collected. PostgreSQL row-locking tests remain in
  the suite. No applicable behavior or assertion was removed or bypassed.
- A local run without TEST_DATABASE_URL skips PostgreSQL fixtures because no
  disposable PostgreSQL service is available locally. The final report must
  match every one of these exact case identities to a passing configured CI
  execution of the same source, not simply point to an aggregate green badge.
- The local source-archive symlink regression needs a Windows privilege not
  available on this host. Linux CI runs the actual symlink test. That local
  skip must remain disclosed; it is never relabelled as a local pass.

`scripts/tests/audit_skips.py` fails the configured full backend CI if any
applicable case is skipped or failed. Its paired mode checks each local
PostgreSQL skip against its passing CI identity. Output includes source SHA,
exact reasons and uncovered counts; duplicate identities cannot inflate proof.
Five independent policy regressions exercise skipped/failed CI, mismatched
variants, unexplained skips and duplicate identities. The audit does not run
duplicate tests, weaken assertions, change billing or use production databases.
