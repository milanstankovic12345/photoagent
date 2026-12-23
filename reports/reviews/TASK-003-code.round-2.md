---
task: TASK-003
kind: code
reviewer: code-reviewer
model: null
round: 2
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
  - Full suite, Linux, packaged runtime and installer
  - Real photographs, licensed RAW samples and entropy decoding
findings:
  - id: CR-1
    severity: high
    title: One declared preview range can contain an extra independent JPEG
    location: app/scanning/mpf.py:248
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Contradictory JPEG frame and scan component headers pass as previews
    location: app/scanning/mpf.py:134
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-3
    severity: high
    title: Reordered scan components are accepted despite contradicting the frame
    location: app/scanning/mpf.py:147
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
  - id: CR-4
    severity: high
    title: An invalid Huffman table identifier passes the JPEG header check
    location: app/scanning/mpf.py:292
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
---

## Findings

### CR-1 (High, confidence 100, fixed)

Appending an independent red 100x80 JPEG to the third entry and increasing the declared size at TIFF base + 86 previously obscured the extra photograph. The bounded scan walk at app/scanning/mpf.py:207-232 now reaches the first EOI and lines 248-251 reject the mismatched end. Confirmed INVALID with no ranges for both byte orders.

### CR-2 (High, confidence 100, fixed)

The original absent selector, repeated selector and zero sampling factor cases previously allowed unreadable previews. In separate fresh fixtures, setting final SOS + 5 to 9, SOS + 7 to 1 or SOF0 + 11 to 0 now yields INVALID and no ranges in both byte orders. Lines 134-149 check sampling, component membership and uniqueness. Unmodified controls still load.

### CR-3 (High, confidence 100, open)

At app/scanning/mpf.py:147-149, converting the selectors directly to a set loses their order. Start with data = bytearray(make_mpf(big_endian=big)). Set sos = data.rindex(bytes.fromhex("ff da")). Swap data[sos+7] and data[sos+9]. The frame still declares 1,2,3 while the scan declares 1,3,2. The two swapped components use identical table selectors. In both byte orders classify_mpf returns PRIMARY_WITH_PREVIEWS and three ranges, although Pillow Image.load() on the last preview raises OSError for a broken data stream. This permits an unreadable preview under the proposed header checks.

Keep the original selector sequence and verify that it is an ordered subsequence of the component IDs as declared in the SOF. Retain uniqueness and membership checks. Add both byte orders to regression tests and retain positive progressive and sequential controls.

### CR-4 (High, confidence 100, open)

At app/scanning/mpf.py:292-294, the reader skips the entire DHT payload, including its header. On a fresh fixture in each byte order, set data[data.rindex(bytes.fromhex("ff c4")) + 4] = 0x14. The last AC table now declares slot 4, beyond even the supported extended range 0 through 3. The scan still selects AC table 1. The classifier permits all three ranges, and Pillow Image.load() raises OSError on the final preview. The original preview loads at 64x48. This is a header contradiction detectable without decoding entropy data.

Walk each bounded DHT segment, check table class and identifier, use the 16 code counts to bound and skip symbols, and check applicable SOS table references against definitions. Cover an invalid slot in both byte orders. Keep the existing metadata and scan budgets.

## Coverage statement

Compared the generator to c4d56ac and read both untracked Python files, the task, dependency evidence, handoff and earlier review directly. Checked test isolation, fixture callers and the unchanged decoder frame guard. The production decoder remains disconnected. Task validation, reports.mjs check handoff TASK-003 and git diff --check c4d56ac -- tests/mpf_fixtures.py passed.

Reran on Windows with the project Python 3.14.3, Pillow 13.0.0 and verified local pytest 9.2.0 setup in docs/MPF_FIX_VALIDATION.md.

- python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q exited 0 with 80 passed, 0 failed, 0 skipped in 0.54 s.
- python -B -m pytest tests/test_decoder_and_services.py -q exited 0 with 10 passed, 0 failed, 1 skipped in 4.04 s. No licensed RAW sample for test_valid_raw_asset.
- Separate in-memory Python probes confirmed the four results above for both TIFF byte orders. CR-3 and CR-4 are absent from the passing suite.

No full suite, Linux, packaged runtime, installer, real photographs, licensed RAW or complete entropy validation. Only synthetic data was used.
