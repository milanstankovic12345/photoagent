---
task: TASK-003
kind: code
reviewer: code-reviewer
model: null
round: 4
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
  - Full regression suite, Linux, installer and packaged runtime
  - Real photographs, licensed RAW assets and entropy decoding correctness
findings:
  - id: CR-1
    severity: high
    title: One declared preview range can contain an extra independent JPEG
    location: app/scanning/mpf.py:313
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Contradictory JPEG frame and scan component headers pass as previews
    location: app/scanning/mpf.py:138
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-3
    severity: high
    title: Reordered scan components are accepted despite contradicting the frame
    location: app/scanning/mpf.py:172
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-4
    severity: high
    title: An invalid Huffman table identifier passes the JPEG header check
    location: app/scanning/mpf.py:248
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-5
    severity: high
    title: Contradictory restart marker counts pass even when the primary decodes with corrupted pixels
    location: app/scanning/mpf.py:340
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-6
    severity: high
    title: An invalid JPEG quantization table passes the header check and can corrupt primary pixels
    location: app/scanning/mpf.py:353
    confidence: 100
    status: open
    verified: false
    acceptance_ref: null
---

## Findings

### CR-6 (High, confidence 100, open)

At app/scanning/mpf.py lines 345-355, the reader seeks over every quantizer and retains only the table identifier. Lines 124-126 and 174-175 cannot detect a precision mismatch. Both defects are in the JPEG marker headers covered by step 4 and can be detected without decompressing pixels. [JPEG T.81 section B.2.4.1 and Table B.4](https://www.w3.org/Graphics/JPEG/itu-t81.pdf#page=44) require nonzero quantization values and prohibit 16-bit quantization for 8-bit samples.

Reproduced in both TIFF byte orders using only the synthetic fixture. Take data = bytearray(make_mpf(big_endian=big)), find the first FF DB marker at p, and change data[p + 5] from 3 to 0. All lengths, offsets and compressed scans remain intact. classify_mpf(BytesIO(data)) still returns PRIMARY_WITH_PREVIEWS with all three ranges. Pillow 13.0.0 loads the primary without an exception. Comparing its tobytes() with the control shows 34196 changed bytes out of 36864. The last preview also passes with a zero first quantizer. The classifier could admit a damaged primary for preview and visual hashing once integrated. The current production decoder remains disconnected.

Also verified a referenced 16-bit table with an 8-bit SOF0 frame. Starting from the intact fixture, expand the first DQT by encoding its 64 values as big-endian unsigned shorts. Set the segment length to 131 and table header to 0x10. Increase TIFF fields 54, 74 and 90 by 64 for a primary edit or field 86 for the last preview instead. Both variants pass in both TIFF byte orders.

Read the 64 bounded values in each DQT using the indicated precision, rejecting zero values and truncated tables. Keep each slot's precision and check the selected table against the frame's sample precision when processing SOS. Add both byte orders and valid controls to the header tests. Retain the independent APP1 overhead and metadata bounds. Reading the six synthetic 8-bit tables adds 384 bytes. Account for that known fixed cost in the optimized total read check, whose current 1853 bytes would become 2237.

### Confirmed fixes

Independent in-memory reproductions for both TIFF byte orders returned INVALID, no ranges and restored the caller position in each negative case.

- CR-1. Appending a 100x80 independent red JPEG to the last preview and increasing its declared length now fails the first EOI check at line 313.
- CR-2. A zero final SOF0 sampling factor, unknown final SOS selector 9 or duplicate selector 1 now fails the component checks at lines 138-141 and 172.
- CR-3. Exchanging the last two SOS selectors now fails the frame-order check at line 172.
- CR-4. Setting the last DHT identifier to 0x14 now fails the slot check at line 248.
- CR-5. A DRI immediately before the primary SOS with adjusted TIFF fields 54, 74 and 90 now accepts 0, 48, 49 and 255 and rejects 1, 2, 7 and 47 when the primary has 48 units and no restart markers. A last preview with five restart markers passes for interval 2 and fails for 65535. Lines 151-162, 267-295, 338-341 and 356-359 derive, enforce and reset the expected count per scan.

## Coverage statement

Read the untracked classifier and tests directly, fixture diff against c4d56ac and whole fixture, task and dependency evidence, previous review and handoff, test isolation, fixture callers and decoder frame guard. Git diff whitespace check for the fixture and framework handoff check passed. The production guard still rejects the synthetic MPO.

Windows project Python 3.14.3, Pillow 13.0.0 and verified local pytest 9.2.0 per docs/MPF_FIX_VALIDATION.md.

- python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q exited 0 with 111 passed, 0 failed and 0 skipped in 0.67 s.
- python -B -m pytest tests/test_decoder_and_services.py -q exited 0 with 10 passed, 0 failed and 1 skipped in 4.04 s. No licensed RAW fixture for test_valid_raw_asset.
- Independent synthetic probes covered CR-1 through CR-6. All 960 valid Pillow restart controls passed across two TIFF byte orders, five mode and sampling layouts, six sizes, sequential and progressive scans and eight intervals.

No real photographs, licensed RAW sample, full regression suite, entropy validation, Linux, installer or packaged runtime checks.
