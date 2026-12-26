# Incident acdad64deee3-4: PR #3041 red on jr-tests

- Fingerprint: `acdad64deee31760b76f286bac62a30ccc624900cf151a861a407821fd892ae1`
- Check: `pr-red:#3041:jr-tests`. PR #3041 is `feat(jr): lilygo dimensions_mm extractor (demand work
  resolver-a40bfd32be39c7b1342bade7)`, head `0a8b9bca`.
- Verdict: **main is not wrong, and neither is a catalog record.** The red test is the version of
  `jr/test_vendor_images_photo.py` that the PR carries. That version is older than main's. Main
  already updated it, in PR #3131, 30 minutes after the red run. The PR cannot pick up main's
  update: GitHub reports it `CONFLICTING` with main. Even with the conflicts resolved, the PR must
  still extend that test's expectation for its own new field source. Both steps are fixes on the
  PR. No code change on main.

## MEASURED

- Red run 51630527533, job `jr-tests`, 2026-12-24T17:03Z..17:15Z, at head `0a8b9bca`:
  `1 failed, 6575 passed, 4 skipped`. The one failure:
  - `jr/test_vendor_images_photo.py::test_a_cooled_board_wakes_on_its_cited_page`, line 338.
  - `assert stage_backfill._doc_candidates(...) == [T_BEAM_SUPREME]`.
  - Left side: `['https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/',
    'https://lilygo.cc/products/t-beam-supreme']`.
- What the PR changes (diff from its merge-base with main):
  - It adds a lilygo `dimensions_mm` field source in `jr/vendor_extractors/__init__.py`.
  - That source reads `lilygo.wiki_page_candidates`, i.e. the board's wiki page.
  - So `_doc_candidates` now also returns the wiki page. The PR did not update that test's
    expectation.
- Reproduced locally on the PR head (scratch worktree at `0a8b9bca`): the node fails with the same
  assertion. `1 failed in 0.21s`.
- On main, commit `28bfe47f` ("a cooled lilygo board wakes on its wiki page too, now that
  download_mode reads it") changed the expectation to
  `["https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/", T_BEAM_SUPREME]`.
  - It landed with PR #3131 (lilygo `download_mode` from the same wiki page), merged
    2026-12-24T17:45:49Z. That is after the red run.
  - `28bfe47f` is not an ancestor of `0a8b9bca`. Main is 107 commits ahead of the PR head.
- Main's test file copied onto the PR's code (scratch worktree at `0a8b9bca`):
  - the failing node: `1 passed in 0.18s`;
  - the whole `jr/test_vendor_images_photo.py`: `72 passed in 0.44s`.
- On main (`f0dd84e9`), the same node: `1 passed in 0.17s`.
- `git merge origin/main` into `0a8b9bca` conflicts in 4 files:
  - `docs/demand/research-queue.json`
  - `jr/fixtures/doc_resolvers/lilygo/SOURCES.md` (add/add)
  - `jr/vendor_extractors/__init__.py` (both sides add a lilygo field source)
  - `jr/vendor_extractors/lilygo.py`: both sides add the same `WIKI_BASE`, `WIKI_PATHS` and
    `wiki_page_candidates`. Main's map was opened 2026-12-24, the PR's 2026-12-21. The ten ids
    and paths are identical.
- `gh pr view 3041` on 2026-12-26: `mergeable: CONFLICTING`, `mergeStateStatus: DIRTY`. Labels:
  `jr-review`, `needs-human`.

- Merged state, simulated in a scratch worktree on main `f0dd84e9`. I added only the PR's
  `extract_dimensions_mm` (with its regex) to `lilygo.py` and its `dimensions_mm` FieldSource after
  main's `download_mode` one. The node then fails:
  - `At index 1 diff: 'https://wiki.lilygo.cc/products/t-beam-series/t-beam-supreme/' !=
    'https://lilygo.cc/products/t-beam-supreme'`, and `Left contains one more item`;
  - the list is `[wiki, wiki, store]`: one wiki entry for `download_mode`, one for `dimensions_mm`.
- `_doc_candidates` (`jr/stage_backfill.py:232`) lists one URL per missing field's source and does
  not dedupe. Main pins that on purpose:
  - `jr/test_vendor_adafruit_dimensions_mm.py:194` expects
    `[S2_TFT, <factory-reset>, S2_TFT]`, "the product page is listed again for images";
  - its only production caller, `_is_cooling`, uses it for truthiness alone.
- In the same simulated merge, the expectation extended to `[wiki, wiki, T_BEAM_SUPREME]` passes:
  `1 passed in 0.15s`.

## INFERRED

- The PR went red because it added a field source and did not extend the one test that pins every
  lilygo candidate page. On its old base, that test expected only the store page.
- Main has since added `download_mode`, which reads the same wiki page, and extended the test to
  `[wiki, store]`. Once main is merged in, the PR's source adds a third entry. The exact
  expectation for the merged code is then `[wiki, wiki, store]`. This follows the adafruit
  precedent: one entry per field source, in `FIELD_SOURCES` order.
- The chores cannot merge main into #3041 because of the conflicts. That is why its last CI run is
  still the red one from 2026-12-24.
- Changing main would be wrong:
  - main's test is exact and correct for main's code;
  - deduping `_doc_candidates` would break main's adafruit contract above, and would change behaviour
    to suit one PR.

## What would change it

1. Resolve the conflicts on #3041, as a `conflict:` heal or by a human. Merge `origin/main` into the
   PR branch and keep both sides:
   - keep main's `WIKI_*` block and `download_mode` extractor once, and add the PR's
     `dimensions_mm` regex and extractor;
   - in `FIELD_SOURCES["lilygo"]`, keep both `download_mode` and `dimensions_mm`;
   - in `SOURCES.md`, keep both sections;
   - for the research queue, take main's version and re-apply the PR's own entry.
2. On the merged head, extend the expectation of
   `jr/test_vendor_images_photo.py::test_a_cooled_board_wakes_on_its_cited_page` to
   `[wiki, wiki, T_BEAM_SUPREME]`. Its comment should say the second wiki entry is `dimensions_mm`.
   This is a `ci-fix:` on the PR, or part of the human's merge, because a `conflict:` heal changes
   nothing beyond the resolution. The expectation stays exact.
3. Rerun `jr-tests` on that head. The node must pass there, not be skipped, on the same runner image
   as red run 51630527533 (its `jr-tests` job log: `Image: ubuntu-26.04`, `Version: 20261214.36.1`).
   A pass on another image does not close this incident.

The PR's `sources-live` check was also red in run 51630527533. That check is not part of this
incident.
