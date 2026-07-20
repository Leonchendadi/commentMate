# Store Review JSONL Editing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development`
> (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a store-scoped CLI workflow that exports formal reviews to JSONL and atomically
imports human-edited review bodies after dry-run validation.

**Architecture:** A focused service owns deterministic export, JSONL validation, conflict checks,
and transactional body updates. The existing CLI only parses arguments and prints reports. Raw
material commands and database schema remain unchanged.

**Tech Stack:** Python 3.11, argparse, SQLAlchemy 2, JSONL, pytest, Ruff, mypy strict.

---

## File Map

- Create `src/commentmate/services/review_edit.py`: JSONL contract, reports, export, validation,
  dry-run, and atomic import.
- Create `tests/services/test_review_edit.py`: service behavior, isolation, conflicts, and rollback.
- Modify `src/commentmate/cli/main.py`: add `reviews export-edit` and `reviews import-edit`.
- Create `tests/test_cli_review_edit.py`: argument wiring and JSON report coverage.
- Modify `docs/operations/prod-business-manual-test.md`: document the guarded production workflow.

## Task 1: Export Formal Reviews

- [ ] Add failing service tests for store existence, store-only non-fallback selection, enabled and
  disabled rows, stable ID ordering, exact JSONL fields, initialized `edited_body`, output-file
  conflicts, and stores with no reviews.
- [ ] Run `./.venv/bin/pytest tests/services/test_review_edit.py -v` and confirm failures are caused
  by the missing service.
- [ ] Implement deterministic atomic export without changing database state or overwriting files.
- [ ] Re-run the focused tests and confirm all export cases pass.
- [ ] Commit the service and tests with `feat(cli): export store reviews for editing`.

## Task 2: Validate and Import Body Edits

- [ ] Add failing tests for dry-run zero writes, multi-row updates, unchanged rows, malformed and
  empty JSONL, unexpected fields, duplicate IDs, invalid hashes, missing/cross-store/fallback
  reviews, stale bodies, changed-body length validation, legacy unchanged short bodies, and full
  rollback when any row is invalid.
- [ ] Run the focused test module and confirm the new import tests fail for missing behavior.
- [ ] Implement strict whole-file parsing and reports, then perform normal imports in one database
  transaction with a second in-transaction validation pass.
- [ ] Re-run the focused tests and confirm dry-run, conflict protection, and atomicity pass.
- [ ] Commit with `feat(cli): validate and import review body edits`.

## Task 3: Wire the CLI

- [ ] Add failing CLI tests for both command shapes, required `--store`, `--dry-run`, service
  arguments, compact JSON reports, and nonzero validation failures.
- [ ] Run `./.venv/bin/pytest tests/test_cli_review_edit.py -v` and confirm failures are caused by
  missing parsers and dispatch.
- [ ] Add the `reviews` command group to `commentmate.cli.main` without changing existing command
  behavior.
- [ ] Re-run CLI and service focused tests and confirm they pass.
- [ ] Commit with `feat(cli): expose store review edit commands`.

## Task 4: Document and Verify

- [ ] Add the exact export, edit-only-`edited_body`, dry-run, import, and re-export sequence to the
  production manual, including warnings against editing `original_body`, `original_hash`, or IDs.
- [ ] Run `./.venv/bin/commentmate reviews export-edit --help` and
  `./.venv/bin/commentmate reviews import-edit --help`; confirm the documented options appear.
- [ ] Run `./.venv/bin/ruff check src tests` and `./.venv/bin/mypy src`; expect both to pass.
- [ ] Run `./.venv/bin/pytest -v`; expect the full backend suite to pass.
- [ ] Run `git diff --check`; expect no output.
- [ ] Commit with `docs: document store review JSONL editing`.

## Acceptance

- [ ] A dry-run against an isolated test database reports changed and unchanged rows without writes.
- [ ] A normal import changes only `reviews.body` for the selected store and is all-or-nothing.
- [ ] Exporting or importing never mutates raw `review_materials` or fallback reviews.
- [ ] No migration, frontend change, generic batch framework, or persistent audit model is added.

