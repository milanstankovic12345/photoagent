# Bootstrap report

Mode: apply · Generator: project-kickstarter bootstrap 0.2.0 · Source hash: fafdb338fdc36404

## Discovery

Languages: Python, TypeScript, Shell, PowerShell · Frameworks: pytest · Tests: 27 files · CI: github-actions · UI: no

## Agents

Enabled:
- `architect` — codebase large enough for architecture work (>= 300 files) [rule scale]
- `architecture-reviewer` — codebase large enough for architecture work (>= 300 files) [rule scale]
- `code-reviewer` — core agent (always enabled)
- `dependency-auditor` — dependency manifests present [rule deps]
- `devops-engineer` — CI, containers or IaC detected [rule delivery]
- `docs-writer` — core agent (always enabled)
- `implementer` — core agent (always enabled)
- `improvement-analyst` — core agent (always enabled)
- `orchestrator` — core agent (always enabled)
- `performance-engineer` — codebase large enough for architecture work (>= 300 files) [rule scale]
- `planner` — core agent (always enabled)
- `project-discoverer` — core agent (always enabled)
- `refactoring-engineer` — codebase large enough for architecture work (>= 300 files) [rule scale]
- `security-reviewer` — core agent (always enabled)
- `test-engineer` — core agent (always enabled)

Omitted (no project signal):
`backend-engineer`, `frontend-engineer`, `database-engineer`, `integration-engineer`, `threat-modeler`, `security-tester`, `ui-director`, `accessibility-auditor`, `visual-qa`, `presales-analyst`

Reused existing components:
- none

Project specialists:
- none justified

## File actions

Created (2):
- `.claude/agent-framework.json` — enabled agents, aliases, specialists, validation commands
- `project-context/project-profile.md` — project profile

Updated (1):
- `README.md` — usage instructions for the framework (append section)

Unchanged (0):

Conflicts (0) — not overwritten:

Skipped (1):
- `CLAUDE.md` — CLAUDE.md does not exist; not created

## Next steps

1. Review generated tasks in `tasks/` (status `draft`) and promote: `node <plugin-root>/scripts/tasks.mjs transition TASK-NNN ready`.
2. Enrich `project-context/project-profile.md` Notes (project-discoverer agent) if needed.
3. Run `/project-kickstarter:run-task` to execute ready tasks.

