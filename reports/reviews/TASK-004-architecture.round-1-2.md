---
task: TASK-004
kind: architecture
reviewer: architecture-reviewer
model: null
round: 2
verdict: approve
scope_checked:
  - app/scanning/decoder.py
  - app/scanning/mpf.py
  - app/scanning/inspection.py
  - app/services/indexing.py
  - app/storage/index.py
  - docs/ARCHITECTURE.md
  - requirements.txt
not_checked: ["packaged runtime", "Linux", "full regression suite"]
findings: []
---

## Coverage

The public decoder continues to own the subprocess, timeout and cancellation. The JPEG reader in the scanning layer now accepts an optional pixel-load callback on the same buffered stream. The structural classifier has no Pillow or Qt imports. The additional Qt JPEG reader consumes a bounded region inside the disposable worker. PySide6 is a declared runtime dependency. The index compares a versioned pipeline key including PySide6 before using the stored result. No new storage schema or public result shape was introduced.

The focused Windows tests exercised decoder isolation, the two format paths, marker evidence, and cache version invalidation. The remaining primary-image integrity issue is recorded in the code review as CR-3. Linux, packaging and full regression were outside this review.
