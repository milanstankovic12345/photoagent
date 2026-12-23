---
task: TASK-003
kind: code
reviewer: code-reviewer
model: null
round: 3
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
  - Full suite, Linux, installer and packaged runtime
  - Real photographs, licensed RAW assets and complete entropy validation
findings:
  - id: CR-1
    severity: high
    title: One declared preview range can contain an extra independent JPEG
    location: app/scanning/mpf.py:292
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Contradictory JPEG frame and scan component headers pass as previews
    location: app/scanning/mpf.py:137
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-3
    severity: high
    title: Reordered scan components are accepted despite contradicting the frame
    location: app/scanning/mpf.py:157
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-4
    severity: high
    title: An invalid Huffman table identifier passes the JPEG header check
    location: app/scanning/mpf.py:230
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-5
    severity: high
    title: Contradictory restart marker counts pass even when the primary decodes with corrupted pixels
    location: app/scanning/mpf.py:336
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
---

## Findings

### CR-5 (High, confidence 100, open)

At app/scanning/mpf.py:333-336 the reader retains only whether the restart interval is positive. Lines 249-274 check marker order but accept zero restart markers when the header requires 47, as well as five when the header requires zero. This contradiction is visible in the JPEG structure without decompressing any image data. Pillow loads the resulting primary without an exception and produces visibly different RGB data. A future caller selecting the primary could generate an incorrect preview and visual hashes. The production decoder remains disconnected.

Reproduced on both TIFF byte orders. Start with bytearray(make_mpf(big_endian=big)). Record the TIFF base immediately after MPF and the null byte. Insert FF DD 00 04 00 00 immediately before the first FF DA at position s. Increase the uint32 fields at TIFF offsets 54, 74 and 90 by six using the TIFF byte order. This control declares restart interval zero. Set only data[s+5] to 1. Both inputs return PRIMARY_WITH_PREVIEWS and three identical ranges. Pillow loads each as a 128x96 three-frame MPO. Comparing the decoded primary bytes shows 27888 changed bytes out of 36864. The scan has 48 interleaved minimum coded units and no restart markers. Fresh Pillow encodings with restart_marker_blocks set to 0, 1, 2 and 48 yielded 0, 47, 23 and 0 markers respectively.

The reverse case also reproduces on the last preview. Encode the 64x48 preview with restart_marker_blocks=2, update its declared length and replace FF DD 00 04 00 02 with FF DD 00 04 FF FF. Five restart markers remain in a scan of only 12 minimum coded units. Classification still permits the preview and 6913 decoded bytes change.

Keep the numeric DRI value and enough SOF geometry to derive each scan's minimum coded unit count for interleaved and single-component scans. Count the RST markers during the existing bounded scan walk. Require zero for a zero interval and (units - 1) // interval otherwise. Reject a mismatch without returning any ranges. Cover both TIFF orders, missing and excess markers, and valid progressive scans. This check requires no additional scan reads.

### Confirmed fixes

- CR-1. Appending an independent red 100x80 JPEG to the last preview and increasing its declared length now returns INVALID. The reader compares the first structural EOI to the declared end at line 292.
- CR-2. Setting last SOF0 + 11 to zero, SOS + 5 to 9 or SOS + 7 to 1 independently now returns INVALID. Lines 137-148 and 154-160 enforce sampling and component consistency.
- CR-3. Swapping final SOS + 7 and + 9 now yields INVALID. Line 157 checks the ordered subset of frame selectors.
- CR-4. Setting last DHT + 4 to 0x14 now yields INVALID. Lines 221-247 validate each table definition and lines 172-175 check references.

I repeated each prior reproduction independently in memory in both byte orders. All rejected cases returned empty ranges. The unmodified controls returned three ranges and the last preview loaded at 64x48.

## Coverage statement

Read both untracked Python files, the fixture diff from c4d56ac, task, dependency evidence, previous review, handoff, fixture callers, isolation, tests and decoder frame guard. Task validation, handoff check and git diff --check c4d56ac -- tests/mpf_fixtures.py passed. The unchanged production decoder still rejects the synthetic MPO. The report is the only review write.

Windows project Python 3.14.3 with Pillow 13.0.0 and verified local pytest 9.2.0 cache per docs/MPF_FIX_VALIDATION.md.

- python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q exited 0 with 98 passed, 0 failed and 0 skipped in 0.62 s.
- python -B -m pytest tests/test_decoder_and_services.py -q exited 0 with 10 passed, 0 failed and 1 skipped in 4.05 s. No licensed RAW sample for test_valid_raw_asset.
- Independent synthetic probes confirmed CR-1 through CR-5 and measured 1777 to 2289 bytes read for standard JPEG and 1341 to 1853 for optimized JPEG when adding over 8 MiB of APP1. Both overheads were 512 bytes in both byte orders.

No real photographs, licensed RAW assets, complete entropy validation, full regression suite, Linux, installer or packaged application checks.
