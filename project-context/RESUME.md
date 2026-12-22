# Resume PhotoAgent

## Start in the repository root

Read the tail of reports/progress.md first. Run these read-only checks for
task work. Use the latest entry's commit to identify intervening changes.

    git status -sb
    git log -3 --oneline
    git diff --name-status HEAD
    node .agent-framework/runtime/scripts/tasks.mjs validate
    node .agent-framework/runtime/scripts/tasks.mjs status
    node .agent-framework/runtime/scripts/tasks.mjs batches

Git shows tracked edits and untracked paths. Local tasks and framework
files are ignored. If Node, the framework or tasks are missing, report the
gap and recover the existing local setup before resuming the queue.
An empty queue in another clone does not establish completion.

## Choose the next action

- Follow the current request. Check in_progress, review and blocked work
  before selecting a new task. For review use a fresh independent session.
- YAML and framework output determine state and dependencies. Only batches
  identifies runnable work. Execute one authorized task per session.
- Read its scope, acceptance and validation, the required predecessor
  results and relevant reports/handoffs/TASK-NNN.md or reports/reviews/
  entries. Load only relevant sections of project-context/project-profile.md.
- If the log is stale or a session ended abruptly, compare the recorded
  base with HEAD and inspect scoped diffs and new files. Preserve unknown
  edits. Recheck uncertain results before relying on them.

## JPEG/MPF reference point at c93adbd

README.md describes a v2.5 development candidate. The installer work is
in 34268dd. The local plan in tasks/README.md covers eight JPEG/MPF tasks and a RAW
follow-up. Hyphenated IDs such as TASK-009 are distinct from historical
entries such as Task009 in docs/CHANGELOG.md.

- TASK-001 and TASK-002 cover environment, reproduction and synthetic data.
  Start at tasks/TASK-001-mpf-reproduction.md and tests/test_decoder_and_services.py.
- TASK-003 and TASK-004 cover MPF validation and decoding. At this baseline
  app/scanning/decoder.py::_decode rejects n_frames != 1. The reported
  three-image case still needs reproduction. Preserve multi-image safeguards.
- TASK-005 covers integration and app/services/indexing.py::pipeline_version.
  TASK-006 covers EN/SR messages. TASK-007 and TASK-008 cover packaged
  smoke tests and release evidence. Consult docs/RELEASE.md for release work.
- TASK-009 follows TASK-008. See tasks/TASK-009-raw-decoding-validation.md
  and tests/test_decoder_and_services.py::test_valid_raw_asset. Keep the
  synthetic DNG and corrupt RAW tests separate from the manual, read-only
  check on an approved camera sample. Record both outcomes in docs/TESTING.md.

## Record a checkpoint

The orchestrator appends one line with the framework progress command.
Replace the example fields with verified facts. Keep the latest checkpoint
self-contained and link to the full handoff for details.

    node .agent-framework/runtime/scripts/reports.mjs progress "ID | state | base SHA | changed paths and decision | checks run or skipped | blocker | next action and evidence path"

Include pending edits even without a commit. Never log secrets, private
photo names or personal paths. Keep formal handoffs and reviews in the
framework. A progress entry does not change status or satisfy a review.
Update this guide only when the workflow or project map changes within
authorized scope.
