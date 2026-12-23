---
task: TASK-003
kind: code
reviewer: code-reviewer
model: null
round: 5
verdict: approve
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
  - Real photographs, licensed RAW sample, full regression suite, Linux and packaged builds
  - Entropy decoding and decoded pixel integrity
findings:
  - id: CR-1
    severity: high
    title: One declared preview range can contain an extra independent JPEG
    location: app/scanning/mpf.py:336
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-2
    severity: high
    title: Contradictory JPEG frame and scan component headers pass as previews
    location: app/scanning/mpf.py:140
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-3
    severity: high
    title: Reordered scan components are accepted despite contradicting the frame
    location: app/scanning/mpf.py:174
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-4
    severity: high
    title: An invalid Huffman table identifier passes the JPEG header check
    location: app/scanning/mpf.py:271
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-5
    severity: high
    title: Contradictory restart marker counts pass even when the primary decodes with corrupted pixels
    location: app/scanning/mpf.py:363
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
  - id: CR-6
    severity: high
    title: An invalid JPEG quantization table passes the header check and can corrupt primary pixels
    location: app/scanning/mpf.py:258
    confidence: 100
    status: fixed
    verified: true
    acceptance_ref: null
---

## Findings

No open findings in the TASK-003 structural classification scope. I independently reproduced the earlier cases in memory with both TIFF byte orders. Every invalid control returned INVALID with zero ranges and restored the initial stream position of 11.

- CR-1. I appended another 100x80 JPEG and extended the final entry to include it. The first EOI now has to coincide with the indexed end at line 336.
- CR-2. Zero sampling, selector 9 and duplicate selector 1 in the final preview fail the frame and scan checks at lines 140 and 174.
- CR-3. Exchanging the last two SOS selectors fails the frame-order check at line 174.
- CR-4. DHT identifier 0x14 in the final preview fails the slot check at line 271.
- CR-5. I inserted DRI before the primary SOS, increasing TIFF fields 54, 74 and 90 by six. For 48 units and no restart markers, intervals 0, 48, 49 and 255 passed. Intervals 1, 2, 7 and 47 failed. A 64x48 preview with five restarts passed at interval 2 and failed at 65535. Lines 153-164, 290-318 and 361-364 compute and check each scan.
- CR-6. Lines 247-260 now check bounded DQT values, and lines 176-183 check the active slot at each scan. I zeroed each of the 64 entries individually in the first DQT of the primary and final preview. Expanding the table to 16 bits with an adjusted segment length and MP offsets failed on 8-bit SOF0 and passed the 12-bit SOF1 header control. Zeroing each expanded value individually then failed. All 512 zero-value cases across the two orders were rejected. The focused tests also covered truncation and a progressive component changing quantizers.

## Coverage statement

Read both untracked Python files directly, the fixture and git diff c4d56ac -- tests/mpf_fixtures.py, fixture callers, existing fixture and decoder/service tests, test isolation and the production frame guard. Reviewed the task, dependency evidence, handoff and round 4 report. The fixture diff whitespace check and framework handoff check passed. The existing decoder still rejects the synthetic MPO. The original task closing note predates the rework. The current handoff reflects the latest validation.

I used project Python 3.14.3 on Windows with Pillow 13.0.0 and the verified local pytest 9.2.0 setup in docs/MPF_FIX_VALIDATION.md.

- python -B -m pytest tests/test_mpf_validation.py tests/test_mpf_fixtures.py -q exited 0 with 118 passed, 0 failed and 0 skipped in 0.73 s.
- python -B -m pytest tests/test_decoder_and_services.py -q exited 0 with 10 passed, 0 failed and 1 skipped in 4.18 s. test_valid_raw_asset requires a licensed sample.
- Independent tests above exited 0. All 500 additional Pillow controls passed across both byte orders, RGB subsampling modes 0 through 2, grayscale, CMYK, five sizes, sequential and progressive scans, and five restart intervals.
- Adding 128 large APP1 segments increased bytes read by exactly 512 in both controls. Optimized input rose from 1725 to 2237 and default input from 2161 to 2673.

This review covers structural checks. Compressed pixel integrity, exact positions of restarts among encoded units, real images, the licensed RAW case, full regression, Linux, installer and packaged runtime remain unverified. The 12-bit control exercises only headers. The 64 MiB scan budget and restricted MP layout may reject some inputs.
