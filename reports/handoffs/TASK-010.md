---
task: TASK-010
agent: devops-engineer
model: null
attempt: 0
status: done
summary: Removed the GitHub workflow that invoked the ignored local agent runtime. Windows CI stays unchanged.
files_modified:
  - .github/workflows/agent-framework.yml
tests:
  - cmd: node .agent-framework/runtime/scripts/ci-check.mjs
    exit_code: 0
    summary: Tasks valid and gates pass for completed tasks.
  - cmd: git diff --exit-code HEAD -- .github/workflows/windows-python.yml
    exit_code: 0
    summary: No differences from bc69520.
  - cmd: git diff --check HEAD -- .github/workflows
    exit_code: 0
    summary: No errors in the workflow diff.
unresolved: []
risks: ["Existing branch rules requiring gate would need separate attention if configured."]
decisions: ["The owner chose option A and local validation is preserved."]
next_steps: ["Review code and security independently before publication."]
blocker: null
---

## What changed
Removed the workflow referencing .agent-framework/runtime/scripts/ci-check.mjs, which is absent from the Git tree at bc69520.

## Evidence
The workflow directory now contains only windows-python.yml. The diff removes 14 lines from one workflow. No Python tests or remote runs were triggered during local validation.

## Notes for the next session
Rollback by restoring .github/workflows/agent-framework.yml from bc69520. It would still require a runtime in CI. Framework reports are separate from the workflow change.
