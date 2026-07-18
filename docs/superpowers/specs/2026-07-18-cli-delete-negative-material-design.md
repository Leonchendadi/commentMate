# CLI Delete Negative Review Material Design

## Goal and boundary

Add a fourth action to `commentmate materials review` so an operator can permanently remove a clearly negative pending material. The purpose is to prevent a skipped negative review from returning on every later review session.

The change applies only to raw `review_materials`. It must not modify already published `reviews`, import batches, or other materials in the same batch. It does not introduce automatic sentiment classification, an audit trail, a new material status, or a confirmation prompt.

## User flow

The existing flow remains: show raw material, obtain and show the LLM suggestion, then ask for an action. The action prompt becomes:

`1=accept 2=accept after edit 3=skip 4=delete obvious negative review`

When the operator enters `4`, the CLI immediately deletes the displayed material, prints a success message including its ID, and continues with the next material. It does not publish a review. The operator decides whether a review is an obvious negative; no model or rule makes that decision.

## Architecture and error handling

`MaterialReviewService` owns deletion through a narrow method that deletes one material by ID in a database transaction. The method rejects a missing material and a material that is no longer `pending_rewrite`; the CLI must not claim success in either case. The CLI calls this service method when action `4` is selected. This keeps persistence behavior outside the command presentation layer.

Deletion is physical and irreversible by design. Since the record is removed, the existing pending-material query cannot return it in a future `comm-approve` run.

## Test coverage

- Service test: deleting a pending material removes that row and leaves other pending rows intact.
- Service test: a deleted material is absent from the pending-material list.
- CLI test: selecting `4` calls deletion, does not call publishing, prints the deletion result, and continues processing the batch.
- Existing action tests protect accept, edit-and-accept, and skip behavior.

## Acceptance criteria

- CLI displays the fourth delete action.
- Selecting `4` directly removes the current pending material, with no confirmation step.
- The deleted material never appears in a later pending-material review list.
- No published review is created for a deleted material.
- `PATH="$PWD/.venv/bin:$PATH" make lint` and `PATH="$PWD/.venv/bin:$PATH" make test` pass.
