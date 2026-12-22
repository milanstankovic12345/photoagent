---
task: TASK-002
agent: test-engineer
model: null
attempt: 0
status: done
summary: A deterministic synthetic JPG opens as a three-frame MPO in Pillow and reproduces multiframe_review_required in the unchanged PhotoAgent decoder.
files_modified:
  - tests/mpf_fixtures.py
  - tests/test_mpf_fixtures.py
  - tasks/TASK-002-mpf-fixtures.md
tests:
  - cmd: python -B -m pytest tests/test_mpf_fixtures.py -q
    exit_code: 0
    summary: 5 passed, 0 failed, 0 skipped in 0.32 s. Initial plain JPEG control failed both expectations as intended before adding MPF.
  - cmd: python -B -m pytest tests/test_decoder_and_services.py -q
    exit_code: 0
    summary: 10 passed, 0 failed, 1 skipped in 4.42 s. No licensed RAW sample for test_valid_raw_asset.
unresolved: []
risks:
  - The source test run depends on the verified local pytest cache described in docs/MPF_FIX_VALIDATION.md.
  - The reproduction is synthetic. Real camera files and the packaged application were outside this task.
decisions:
  - Keep small preview dimensions for tests and use multi-angle MP entries for independent full-size images.
next_steps:
  - Independent code review in a fresh session. TASK-004 will replace the temporary rejection expectation.
blocker: null
---

## What changed

At eeeb208, added tests.mpf_fixtures.make_mpf() and tests for its JPEG segments, MP index and current public decode() behavior. Only synthetic data was used. No application edits. The test files are untracked and the task record is ignored, so open them directly during review.

## Evidence

Used the TASK-001 project interpreter and temporary process environment from docs/MPF_FIX_VALIDATION.md, with Python 3.14.3, Pillow 13.0.0 and pytest 9.2.0. Before adding MPF, the same focused command on the ordinary JPEG control exited 1 with 0 passed, 2 failed, 0 skipped in 0.83 s. Pillow returned JPEG and decode() succeeded. After adding MPF, the focused and regression commands above both exited 0.

Pillow loaded all three images in order at 128x96, 32x24 and 64x48 from a .jpg. The raw index tests verify NumberOfImages=3, types 0x030000, 0x010001, 0x010002, TIFF-relative offsets, sizes, contiguous SOI/EOI boundaries, individual decoding and repeatable bytes. The decoder returned the expected multiframe_review_required error. The existing animated WebP rejection test also passed.

## Notes for the next session

make_mpf("independent") creates distinct full-size frames. bad_count, bad_offset, bad_size and bad_soi change the count, final offset, final size and final JPEG start marker respectively. These cases verify the fixture bytes. Application classification belongs to later tasks. No release validation or full project suite was run.
