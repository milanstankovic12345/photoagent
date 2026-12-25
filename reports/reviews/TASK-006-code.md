---
task: TASK-006
kind: code
reviewer: code-reviewer
model: null
round: 2
verdict: approve
scope_checked:
  - app/scanning/decoder.py
  - app/ui/qt/strings.py
  - app/ui/qt/window.py
  - app/ui/qt/components.py
  - app/ui/qt/workers.py
  - app/storage/index.py
  - app/i18n
  - tools/build_translations.py
  - tests/test_localization.py
not_checked:
  - Physical display, installed application, Linux and full suite
  - Valid RAW camera sample unavailable
findings:
  - id: CR-1
    severity: high
    title: Scan errors show untranslated MPF keys in both languages
    location: app/ui/qt/window.py:406
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Side-by-side preview hides the specific MPF rejection reason
    location: app/ui/qt/components.py:459
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
---

## Findings

### CR-1 (fixed)

The scan now appends the localized explanation to each recognized diagnostic. Repeated synthetic scans of two identical JPEGs per variant verified the original path, diagnostic and translation together after switching between English and Serbian Latin. Splitting at the final diagnostic marker preserves drive letters.

### CR-2 (fixed)

Selecting an exact pair and opening comparison now yields the distinct reason in both panes, tooltips and accessible names. The original diagnostic remains in details. Unknown failures use the generic preview message. Both independent images and invalid offsets passed. History preview and JSON fallback passed for both languages.

## Coverage statement

Reviewed against HEAD dbee61c. Traced rejection reasons through decoding, scan storage, workers and UI bindings. Ran the project interpreter with local pytest and Windows offscreen Qt, using synthetic fixtures. Widget text was checked programmatically, not visually verified.

- python -B -m tools.build_translations in an isolated copy exited 0. Both rebuilt QM files matched byte for byte.
- python -B -m tools.build_translations --check exited 0. Both catalogs matched 483/483.
- python -B -m pytest tests/test_localization.py -q exited 0 with 14 passed, 0 failed, 0 skipped in 140.45 s, including embedded translations.
- python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py tests/test_mpf_integration.py tests/test_qt_design_system.py::test_photo_loading_unavailable_ready_and_reset -q exited 0 with 172 passed and one skip for the missing valid RAW fixture in 56.89 s.
- Scoped git diff --check passed with line-ending warnings.

Excluded the full suite, Linux, physical display and installed package from this focused review.
