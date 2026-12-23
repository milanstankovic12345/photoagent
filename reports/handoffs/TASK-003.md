---
task: TASK-003
agent: implementer
model: null
attempt: 2
status: done
summary: Fixed CR-6 by checking bounded JPEG quantization payloads and sample precision, preserving the independently confirmed restart count fix and all earlier structural checks. Production decoder unchanged.
files_modified:
  - app/scanning/mpf.py
  - tests/test_mpf_validation.py
  - tests/mpf_fixtures.py
  - tasks/TASK-003-mpf-validation.md
tests:
  - cmd: python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q
    exit_code: 0
    summary: 118 passed, 0 failed, 0 skipped in 0.71 s after the red and intermediate runs below.
  - cmd: python -B -m pytest tests/test_decoder_and_services.py -q
    exit_code: 0
    summary: 10 passed, 0 failed, 1 skipped in 4.15 s. No licensed RAW sample for test_valid_raw_asset.
unresolved: []
risks:
  - Structural validation cannot prove compressed pixel integrity or exact restart positions in entropy data. The 12-bit test is a header control only.
  - The strict index layout and 64 MiB scan read limit can reject some files. No real photos, full suite, Linux or packaged runtime checks.
decisions:
  - Read 64 quantizers per definition within the existing DQT bounds. Keep the active table for each slot and compare the bytes across scans of each component.
  - Retain the exact APP1 overhead and non-scan read bounds. Account separately for the six required quantization payloads in the optimized fixture.
next_steps:
  - Fresh independent code review against c4d56ac and reports/reviews/TASK-003-code.round-2-2.md.
blocker: null
---

## What changed

CR-6. Reject zero values, truncation and references to 16-bit tables in an 8-bit frame. Reject a table change between progressive scans of the same component. The bounded DQT definition and precision rules follow [T.81 sections B.2.4 and B.2.4.1](https://www.w3.org/Graphics/JPEG/itu-t81.pdf#page=44). CR-5 still checks numeric restart intervals and actual counts per scan.

## Evidence

Project Python on Windows with verified local pytest 9.2.0 cache per docs/MPF_FIX_VALIDATION.md. Synthetic inputs only.

- python -B -m pytest tests/test_mpf_validation.py -q -k "quantizer or change_quantization" --tb=no exited 1 with 7 failed and 106 deselected before correction.
- The first full focused run after correction exited 1 with 117 passed and 1 failed. The optimized fixture read 2237 bytes including 384 additional bytes of DQT values (3 images, 2 tables of 64 bytes each), exceeding the old 2048 total. The optimized total bound now accounts for those 384 bytes. Both encodings still require under 2048 non-scan bytes and exactly 512 additional bytes for over 8 MiB of APP1. Also added a truncated 16-bit control before the final green runs above.
- All 10 tasks validated. Git diff whitespace check on the fixture and direct whitespace checks on the two untracked Python files passed.

## Notes for the next session

The owner approved reopening after CR-5. The framework reset attempt numbering, so the latest archived review is reports/reviews/TASK-003-code.round-2-2.md (round 4) and the prior handoff is reports/handoffs/TASK-003.round-2-2.md. Earlier failure text may remain in the task metadata. Only the untracked classifier and its validation tests were edited during this correction. Read both directly. The fixture and initial task notes date from prior rounds. TASK-004 has not started.
