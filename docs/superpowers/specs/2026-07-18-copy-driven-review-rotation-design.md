# Copy-Driven Review Rotation Design

## Goal and boundary

Change customer review rotation so only a successfully reported copy consumes a review. Creating
visits without copying must not change later candidate order. Once copied, a review moves to the
end of that store's usage queue regardless of which QR code or selling-point combination exposed
it.

The queue is isolated by store, including for global fallback reviews. Selling points continue to
determine which reviews are eligible for a visit, but they do not define separate queues. When all
eligible reviews have been copied, the least recently copied reviews become eligible first again.

This change does not alter selling-point matching, add offline copy-event reporting, or reconstruct
queue state from historical visits. The existing `qrcodes.visit_count` column remains for schema
compatibility but is no longer read or incremented for candidate rotation.

## Queue model

The queue is represented by immutable copy events rather than a stored array of review IDs. Add a
`review_copy_events` table with:

- an auto-incrementing integer primary key used as the consumption position;
- `store_id`, `review_id`, and `visit_id` foreign keys;
- `copied_at` with a database default timestamp;
- a unique constraint on `(visit_id, review_id)`;
- an index supporting lookup of the latest event by `(store_id, review_id, id)`.

Add `reviews.created_at` with a database default timestamp. Existing reviews receive the migration
timestamp and use `reviews.id` as a deterministic tie-breaker. Reviews added later therefore join
the end of the never-used section without jumping ahead of existing never-used inventory.

For a store, each eligible review is ordered as follows:

1. Reviews with no copy event for that store, by `(reviews.created_at, reviews.id)`.
2. Reviews with copy events for that store, by their latest event ID from oldest to newest.

Inserting a new event gives the copied review the newest position and moves it to the end. A global
fallback review still receives an event with the current store ID, so copying it for one store does
not affect another store.

After 200 of 1,000 reviews have been copied, adding 100 reviews produces this logical order: the
original 800 never-used reviews, the 100 newly added reviews, then the 200 used reviews. After all
reviews have been used, copying the head review moves it to the tail and rotation continues.

## Visit creation

`Mvp0Store.create_visit()` retains the existing eligibility and fallback rules. It builds the
candidate pool, projects the store-level queue order onto that pool, and returns the first three
candidates. Creating the visit persists only its candidate IDs and does not mutate queue state.

Consequently, repeated visits with no copy return the same leading candidates. If a visit displays
A, B, and C and A is copied, the next visit starts with B and C followed by the next eligible review.
The behavior for an eligible pool containing fewer than three unique reviews remains unchanged by
this issue.

## Copy transaction and API behavior

`Mvp0Store.mark_copied()` performs these steps in one transaction:

1. Load the visit and verify that the submitted review belongs to its candidates.
2. Resolve the store through the visit's QR code.
3. Insert a copy event, ignoring a conflict on `(visit_id, review_id)` as an idempotent retry.
4. Update `visits.copied_review_id` and `visits.copied_at` to the current submission.
5. Commit and return the existing visit payload.

Submitting the same review repeatedly for one visit returns success but advances it only once.
Submitting A and then B for the same visit advances both reviews; the visit retains B as its latest
copied review, and visit-based copy statistics still count that visit once. Concurrent copies of
different reviews create independent event rows, so neither queue update overwrites the other.

The public API response shape remains unchanged. A missing visit or a review outside the visit's
candidates keeps the existing `400` behavior. The frontend already writes to the clipboard before
calling the copy API. If clipboard writing succeeds but the API request fails, no queue event is
recorded; offline persistence and later reporting are outside this issue.

## Migration behavior

The Alembic migration creates the event table and adds `reviews.created_at`. It deliberately does
not backfill copy events from `visits.copied_review_id` because one visit currently retains only its
latest submitted review and cannot reconstruct a complete history. At deployment, all reviews
therefore begin in the never-used section.

The migration must support the production PostgreSQL database and the SQLite test database. Its
downgrade removes the event table and `reviews.created_at` without changing existing visit or QR
records.

## Test coverage

- Consecutive visits without a copy return candidates in the same order.
- Copying a candidate moves it behind every other eligible review for that store.
- Different selling-point combinations share the same store-level usage state.
- Copying a fallback review affects only the current store.
- Repeating the same `(visit_id, review_id)` does not advance the review twice.
- Copying A and B from one visit advances both reviews.
- After all eligible reviews are used, rotation resumes with the least recently used review.
- Newly published reviews follow existing never-used reviews and precede used reviews.
- Concurrent copies preserve both event rows and both ordering changes.
- API flow and copy statistics retain their current response and counting behavior.
- Alembic upgrade and downgrade cover the new schema.

## Acceptance criteria

- Scans without copies do not consume queue positions.
- A reported copy moves the review to the end of the store-level queue across all selling-point
  combinations.
- Store-local and fallback review ordering does not leak between stores.
- Copy retries are idempotent, while different copied candidates are each consumed.
- Concurrent copy requests do not lose queue events.
- Newly added reviews enter the never-used section in stable inventory order.
- `PATH="$PWD/.venv/bin:$PATH" make lint` and `PATH="$PWD/.venv/bin:$PATH" make test` pass.

