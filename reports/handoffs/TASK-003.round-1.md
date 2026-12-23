---
task: TASK-003
agent: implementer
model: null
attempt: 0
status: done
summary: Implemented bounded JPEG MP index classification with immutable segment ranges. The production decoder remains unchanged.
files_modified:
  - app/scanning/mpf.py
  - tests/mpf_fixtures.py
  - tests/test_mpf_validation.py
  - tasks/TASK-003-mpf-validation.md
tests:
  - cmd: python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q
    exit_code: 0
    summary: 56 passed, 0 failed, 0 skipped in 0.48 s after correcting the zero precision case. Earlier test runs are recorded below.
  - cmd: python -B -m pytest tests/test_decoder_and_services.py -q
    exit_code: 0
    summary: 10 passed, 0 failed, 1 skipped in 7.84 s. No licensed RAW asset for test_valid_raw_asset.
unresolved: []
risks:
  - Additional directories, dependency flags, optional tags and non-contiguous images are outside the accepted layout and may reject some camera files.
  - Header checks do not validate compressed image data. No real photos, Linux, full suite or package checks in this task.
decisions:
  - Inspect a seekable binary stream and restore its position. Propagate I/O errors and discard partial results on invalid input.
  - Require one representative primary, one index directory, contiguous ranges and a shared limit of 4096 marker or padding bytes after marker prefixes.
next_steps:
  - Independent code review in a fresh session against c4d56ac before decoder integration.
blocker: null
---

## What changed

classify_mpf(stream) reads JPEG headers through the first scan and checks EOI at each declared end. It distinguishes NO_MPF, PRIMARY_WITH_PREVIEWS, MULTI_IMAGE and INVALID. Each segment has a zero-based index, MP type and absolute half-open range [start, end). Only type 0x030000 followed solely by 0x010001 or 0x010002 can yield PRIMARY_WITH_PREVIEWS. No classification authorizes a file operation.

## Evidence

On Windows, used the TASK-001 project interpreter (3.14.3 x64), Pillow 13.0.0 and pytest 9.2.0 via the verified temporary cache in docs/MPF_FIX_VALIDATION.md. The task record lists the literal PowerShell invocations. The first validation exited 1 with one collection error because the new module did not exist. It then exited 0 with 47 passes. Expanded coverage exposed zero sample precision in a preview (exit 1, 55 passed and 1 failed). After correction both commands above exited 0.

Synthetic tests cover both byte orders, one and two previews, independent images, ordinary JPEG, malformed entries, duplicate indexes and I/O failures. The measured stream read under 2 KiB with over 8 MiB of APP1 metadata. Excess marker padding stopped before 5000 bytes. The fixture suite confirms the existing decoder still rejects the synthetic three-frame case.

## Notes for the next session

Open the two new files and ignored task record directly as well as checking git diff c4d56ac -- tests/mpf_fixtures.py. Review the accepted index layout and bounds before TASK-004. The parser never decodes scan data or proves visual equivalence. Keep decoder safety checks in force.
