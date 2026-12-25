---
task: TASK-006
agent: implementer
model: null
attempt: 2
status: done
summary: CR-1 and CR-2 addressed. Localized rejection reasons follow live language changes in scan errors and pair previews. Original diagnostics remain selectable.
files_modified:
  - app/scanning/decoder.py
  - app/ui/qt/strings.py
  - app/ui/qt/window.py
  - app/ui/qt/components.py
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
  - cmd: python -B -m pytest tests/test_localization.py -q
    exit_code: 0
    summary: 14 passed, 0 failed, 0 skipped in 139.43 s.
  - cmd: python -B -m tools.build_translations
    exit_code: 0
    summary: Prior full build. Repeated build(target) in a temporary copy, both QM files identical, 483 translations per language.
  - cmd: python -B -m tools.build_translations --check
    exit_code: 0
    summary: 483/483 for each language.
  - cmd: python -B -m pytest tests/test_localization.py tests/test_qt_design_system.py::test_photo_loading_unavailable_ready_and_reset -q --tb=short
    exit_code: 0
    summary: 15 passed, 0 failed, 0 skipped in 136.94 s.
  - cmd: python -B -m pytest tests/test_localization.py -q -k mpf_scan --tb=short
    exit_code: 0
    summary: 2 passed, 12 deselected, 0 skipped on final tree after separator cleanup. Both failed before fixes.
unresolved: []
risks:
  - Offscreen Windows only. Installed application and physical display untested.
decisions:
  - Owner approved window.py and components.py. Preserve raw scan rows and append translated reasons using the final SafetyError marker. Keep preview_error state and unknown fallback.
next_steps:
  - Fresh independent code review against dbee61c for CR-1 and CR-2.
blocker: null
---

## Evidence

Synthetic duplicate pairs for independent images and bad offsets exercise real scans, row selection, comparison, technical text, tooltip, accessible name and live EN/SR switching. Windows Qt offscreen and verified local pytest per docs/MPF_FIX_VALIDATION.md. Prior decoder regression evidence in TASK-006.round-2.md.

