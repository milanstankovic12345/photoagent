---
task: TASK-004
kind: code
reviewer: code-reviewer
model: null
round: 3
verdict: approve
scope_checked:
  - app/scanning/decoder.py
  - app/scanning/mpf.py
  - app/scanning/inspection.py
  - app/services/indexing.py
  - app/services/preview.py
  - app/storage/index.py
  - tests/mpf_fixtures.py
  - tests/test_decoder_and_services.py
  - tests/test_mpf_fixtures.py
  - tests/test_mpf_validation.py
not_checked: ["Linux", "packaged application", "full test suite", "real photographs and licensed RAW sample"]
findings:
  - id: CR-1
    severity: high
    title: Partially decoded auxiliary JPEG accepted
    location: app/scanning/decoder.py:93
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: medium
    title: Large ordinary JPEG loses fingerprints at the dedicated scan budget
    location: app/scanning/mpf.py:344
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-3
    severity: high
    title: Damaged MPF primary produces a successful preview and visual fingerprints
    location: app/scanning/decoder.py:86
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
---

## Findings

All three prior findings are fixed. No additional actionable defects found in the reviewed changes.

### CR-3

The worker now checks the first indexed range with the same bounded JPEG reader as the auxiliary images before returning pixels to the preview and fingerprint paths. Eight public decoder cases reject a half-length primary scan with a preserved end marker and corrected index. Each case also accepts the intact control. They cover both TIFF byte orders, both MPO and JPEG fallback, and both preview modes with desktop warnings suppressed. The separate orientation tests match the primary-only preview and both hashes.

I also removed 43 of 173 compressed bytes from an optimized big-endian synthetic primary, preserving EOI and correcting the size and both following offsets. Public preview returned multiframe_review_required. Two Application scans of that file plus its intact control both reported incomplete and zero pairs. SQLite recorded the error with empty pHash and dHash on each scan. The second scan reused only the intact record and retried the damaged file. The initial probe used an incorrect ScanSummary field name. Repeating with status passed all assertions. Pipeline v5 excludes earlier inspection results.

### CR-1 and CR-2

All eight damaged auxiliary cases were rejected, with intact controls for both auxiliary positions, byte orders and Pillow paths. Both dimension checks and the auxiliary load failure case passed.

The ordinary JPEG larger than 64 MiB retained both reference fingerprints. Reduced-budget tests cover split markers, discontinuous reads, real restart sequences, a wrong restart, concatenation and the distinct inspection limit for MPF. Ambiguous inputs remain ineligible for successful decoding.

## Coverage statement

Compared the working tree to b45657c and checked the prior review, task handoff and scoped git diff --check. Inspected the structural reader, subprocess, RAW branch, EXIF handling, inspection errors and cache lookup. The RAW branch is unchanged. Qt recovery detection depends on warnings from the installed codec. These checks do not detect every possible change to compressed pixels.

Windows source runs with the TASK-001 interpreter and local pytest 9.2.0 per docs/MPF_FIX_VALIDATION.md, synthetic data only. All commands exited 0.

- python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q passed 163, skipped 1 due to the missing licensed RAW fixture.
- python -B -m pytest tests/test_scanning.py -q passed 13, skipped 1 because Windows denied symlink creation (1314).
- python -B -m pytest tests/test_indexing.py -q -k decoder_version_and_corrupt_cache_force_redecode passed 1, deselected 32.

Linux, packaged execution, real photos and the complete regression suite were outside this review.
