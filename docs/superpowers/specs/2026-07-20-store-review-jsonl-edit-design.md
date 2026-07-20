# Store Review JSONL Editing Design

## Goal

Provide an MVP CLI workflow for reviewing the formal reviews belonging to one store, editing
negative wording in bulk, and safely writing the revised bodies back to the database.

The first use case is store `ruihao-international` (display name `瑞豪国际酒店`). The workflow
must remain store-scoped and must not reuse the raw-material export lifecycle.

## Scope

The feature exports existing formal reviews from one explicitly selected store to JSONL and
imports body edits from that file. It updates only `reviews.body`.

The MVP does not:

- create or delete reviews;
- enable or disable reviews;
- change review IDs, store ownership, selling points, tone, or fallback status;
- export raw `review_materials`;
- add a web administration interface;
- keep database-backed edit batches or audit tables.

No database migration is required.

## CLI

Add a `reviews` command group with two commands:

```text
commentmate reviews export-edit --store ruihao-international /tmp/ruihao-reviews.jsonl
commentmate reviews import-edit --store ruihao-international /tmp/ruihao-reviews.jsonl --dry-run
commentmate reviews import-edit --store ruihao-international /tmp/ruihao-reviews.jsonl
```

The store argument is the stable `stores.id`, not the display name. Both commands fail when the
store does not exist. Export refuses to overwrite an existing output file and fails without
creating a file when the selected store has no formal reviews.

## JSONL Contract

Each line contains exactly:

```json
{"review_id":"review_123","original_body":"房间还行，但是隔音很差。","edited_body":"房间整体住下来还不错。","original_hash":"<sha256>"}
```

`original_hash` is the SHA-256 digest of the UTF-8 encoded `original_body`. Export initializes
`edited_body` to the original body so the operator can search and edit one field without removing
the source text used for conflict detection.

Rows are exported in stable `review_id` order. The file includes enabled and disabled non-fallback
reviews owned by the selected store because both are part of its formal inventory. Fallback
reviews are never included.

## Import Validation

Import parses and validates the whole file before writing anything. It rejects the batch when:

- JSONL is malformed, empty, or contains duplicate review IDs;
- a row has missing or unexpected fields;
- a review is missing, belongs to another store, or is a fallback review;
- `original_hash` does not match `original_body`;
- the current database body no longer matches `original_body` and `original_hash`;
- a changed `edited_body` is blank or shorter than the existing 20-character formal-review
  minimum.

Unchanged rows are valid and counted as `unchanged`; they do not produce database updates or fail
new length validation solely because of legacy content. The import does not run the LLM and does
not automatically rewrite text.

`--dry-run` performs the same read and validation path and prints the report without writing.
Normal import revalidates within one database transaction and updates all changed rows atomically.
Any validation or database failure leaves every review unchanged.

## Output

Export prints a compact JSON report containing `store_id`, `output`, and `exported_count`.

Dry-run and import print a compact JSON report containing `store_id`, `input_count`,
`changed_count`, `unchanged_count`, and `dry_run`. Validation failures exit nonzero and identify
the row and reason without printing the database URL.

## Implementation Boundaries

- CLI argument parsing and report printing stay in `commentmate.cli.main`.
- Store-scoped export, validation, and transactional updates live in a small service beside the
  existing review services.
- The existing `materials export` and `materials recover-export` behavior remains unchanged.
- The service uses the existing SQLAlchemy models and review body-length rule.

## Verification

Automated tests cover:

- exporting only reviews owned by the selected store;
- stable JSONL fields and ordering;
- refusal to overwrite an existing file;
- successful dry-run with zero writes;
- successful atomic update of multiple edited bodies;
- unchanged-row handling;
- malformed JSONL and duplicate IDs;
- cross-store, fallback, missing-review, stale-body, hash, and body-length rejection;
- rollback when any row in a batch is invalid;
- CLI argument wiring and report output.

Repository acceptance commands remain:

```text
make lint
make test
```

## Operational Workflow

1. Export `ruihao-international` to a new JSONL file.
2. Edit only `edited_body` for rows containing negative wording.
3. Run `import-edit --dry-run` and inspect the counts.
4. Keep the reviewed JSONL file as the local operation record.
5. Run `import-edit` against the same database and file.
6. Re-export to a new file if further edits are needed.
