# CLI Delete Negative Review Material Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a CLI reviewer permanently delete an obvious negative pending review material so it cannot recur in later review sessions.

**Architecture:** `MaterialReviewService` owns one transactional `delete_pending_material` operation. The CLI routes action `4` to that operation; its existing accept, edit, and skip behavior remains unchanged. The existing pending query cannot return a physically deleted row, so no schema migration or status is needed.

**Tech Stack:** Python 3.11, SQLAlchemy ORM, argparse CLI, pytest, ruff, mypy.

---

### Task 1: Add and Test Service Deletion

**Files:**

- Modify: `tests/materials/test_review_service.py:81-86`
- Modify: `src/commentmate/services/material_review.py:230-249`

- [ ] **Step 1: Write the failing test**

Add after `test_pending_materials_are_limited_and_sorted`:

```python
def test_delete_pending_material_removes_only_current_material(
    review_service: MaterialReviewService,
) -> None:
    review_service.delete_pending_material("mat-1")

    with Session(review_service.engine) as db:
        deleted = db.get(ReviewMaterial, "mat-1")
        untouched = db.get(ReviewMaterial, "mat-2")
    assert deleted is None
    assert untouched is not None
    assert [item.id for item in review_service.list_pending_materials()] == ["mat-2"]
```

- [ ] **Step 2: Verify the test fails before implementation**

Run `PATH="$PWD/.venv/bin:$PATH" pytest tests/materials/test_review_service.py::test_delete_pending_material_removes_only_current_material -q`.

Expected: FAIL with `AttributeError` because the service method does not exist.

- [ ] **Step 3: Add the minimal transactional method**

Add before `publish_review`:

```python
def delete_pending_material(self, material_id: str) -> None:
    with Session(self.engine) as db:
        material = db.get(ReviewMaterial, material_id)
        if material is None:
            raise ValueError("material not found")
        if material.status != "pending_rewrite":
            raise ValueError(f"material is not deletable: {material.status}")
        db.delete(material)
        db.commit()
```

- [ ] **Step 4: Verify the service test passes**

Run `PATH="$PWD/.venv/bin:$PATH" pytest tests/materials/test_review_service.py::test_delete_pending_material_removes_only_current_material -q`.

Expected: PASS.

- [ ] **Step 5: Commit the service behavior**

```bash
git add src/commentmate/services/material_review.py tests/materials/test_review_service.py
git commit -m "feat(review): delete pending material"
```

### Task 2: Add CLI Action 4 Without Publishing

**Files:**

- Modify: `tests/test_cli_review.py:10-37`
- Modify: `tests/test_cli_review.py:40-77`
- Modify: `src/commentmate/cli/main.py:85-102`

- [ ] **Step 1: Extend the fake service and write the failing CLI test**

Add `self.deleted: list[str] = []` in `FakeReviewService.__init__`, then add:

```python
def delete_pending_material(self, material_id: str) -> None:
    self.deleted.append(material_id)
```

Add after the acceptance test:

```python
def test_cli_review_deletes_negative_material_without_publishing(
    monkeypatch: object, tmp_path: Path, capsys: object
) -> None:
    database_url = f"sqlite:///{tmp_path / 'cli-review.db'}"
    service = FakeReviewService(database_url)
    monkeypatch.setattr("commentmate.cli.main.MaterialReviewService", lambda *args, **kwargs: service)
    monkeypatch.setattr("commentmate.cli.main.OpenAIReviewSuggester", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        sys, "argv", ["commentmate", "--database-url", database_url, "materials", "review"]
    )
    monkeypatch.setattr("builtins.input", lambda _: "4")

    main()

    output = capsys.readouterr().out
    assert "1=接受 2=修改后接受 3=跳过 4=删除明显差评" in output
    assert "已删除 mat-1" in output
    assert service.deleted == ["mat-1"]
    assert service.published == []
```

- [ ] **Step 2: Verify the test fails before implementation**

Run `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_cli_review.py::test_cli_review_deletes_negative_material_without_publishing -q`.

Expected: FAIL because action `4` is invalid.

- [ ] **Step 3: Route action 4 to service deletion**

Update `_run_material_review` so its prompt is `选择操作 [1=接受 2=修改后接受 3=跳过 4=删除明显差评]: `, action `4` calls `review_service.delete_pending_material(material.id)`, prints `已删除 {material.id}`, and continues to the next material. Action `3` must still print `已跳过 {material.id}` and continue. Invalid-input text becomes `无效输入，请输入 1、2、3 或 4。`.

- [ ] **Step 4: Verify the CLI tests pass**

Run `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_cli_review.py -q`.

Expected: PASS for both accept and delete paths.

- [ ] **Step 5: Commit the CLI behavior**

```bash
git add src/commentmate/cli/main.py tests/test_cli_review.py
git commit -m "feat(cli): add negative material delete action"
```

### Task 3: Update Operations Documentation and Verify

**Files:**

- Modify: `docs/operations/prod-business-manual-test.md:121-126`

- [ ] **Step 1: Document the fourth action**

Add this item to the existing action list:

```markdown
- `4`：删除明显差评，直接物理删除当前 `pending_rewrite` 素材，不发布评论；删除后不可恢复，该素材不会再进入审核队列。
```

- [ ] **Step 2: Run focused regression tests**

Run `PATH="$PWD/.venv/bin:$PATH" pytest tests/materials/test_review_service.py tests/test_cli_review.py -q`.

Expected: PASS.

- [ ] **Step 3: Run repository quality gates**

Run:

```bash
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make test
```

Expected: ruff and mypy pass; all pytest tests pass.

- [ ] **Step 4: Commit documentation**

```bash
git add docs/operations/prod-business-manual-test.md
git commit -m "docs: document cli negative material deletion"
```
