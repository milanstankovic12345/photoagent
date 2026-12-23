---
task: TASK-004
kind: code
reviewer: code-reviewer
model: null
round: 1
verdict: block
scope_checked:
  - app/scanning/decoder.py
  - app/scanning/mpf.py
  - app/scanning/inspection.py
  - app/services/indexing.py
  - tests/test_mpf_fixtures.py
  - tests/test_mpf_validation.py
  - tests/test_decoder_and_services.py
not_checked: ["licensed RAW sample", "Linux", "packaged runtime", "full regression suite"]
findings:
  - id: CR-1
    severity: high
    title: The worker accepts a partially decoded auxiliary JPEG
    location: app/scanning/decoder.py:48
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
  - id: CR-2
    severity: medium
    title: An ordinary single-image JPEG loses fingerprints when the MPF scan budget is exhausted
    location: app/scanning/decoder.py:35
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
---

## Findings

### CR-1. A damaged preview passes the public decoder

Pillow can return pixels after recovering from an incomplete JPEG scan. The worker treats a successful auxiliary.load() as sufficient evidence to accept the container. The existing test at tests/test_mpf_fixtures.py:81 checks the case where Pillow raises an exception.

Using make_mpf() in each TIFF byte order, I shortened the last preview's scan data from 500 bytes to 250, retained its end marker and set its MP entry size to its actual length. The decoded preview differed from the intact control within pixel bounds (0, 15, 64, 48). Public decode() returned MPO, 128 by 96, and a primary fingerprint in both cases. The original primary was intact. This misses the task requirement to reject damaged auxiliary views.

Add this real-byte case to the public decoder tests. Require a JPEG integrity check inside the existing worker that detects premature end of coded data or decoder recovery for each approved auxiliary. Preserve the byte ranges, resource limits and ordinary valid controls.

### CR-2. The MPF inspection limit also changes ordinary JPEG support

A Pillow-generated, single-frame RGB JPEG at 5120 by 3840, quality 100, subsampling 0, using seeded NumPy noise (seed 4), occupied 80,760,877 bytes. With the same interpreter and dependencies, the worker from c4d56ac produced both fingerprints. Current decode(preview=False) returned multiframe_review_required. The image is below the 100-million-pixel limit and contains no MP index. The 64 MiB compressed-scan budget at app/scanning/mpf.py:46 applies to all JPEG inputs. Index extraction records a decode error and empty fingerprints in this case.

Preserve an explicit budget-exhausted result so callers can distinguish an inspection limit from evidence of multiple frames. Add a plain-JPEG boundary regression, and preserve baseline support where a single image can be established within the agreed resource limits. The handoff acknowledges the limit. Any change to the resource policy needs a product decision. Treat an unresolved classification as requiring review.

## Coverage statement

Reviewed the diff from c4d56ac, both JPEG/MPO paths, bounded auxiliary reads, EXIF and preview handling, subprocess cancellation and timeout, RAW branch, negative fixtures, pipeline version and its cache lookup. The task handoff and scoped git diff whitespace checks passed.

The project Python on Windows ran python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q with the documented local pytest setup. Exit 0, 142 passed, 0 failed, 1 skipped in 10.00 s. The skipped RAW test requires a licensed sample. Passing tests include primary preview and hash equality in both Pillow format paths, independent MPO rejection, size limits and animated WebP rejection. The two additional temporary synthetic probes above ran separately and demonstrated the reported defects. The full suite, Linux, the packaged runtime and a licensed RAW sample were outside this review.
