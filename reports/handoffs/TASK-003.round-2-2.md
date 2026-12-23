---
task: TASK-003
agent: implementer
model: null
attempt: 1
status: done
summary: Reopened with owner approval for CR-5. Validate the numeric JPEG restart interval against the marker count in each scan of each image. No decoder integration.
files_modified:
  - app/scanning/mpf.py
  - tests/test_mpf_validation.py
  - tests/mpf_fixtures.py
  - tasks/TASK-003-mpf-validation.md
tests:
  - cmd: python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q
    exit_code: 0
    summary: 111 passed, 0 failed, 0 skipped in 0.70 s.
  - cmd: python -B -m pytest tests/test_decoder_and_services.py -q
    exit_code: 0
    summary: 10 passed, 0 failed, 1 skipped in 4.16 s. No licensed RAW sample for test_valid_raw_asset.
unresolved: []
risks:
  - Checking marker counts and sequence does not verify encoded block contents or exact positions within compressed data. Pixel decoding remains a separate responsibility.
  - Conservative index layout and 64 MiB scan read budget remain. No real photos, full suite, Linux or packaged runtime checks.
decisions:
  - Retain the numeric DRI value within each image and recompute expected restarts per scan using frame dimensions and component sampling. Count during the existing bounded walk.
  - Reject both missing and excess markers without exposing partial ranges. Preserve previous CR-1 through CR-4 fixes.
next_steps:
  - Independent code review of the reopened task against c4d56ac and reports/reviews/TASK-003-code.round-1-2.md.
blocker: null
---

## What changed

The frame retains horizontal and vertical sampling factors. Interleaved scans use full sampling groups, while single-component scans use that component's block grid including partial edges. A nonzero interval requires (units - 1) // interval markers. A zero interval requires none. The counter and restart sequence reset for each scan. The interval resets for each image and can be redefined between scans.

## Evidence

Windows project Python and verified temporary local pytest 9.2.0 from docs/MPF_FIX_VALIDATION.md. Synthetic inputs only. Before the fix, python -B -m pytest tests/test_mpf_validation.py -q -k restart --tb=short exited 1 with 11 failed, 1 passed and 92 deselected, all new invalid inputs falsely accepted. After the fix it exited 0 with 12 passed and 92 deselected. Added zero interval controls for extra markers in both byte orders before the final validation listed above.

An additional in-memory probe classified 480 Pillow-generated previews across grayscale, RGB with three subsampling layouts, CMYK, six sizes, sequential and progressive scans, and eight restart intervals. All valid controls returned PRIMARY_WITH_PREVIEWS. Task validation, scoped Git diff whitespace and direct untracked file whitespace checks passed.

## Notes for the next session

The framework reset the attempt counter on owner approval and archived round 3 under reports/reviews/TASK-003-code.round-1-2.md and reports/handoffs/TASK-003.round-1-2.md. The original failure reason may persist as historical metadata after the transition. Read the two untracked Python files directly. Only app/scanning/mpf.py and tests/test_mpf_validation.py were edited in this correction. Fixture changes and initial task notes date from prior rounds. See the archived reports for initial work, prior fixes and metadata measurements. No production decoder files changed.
