# Copy-Driven Review Rotation Implementation Plan

**Goal:** Replace scan-driven candidate rotation with a store-level least-recently-used queue that
advances only after a reported copy.

**Architecture:** Persist immutable, store-scoped copy events and derive each eligible review's
latest queue position at visit creation. Use `reviews.created_at` for stable never-used inventory
order and a unique `(visit_id, review_id)` constraint for retry idempotency.

**Tech stack:** Python 3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, SQLite, pytest.

## Scope and decisions

- Selling points continue to filter candidates but do not partition queue state.
- Global fallback reviews have independent usage positions for each store.
- Scans never advance the queue; successful copy API transactions do.
- Repeating one visit/review pair is idempotent; copying two candidates consumes both.
- All reviews start unused after deployment; historical visits are not backfilled.
- New reviews follow existing unused inventory and precede already-used reviews.
- `qrcodes.visit_count` remains in the schema but is no longer read or incremented.
- Offline persistence for clipboard-success/API-failure cases is out of scope.

## Change map

- `src/commentmate/db/models.py`: add `Review.created_at` and the `ReviewCopyEvent` ORM model,
  constraints, relationships-by-ID, and indexes required by queue queries.
- `migrations/versions/20260718_01_copy_driven_review_rotation.py`: add and backfill
  `reviews.created_at`, create `review_copy_events`, and provide a reversible downgrade compatible
  with PostgreSQL and SQLite.
- `src/commentmate/services/mvp0_store.py`: order an eligible pool by unused inventory then latest
  store copy event; stop visit-count rotation; record copy events transactionally while preserving
  the existing visit/API payload.
- `tests/test_mvp0_api.py`: replace scan-rotation expectations and cover store-wide ordering,
  fallback isolation, retry idempotency, multiple candidates per visit, full-cycle reuse, newly
  published reviews, and API/statistics compatibility.
- `tests/test_review_rotation.py`: focused service/database tests for deterministic queue ordering
  and concurrent event preservation, kept separate from end-to-end route coverage.
- `tests/materials/test_models.py`: assert the new ORM fields, foreign keys, and uniqueness metadata.
- `tests/materials/test_migrations.py`: extend migration assertions for the new column, table,
  uniqueness rule, indexes, upgrade, and downgrade.

## Execution sequence

1. Add failing migration/model tests for `created_at` and `review_copy_events`; run the focused tests
   and confirm they fail against the current schema.
2. Implement the ORM model and Alembic migration, including deterministic backfill behavior; rerun
   the focused migration/model tests.
3. Replace the existing consecutive-scan test with a failing no-copy stability test, then add
   failing API tests for copy-driven movement, shared selling-point state, and fallback isolation.
4. Implement candidate ordering from latest store copy events and remove `visit_count` mutation;
   rerun the focused API tests.
5. Add failing tests for same-pair retries and A-then-B copies; implement conflict-safe event
   insertion and visit metadata updates in one transaction.
6. Add full-cycle, incremental-review, and concurrent-copy tests; make only the minimal query/index
   adjustments needed for deterministic results on PostgreSQL and SQLite.
7. Run the complete backend suite and static checks, inspect the migration SQL/upgrade-downgrade
   behavior, and verify no frontend API contract changed.

## Acceptance and verification

- `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_mvp0_api.py tests/test_review_rotation.py -q`
  passes all queue and API behavior tests.
- `PATH="$PWD/.venv/bin:$PATH" pytest tests/materials/test_migrations.py -q` passes migration
  upgrade/downgrade checks.
- `PATH="$PWD/.venv/bin:$PATH" make lint` passes Ruff and strict mypy.
- `PATH="$PWD/.venv/bin:$PATH" make test` passes the full backend suite.
- `git diff --check` reports no whitespace errors.
- A manual database inspection confirms duplicate `(visit_id, review_id)` submissions create one
  event, while concurrent different reviews create distinct monotonically ordered events.
