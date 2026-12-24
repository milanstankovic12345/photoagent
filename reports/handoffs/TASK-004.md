---
task: TASK-004
agent: implementer
model: null
attempt: 1
status: done
summary: CR-3 correction checks the bounded primary JPEG for decoder recovery before preview or indexing. Pipeline v5 invalidates older inspection results.
files_modified:
  - app/scanning/decoder.py
  - app/services/indexing.py
  - tests/test_mpf_fixtures.py
  - tasks/TASK-004-jpeg-decoder.md
tests:
  - cmd: python -B -m pytest tests/test_mpf_fixtures.py -q -k "incomplete_mpf_scan and (0-True- or 0-False-)" --tb=short
    exit_code: 0
    summary: 8 passed, 31 deselected after the correction. All eight failed before the correction with exit 1.
  - cmd: python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q
    exit_code: 0
    summary: 163 passed, 1 skipped in 31.93 s. No licensed RAW sample.
  - cmd: python -B -m pytest tests/test_scanning.py -q
    exit_code: 0
    summary: 13 passed, 1 skipped. Windows denied creation of the directory symlink.
  - cmd: python -B -m pytest tests/test_indexing.py -q -k decoder_version_and_corrupt_cache_force_redecode
    exit_code: 0
    summary: 1 passed, 32 deselected. A pipeline version change forces a new decode.
unresolved: []
risks:
  - Recovery detection depends on JPEG warnings from the Qt codec. The extra reduced-size read applies to MPF primary images with previews.
  - Windows source tests only. Linux, installed packages and full suite were outside this correction.
decisions:
  - Reuse the auxiliary codec check for the primary segment and preserve the original Pillow object for orientation and fingerprints.
  - Bump the pipeline from v4 to v5 to prevent reuse of cached results for damaged images.
next_steps:
  - Independently verify CR-3 from reports/reviews/TASK-004-code.round-1-2.md in a fresh review session.
blocker: null
---

## Changes

The owner requested CR-3 after the previous review verified CR-1 and CR-2. Base b45657c already had pending corrections in the working tree. The prior changes in app/scanning/mpf.py and tests/test_mpf_validation.py are unchanged in this round. See reports/handoffs/TASK-004.round-1-2.md for that work. The framework retained the previous failure message in blocked_reason after reopening.

## Evidence

The public decoder regression removes half the primary scan while preserving EOI and updating the primary size and both subsequent offsets. Pillow loads the damaged segment. The original worker accepted all eight damaged cases, failing to raise SafetyError. The corrected worker raises multiframe_review_required for each and accepts the corresponding intact controls. Cases cover both TIFF orders, MPO and JPEG fallback, with and without preview, with desktop warnings suppressed.

The required suite also checks EXIF orientation and fingerprint equality, auxiliary damage, independent frames and the large plain JPEG. The RAW branch is unchanged. Tests used the TASK-001 interpreter and verified local pytest setup. Scoped git diff --check passed.
