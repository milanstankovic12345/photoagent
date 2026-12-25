---
task: TASK-006
kind: code
reviewer: code-reviewer
model: null
round: 1
verdict: block
scope_checked:
  - app/scanning/decoder.py
  - app/ui/qt/strings.py
  - app/i18n
  - tests/test_localization.py
  - tools/build_translations.py
  - app/ui/qt/window.py
  - app/ui/qt/components.py
  - app/ui/qt/quarantine_settings.py
  - app/ui/qt/workers.py
  - app/storage/index.py
not_checked:
  - Installed application and physical displays
  - Linux and complete regression suite
findings:
  - id: CR-1
    severity: high
    title: Scan errors show untranslated MPF keys in both languages
    location: app/ui/qt/window.py:406
    confidence: 100
    status: open
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Side-by-side preview hides the specific MPF rejection reason
    location: app/ui/qt/components.py:459
    confidence: 100
    status: open
    verified: true
    acceptance_ref: null
---

## Findings

### CR-1. Scan error list

Scan a temporary folder with one independent-image JPEG and one bad-offset JPEG, then expand View Scan Errors. The summary reports two errors. Each row consists of the path followed by SafetyError and the untranslated multiframe_review_required.independent_images or multiframe_review_required.invalid_structure key. Switching between English and Serbian changes the summary. Neither reason is explained in either language.

Index.errors supplies path-prefixed strings. The window passes them straight to setPlainText through join_text. The mapper at app/ui/qt/strings.py:28 expects a standalone detail. Present each recognized reason beside its file, preserve the complete original detail, and keep Windows drive letters and arbitrary paths intact. Verify both rows after a real scan and a language switch.

### CR-2. Pair comparison

Scan two byte-identical copies made with make_mpf('independent'), select their EXACT pair and open Compare. The worker supplies the correct independent_images detail. The pane retains it under technical details, but always binds the placeholder, tooltip and accessible name to preview_error. The observed placeholder was "Preview unavailable" in English and "Pregled nije dostupan" in Serbian. The same unconditional branch handles invalid_structure. Users comparing a pair therefore cannot tell why a preview was refused from the displayed explanation.

Bind the human-readable reason to the comparison placeholder and its accessible text. Preserve the generic preview message for unrecognized errors and the original detail for diagnosis. Cover this path through pair selection.

## Coverage statement

Compared the change to dbee61c and traced both reason keys through the decoder, index, workers and Qt presentation. The history-preview handler, runtime language switch and JSON fallback pass for both fixtures. The new tests invoke history_preview directly and miss the two ordinary workflows above. The fixes require presentation files outside the current files_allowed list.

Ran on Windows with the project interpreter, verified local pytest dependencies and offscreen Qt. The translation build ran in a temporary copy to protect the submitted resources. Both standalone QM files were byte-identical to the rebuild.

- python -B -m tools.build_translations exited 0. Both catalogs had 483 finished translations.
- python -B -m tools.build_translations --check exited 0 against the submitted tree. TS and JSON matched.
- python -B -m pytest tests/test_localization.py -q exited 0. 12 passed, 0 failed, 0 skipped in 72.02 seconds, including embedded resources in the isolated package tree.
- Two additional offscreen Qt runs used a temporary application state and synthetic photographs. Observed both defects through the scan and comparison workflows. Inspected widget text, without visual verification on a physical display.

The full regression suite, Linux and the installed application were outside this review.
