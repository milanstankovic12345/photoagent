---
task: TASK-004
kind: architecture
reviewer: architecture-reviewer
model: null
round: 3
verdict: approve
scope_checked:
  - app/scanning/decoder.py
  - app/scanning/mpf.py
  - app/scanning/inspection.py
  - app/services/indexing.py
  - app/services/preview.py
  - app/storage/index.py
  - docs/ARCHITECTURE.md
  - requirements.txt
not_checked: ["Linux", "packaged application", "full test suite", "real photographs"]
findings: []
---

## Findings

No structural issue found. JPEG ranges and inspection budgets stay in the scanning module. The parser can observe contiguous reads from the existing pixel load without importing an image library. Qt JPEG verification uses a declared dependency inside the disposable worker. The handler is restored in a finally block and the parent still owns timeout and cancellation. The primary check reads one extra bounded segment per approved MPF file with a reduced output bitmap. Pillow continues to provide EXIF orientation, preview and hashes.

The versioned v5 key includes PySide6 and is shared by the persistent fingerprint lookup and the in-memory preview cache. Inspection still compares file snapshots before and after decoding. Failed records do not produce cache hits. No new storage schema, UI dependency on parser internals, or change to the JSON result contract was found.

## Coverage statement

Compared the b45657c working diff and relevant callers with docs/ARCHITECTURE.md. The focused Windows runs and a two-scan synthetic SQLite probe confirmed that a damaged primary is retried while the intact result is reused. The installed Qt JPEG plugin must report recovery warnings for the integrity check to work. Linux and packaged plugin behavior, real photographs and full regression were outside this review.
