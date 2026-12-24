---
task: TASK-004
agent: implementer
model: null
attempt: 2
status: done
summary: Corrected CR-2 in the JPEG decoder and retained the pending CR-1 correction. The large ordinary JPEG from the finding produces both fingerprints. Exhausted MPF inspection reports a distinct error.
files_modified:
  - app/scanning/mpf.py
  - app/scanning/decoder.py
  - app/services/indexing.py
  - tests/test_mpf_fixtures.py
  - tests/test_mpf_validation.py
  - tasks/TASK-004-jpeg-decoder.md
tests:
  - cmd: python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q
    exit_code: 0
    summary: 155 passed, 1 skipped in 21.72 s. No licensed RAW sample.
  - cmd: python -B -m pytest tests/test_scanning.py -q
    exit_code: 0
    summary: 13 passed, 1 skipped in 14.28 s. Windows denied creation of the synthetic directory symlink.
  - cmd: python -B -m pytest tests/test_indexing.py -q -k decoder_version_and_corrupt_cache_force_redecode
    exit_code: 0
    summary: 1 passed, 32 deselected. Pipeline changes force another decode.
unresolved: []
risks:
  - Inputs whose structure cannot be established with the capped marker evidence and remaining inspection budget still require review. The decoder exposes the technical code mpf_inspection_limit.
  - Source tests on Windows. The full suite, Linux and packaged runtime were not exercised.
decisions:
  - Reuse marker offsets observed during the normal primary JPEG pixel load. Keep the 64 MiB dedicated scan budget, the marker limit, timeout and pixel limit.
  - Pipeline v4 identifies the changed decoding semantics and retains the Qt version in the cache key.
next_steps:
  - Fresh independent code review of CR-1 and CR-2 against reports/reviews/TASK-004-code.round-1.md.
blocker: null
---

## What changed

Base b45657c with the pending CR-1 changes. If a single-frame JPEG needs more dedicated scan I/O than remains in the budget, the worker can record up to 4096 marker positions from contiguous bytes already being read to produce its pixels. The same parser interprets each marker, validates restart geometry and checks the first EOI against the expected extent. A gap in observed bytes cannot establish coverage. The optimization only operates while the parser has identified no MP index. If neither source supplies adequate evidence, the classifier returns INSPECTION_LIMIT without segment ranges and the worker raises mpf_inspection_limit. Structurally invalid or independent-image inputs continue to require review.

## Evidence

Five CR-2 tests failed on the pre-correction state (5 failed, 138 deselected). The large JPEG and a small boundary case lost their fingerprints, the MPF limit gave a multiframe error, and the classifier lacked a separate limit result. All five passed after the correction. Additional regressions cover a split stuffed byte, split EOI, noncontiguous reads, progressive scans and restart ordering. The task suite also exercises the eight prior CR-1 damaged auxiliary cases and their intact controls. Scoped git diff --check passed.

The public worker decoded the seeded 5120 by 3840, quality 100, 4:4:4 JPEG from the finding. Its pHash and dHash matched a full-resolution Pillow control using the established thumbnail and fingerprint steps. A separate Application.scan run against a temporary SQLite index verified a file length of 80,760,877 bytes, one decode on the first scan, one cache hit with zero decodes on the second, and both fingerprints present and equal across scans. All inputs were synthetic.

## Handoff

The current task record includes both correction rounds. The code and architecture reviews from round one are archived. Both code findings await independent verification. User-facing localization of the new technical reason falls under the message task.
