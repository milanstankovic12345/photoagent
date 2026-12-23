---
task: TASK-003
kind: code
reviewer: code-reviewer
model: null
round: 1
verdict: block
scope_checked:
  - app/scanning/mpf.py
  - tests/mpf_fixtures.py
  - tests/test_mpf_validation.py
  - tests/test_mpf_fixtures.py
  - tests/conftest.py
  - tests/test_decoder_and_services.py
  - app/scanning/decoder.py
  - tasks/TASK-003-mpf-validation.md
not_checked:
  - Full suite, Linux, installed runtime and packaging
  - Real photographs and licensed RAW samples
findings:
  - id: CR-1
    severity: high
    title: One declared preview range can contain an extra independent JPEG
    location: app/scanning/mpf.py:175
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Contradictory JPEG frame and scan component headers pass as previews
    location: app/scanning/mpf.py:172
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
---

## Findings

### CR-1 - A declared range can span two images (High, confidence 100)

**Location** `app/scanning/mpf.py:175-178`, after the first start-of-scan marker.

**Impact** The classifier returns `PRIMARY_WITH_PREVIEWS` for four separate images with only three MP entries. Seeking directly to the declared end proves that an EOI exists there. It leaves the actual end of the indexed image unchecked. A caller relying on these ranges would miss an independent photograph. The current decoder remains disconnected.

**Reproduction** Start with `bytearray(make_mpf(big_endian=big))`. Append a 100x80 red JPEG created with Pillow. Increase just the third entry's size by the appended length using the corresponding byte order (uint32 at TIFF base + 86, where the base follows `MPF\0`). The classifier extends the last range from [2044, 3169) to [2044, 3938) and still permits it. Pillow loads the extended range as the original 64x48 preview and the bytes starting at 3169 as a separate red 100x80 image. Both byte orders reproduced this result. The existing trailing-data test leaves the declared size unchanged.

**Recommended fix** Verify that the first structural EOI of each indexed JPEG coincides with its declared end. Use a bounded JPEG marker walk through scan data that respects byte stuffing, restart markers and additional scans. Keep seeking over unrelated metadata. If the inspection budget cannot establish the boundary, return `INVALID` with no ranges. Add a regression for the adjusted size in both byte orders, and retain the large-metadata read limit.

### CR-2 - Invalid component descriptors pass header checks (High, confidence 100)

**Location** `app/scanning/mpf.py:161-175`. The frame and scan branches check counts and lengths but skip the component records.

**Impact** A structurally invalid preview is permitted even when the scan references a component absent from the frame. This contradiction is visible in the header before any compressed data is read.

**Reproduction** In a fresh `data = bytearray(make_mpf())`, set `data[data.rindex(b"\xff\xda") + 5] = 9` to replace the first scan selector in the last preview. Separately, try setting the selector at SOS + 7 to 1 (duplicate), or setting SOF0 + 11 to zero (zero sampling factors). All three cases return `PRIMARY_WITH_PREVIEWS` in both byte orders. Pillow's `Image.load()` on the last segment raises `OSError` for each mutation. The unchanged segment loads successfully.

**Recommended fix** Record the component IDs and validate sampling factors in the SOF descriptors. Check that every SOS selector is unique within its scan and belongs to the frame. Reject unsupported or inconsistent headers with empty ranges. Add negative tests for these single-field changes and retain a valid control.

## Coverage statement

Compared the scoped diff with c4d56ac and read the two untracked files and ignored task record directly. Checked the dependency evidence, synthetic generator, test isolation, production call sites and decoder frame guard. The only classifier callers found are tests. Task validation, handoff validation and the scoped Git whitespace check passed.

Reran on Windows with project Python 3.14.3, Pillow 13.0.0 and the verified local pytest 9.2.0 setup from docs/MPF_FIX_VALIDATION.md.

- `python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q` exited 0 with 56 passed, 0 failed, 0 skipped in 0.49 s.
- `python -B -m pytest tests/test_decoder_and_services.py -q` exited 0 with 10 passed, 0 failed, 1 skipped in 4.29 s. No licensed RAW sample for test_valid_raw_asset.
- Separate in-memory Python probes reproduced both findings using synthetic JPEGs in both TIFF byte orders. These cases are absent from the passing test suite.

I did not run the full suite, Linux, installed runtime, packaging or real-camera checks. Decoder integration is outside TASK-003.
