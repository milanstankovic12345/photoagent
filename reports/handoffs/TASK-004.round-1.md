---
task: TASK-004
agent: implementer
model: null
attempt: 0
status: done
summary: Integrated strict JPEG/MPF classification and bounded auxiliary decoding in the isolated worker. Bumped the index pipeline version.
files_modified:
  - app/scanning/decoder.py
  - app/services/indexing.py
  - tests/test_mpf_fixtures.py
  - tasks/TASK-004-jpeg-decoder.md
tests:
  - cmd: python -B -m pytest tests/test_decoder_and_services.py tests/test_mpf_fixtures.py tests/test_mpf_validation.py -q
    exit_code: 0
    summary: 142 passed, 0 failed, 1 skipped in 9.73 s. No licensed valid RAW fixture.
unresolved: []
risks:
  - The strict TASK-003 parser and its 64 MiB scan budget apply to JPEG inputs, including plain JPEG. Unsupported layouts can require review.
  - Synthetic Windows source tests only. Camera samples and packaged runtime validation belong to later tasks.
decisions:
  - Read each auxiliary through a Pillow ContainerIO range on the same open file, preserving the primary image object and its EXIF state across validation.
next_steps:
  - Independent code review in a fresh session.
blocker: null
---

## What changed

The worker applies the MPF classifier to both Pillow JPEG and MPO, then checks each approved auxiliary's dimensions and loads its pixels. The returned format is Pillow's actual format. The existing preview, orientation and fingerprint operations consume only the primary. Pipeline v2 invalidates earlier fingerprints. The RAW branch and parent timeout/cancellation logic are unchanged.

## Evidence

Base c4d56ac. Project Python 3.14.3, Pillow 13.0.0, verified pytest 9.2.0 cache from docs/MPF_FIX_VALIDATION.md. Before implementation, python -B -m pytest tests/test_mpf_fixtures.py -q --tb=short exited 1 (6 failed, 7 passed). The worker rejected the valid MPO and accepted five unapproved fallback files. Initial green validation had 137 passed and 1 skipped. Adding five non-fallback rejection cases gave the final totals above. Tests compare the full public result against an oriented standalone JPEG and exercise auxiliary load failure and both dimension bounds.

## Notes for the next session

The classifier and its tests were already pending from approved TASK-003. Review the three scoped source/test diffs and the ignored task completion record. No real photo, installer or Linux check was run.
