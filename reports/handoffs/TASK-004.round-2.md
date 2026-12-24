---
task: TASK-004
agent: implementer
model: null
attempt: 1
status: done_with_concerns
summary: Corrected CR-1 and added eight public decoder regressions. Pipeline v3 invalidates previous cached results.
files_modified:
  - app/scanning/decoder.py
  - app/services/indexing.py
  - tests/test_mpf_fixtures.py
  - tasks/TASK-004-jpeg-decoder.md
tests:
  - cmd: python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q
    exit_code: 0
    summary: 150 passed, 0 failed, 1 skipped in 20.12 s. No licensed RAW sample.
  - cmd: python -B -m pytest tests/test_indexing.py -q -k decoder_version_and_corrupt_cache_force_redecode
    exit_code: 0
    summary: 1 passed, 32 deselected. Changed pipeline forces another decode.
unresolved: ["Medium CR-2 remains open. This revision addresses CR-1 only."]
risks: ["Additional bounded decoding work for MPF auxiliary views.", "Full suite, Linux and packaged runtime were not exercised."]
decisions: ["Use the existing Qt JPEG plugin in the disposable worker to detect decoder recovery. Include PySide6 in cache versioning."]
next_steps: ["Independent re-review of CR-1 against reports/reviews/TASK-004-code.round-1.md."]
blocker: null
---

## What changed

The worker reads each auxiliary through the same bounded region after Pillow loads it. It rejects a null image or a JPEG decoder warning during the second read. It produces a reduced-size bitmap for the additional check. The worker enables the relevant warning categories before Qt initialization. The original primary still provides the preview and hashes. A cache populated by pipeline v2 must be refreshed.

## Evidence

Base b45657c. Before the fix, python -B -m pytest tests/test_mpf_fixtures.py -q -k incomplete_auxiliary --tb=line exited 1 with 8 failed and 19 deselected. All eight failures said DID NOT RAISE SafetyError. The red and green runs used the Windows project interpreter and the verified local pytest setup in docs/MPF_FIX_VALIDATION.md. All eight new cases call public decode() on both an intact control and a version with half an auxiliary scan missing. EOI and the MP index sizes and offsets are consistent. Pillow alone loads the damaged auxiliary. Coverage includes both auxiliary positions, both TIFF byte orders, MPO and JPEG fallback, the preview and index entry points, and inherited logging rules that disable warnings.

Additional synthetic 128 by 96 RGB controls used sequential, progressive and progressive-with-restarts JPEG compression. All three valid files decoded. Shortening the final coded interval by 25198, 793 and 9 bytes respectively caused the public worker to reject all three. The stored segments were each over 16 KiB. The scoped git diff whitespace check passed.

## Notes for independent review

The JPEG warning hook follows Qt's JPEG plugin implementation in src/plugins/imageformats/jpeg/qjpeghandler.cpp (my_output_message). This validates decoder-reported corruption. A change that still forms a valid JPEG has no intrinsic reference pixels for comparison. CR-2 concerns the separate plain JPEG inspection budget.

