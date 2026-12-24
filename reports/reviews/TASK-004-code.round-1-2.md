---
task: TASK-004
kind: code
reviewer: code-reviewer
model: null
round: 2
verdict: block
scope_checked:
  - app/scanning/decoder.py
  - app/scanning/mpf.py
  - app/scanning/inspection.py
  - app/services/indexing.py
  - app/storage/index.py
  - tests/test_mpf_fixtures.py
  - tests/test_mpf_validation.py
  - tests/test_decoder_and_services.py
not_checked: ["Linux", "packaged runtime", "full regression suite", "licensed RAW sample"]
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
    location: app/scanning/mpf.py:337
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-3
    severity: high
    title: A damaged MPF primary produces a successful preview and visual fingerprints
    location: app/scanning/decoder.py:86
    confidence: 100
    status: open
    verified: true
    acceptance_ref: null
---

## CR-3. Incomplete primary JPEG accepted

The integrity check visits result.segments[1:] and returns. Pillow subsequently decodes the primary for display and matching. If its decoder recovers missing scan data, public decode() returns a preview and both hashes from the recovered pixels. The indexing path can store those hashes as a successful inspection.

I compared each intact synthetic make_mpf() container to the same container with the last 200 of 400 primary entropy bytes missing. Its EOI and both auxiliary JPEGs were intact. I adjusted the primary length and both secondary offsets by the removed length. Public decode() succeeded in all four cases across both TIFF byte orders and both Pillow paths (MPO and JPEG fallback). Each damaged preview, pHash and dHash differed from its intact control.

Apply the worker's codec recovery check to the bounded primary segment of accepted primary-with-previews containers before releasing fingerprints. Retain the original EXIF and frame handling. Add a public decoder regression with an intact control, and invalidate cached successful inspections made with the previous behavior.

## Earlier findings

CR-1 verified. All eight auxiliary cases passed through public decode(), including intact controls, both auxiliary positions, both byte orders and the JPEG fallback with desktop warnings suppressed.

CR-2 verified. The large seeded 5120 by 3840 plain JPEG regression exceeded 64 MiB and produced both hashes matching the independent full-resolution Pillow control. The tests also distinguish an exhausted MPF budget and reject concatenated images at reduced budget.

## Coverage

Compared the scoped corrections with b45657c and the previous review. Traced frame acceptance, the streaming marker reads, preview and fingerprint generation, and propagation into the SQLite cache. The handoff and scoped git diff --check passed. Used the project Windows interpreter with the locally verified pytest setup.

- python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q returned 0 with 155 passed and 1 licensed RAW sample skipped.
- python -B -m pytest tests/test_scanning.py -q returned 0 with 13 passed and 1 directory symlink test skipped for missing Windows privilege.
- python -B -m pytest tests/test_indexing.py -q -k decoder_version_and_corrupt_cache_force_redecode returned 0 with 1 passed and 32 deselected.
- The separate primary-image comparison used synthetic inputs in a temporary directory. Full regression, Linux and packaged execution were outside this review.
