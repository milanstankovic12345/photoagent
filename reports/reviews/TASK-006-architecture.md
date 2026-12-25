---
task: TASK-006
kind: architecture
reviewer: architecture-reviewer
model: null
round: 1
verdict: approve
scope_checked:
  - app/scanning/decoder.py
  - app/ui/qt/strings.py
  - app/ui/qt/window.py
  - app/ui/qt/components.py
  - app/ui/qt/workers.py
  - app/storage/index.py
  - app/i18n
  - tests/test_localization.py
not_checked:
  - Large-scale benchmarks and installed package
findings: []
---

## Findings

The decoder emits stable SafetyError keys. Translation and live language bindings stay in Qt. The scan adapter uses the last diagnostic marker on the existing paged path and error string. Comparison retains the existing preview state. Unknown errors retain their generic fallback. These changes introduce no reverse dependency, schema migration or extra file access.

## Coverage statement

Inspected the decoder, worker messages, paged scan errors, presentation bindings and shared catalog fallback against the repository layering rules. The same session ran translation generation in isolation, catalog parity checks and 14 localization tests on Windows offscreen Qt. No physical display or installed package verification. No load benchmarks.
