---
task: TASK-006
agent: implementer
model: null
attempt: 0
status: blocked
summary: The public decoder returns identical detail for independent MPF images and an invalid MP index. The permitted Qt mapper receives no classification to translate.
files_modified:
  - tasks/TASK-006-mpf-messages.md
tests:
  - cmd: python -B -m tools.build_translations
    exit_code: 0
    summary: Generated 480 finished translations in each language.
  - cmd: python -B -m tools.build_translations --check
    exit_code: 0
    summary: TS and JSON matched for all 480 entries in each language.
  - cmd: python -B -m pytest tests/test_localization.py -q
    exit_code: 1
    summary: 9 passed, 1 failed, 0 skipped in 65.44 s. The explicit safety-error coverage test detected missing mpf_inspection_limit.
unresolved:
  - Supply distinct decoder reasons for MULTI_IMAGE and INVALID, translate them and cover their fallback.
  - Add the missing inspection-limit translation in both languages.
risks:
  - A common translation could mislabel a valid multi-image photograph as damaged.
decisions:
  - Stopped at the scope boundary specified in the task. Restored the build-only timestamp and line-ending changes after verifying their diff.
next_steps:
  - Authorize app/scanning/decoder.py in task scope so the existing classification survives the worker boundary.
blocker: app/scanning/decoder.py discards both MPF reasons before the first permitted UI mapping point.
---

## Evidence

Base dbee61c. Used the TASK-001 Windows interpreter, Python 3.14.3, Pillow 13.0.0 and PySide6 6.12.0. The pytest run used the documented local cache and Qt offscreen. All required commands ran.

A temporary JPEG created with make_mpf('independent') classified as MULTI_IMAGE. Replacing its synthetic bytes with make_mpf('bad_offset') produced INVALID. Both public decode() calls raised the literal detail "SafetyError: multiframe_review_required". Both calls to error_text(detail).translated('en') returned "Action unfinished. Review details and retry after resolving the cause."

_check_frames uses one SafetyError for both kinds. The worker serializes its type and message. The existing Qt error_text selects the text before the first colon, and the error dialog retains the complete detail. That detail contains no distinguishing information. No application or test changes remain. Distinct EN/SR messages and fallback were not implemented or visually verified. No independent review was requested for this blocked handoff.
