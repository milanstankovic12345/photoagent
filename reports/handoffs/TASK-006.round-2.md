---
task: TASK-006
agent: implementer
model: null
attempt: 0
status: done
summary: Independent images and failed JPEG/MPF structure checks now carry distinct decoder reasons into localized Qt preview notices. EN/SR fallback and unchanged technical details were verified in the history preview.
files_modified:
  - app/scanning/decoder.py
  - app/ui/qt/strings.py
  - app/i18n/en.ts
  - app/i18n/sr_Latn.ts
  - app/i18n/en.json
  - app/i18n/sr_Latn.json
  - app/i18n/en.qm
  - app/i18n/sr_Latn.qm
  - app/i18n/resources_rc.py
  - tests/test_localization.py
  - tasks/TASK-006-mpf-messages.md
tests:
  - cmd: python -B -m tools.build_translations
    exit_code: 0
    summary: 483 finished translations per language.
  - cmd: python -B -m tools.build_translations --check
    exit_code: 0
    summary: All 483 entries in each generated JSON match the TS source.
  - cmd: python -B -m pytest tests/test_localization.py -q
    exit_code: 0
    summary: 12 passed, 0 failed, 0 skipped in 76.41 s. Includes Qt resource parity, packaged catalog loading and both new preview cases.
  - cmd: python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py tests/test_mpf_integration.py -q
    exit_code: 0
    summary: 171 passed, 0 failed, 1 skipped in 52.21 s. Licensed valid camera RAW sample unavailable.
unresolved: []
risks:
  - Windows source execution and offscreen Qt widget text verified. Appearance on a physical display and installed application not verified.
decisions:
  - Preserve the multiframe_review_required prefix in the two new reason codes. Use neutral structure wording because INVALID also covers JPEG structural faults.
  - Preserve the worker diagnostic and localize the recognized key at the existing Qt error mapping. The scan technical-details list displays raw records.
next_steps:
  - Independent code review in a fresh session against dbee61c.
blocker: null
---

## Evidence

The owner approved app/scanning/decoder.py after the first attempt established that both reasons were discarded. The initial baseline localization suite had 9 passed and 1 failed because mpf_inspection_limit was absent. Before implementation the two new parametrized preview tests both failed with the same generic notice (exit 1, 10 deselected).

The tests create independent-image and invalid-offset synthetic JPEGs, pass them through public decode() and feed the resulting exception through the Qt history-preview failure handler. They check the notice, tooltip, original technical detail, live EN/SR switch and JSON fallback when the compiled catalog is unavailable. Existing tests verify every compiled translation against its source and exercise the packaged translation resources. No visual screenshot was taken.

Windows source interpreter from TASK-001, Python 3.14.3, Pillow 13.0.0, PySide6 6.12.0, verified local pytest 9.2.0 and Qt offscreen. Full PowerShell commands are in the task record.
