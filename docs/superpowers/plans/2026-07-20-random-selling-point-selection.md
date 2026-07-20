# Random Selling Point Selection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Randomly preselect up to three selling points whenever the frontdesk page successfully loads store data.

**Architecture:** Keep the behavior local to `FrontdeskView.vue`. Export a pure Fisher-Yates helper for deterministic unit testing, then call it once from the existing `onMounted` success path without changing the API or QR creation flow.

**Tech Stack:** Vue 3, TypeScript strict, Vitest, Vue Test Utils

---

### Task 1: Randomize the initial selling point selection

**Files:**
- Modify: `frontend/src/views/FrontdeskView.spec.ts`
- Modify: `frontend/src/views/FrontdeskView.vue`

- [x] **Step 1: Write failing tests**

Add tests that stub `Math.random` with `0` and assert the four-item list selects `frontdesk`, `parking`, and `breakfast` rather than the configured defaults. Add a second store response with two points and assert both are selected. Restore mocks after each test.

- [x] **Step 2: Verify RED**

Run: `npm --prefix frontend run test:unit -- src/views/FrontdeskView.spec.ts`

Expected: the random-selection assertion fails because the page still assigns `store.defaultSellingPointIds`.

- [x] **Step 3: Implement the minimum behavior**

Add this pure helper to `FrontdeskView.vue` and use it in `onMounted`:

```ts
function randomSellingPointIds(points: SellingPoint[], limit = 3): string[] {
  const shuffled = [...points]
  for (let index = shuffled.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(Math.random() * (index + 1))
    ;[shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]]
  }
  return shuffled.slice(0, limit).map((point) => point.id)
}

selectedIds.value = randomSellingPointIds(store.sellingPoints)
```

- [x] **Step 4: Verify GREEN and regression coverage**

Run: `npm --prefix frontend run test:unit -- src/views/FrontdeskView.spec.ts`

Expected: all `FrontdeskView` tests pass with no warnings.

- [x] **Step 5: Run full verification**

Run:

```bash
npm --prefix frontend run test:unit
npm --prefix frontend run build
make lint
make test
git diff --check
```

Expected: every command exits 0.

- [ ] **Step 6: Commit the implementation**

```bash
git add frontend/src/views/FrontdeskView.vue frontend/src/views/FrontdeskView.spec.ts docs/superpowers/plans/2026-07-20-random-selling-point-selection.md
git commit -m "feat(frontend): randomize selling point defaults" -m "Closes #34"
```
