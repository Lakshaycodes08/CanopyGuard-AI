# Where the project folders' contents are

Written 2026-12-13. The main folder is C:\dev\CanopyGuard-AI. Nothing was moved or deleted; files were copied.

| Old folder in C:\dev | What it held | Now in CanopyGuard-AI | Can it go? |
|---|---|---|---|
| CanopyGuard-final | second checkout, everything committed | git | removed 2026-12-13 |
| CanopyGuard-deposit | data deposit and a test duplicate of it | deposit/zenodo_package | removed 2026-12-13 |
| CanopyGuard-v5-locks | third checkout, everything committed | git | yes, South Carolina is done |
| CanopyGuard-maine | checkout, five uncommitted files, the Python environment | git; data_archive/worktree_files/maine | not yet: jobs run from its .venv |
| maine_work | downloaded data, locks and sealed truth for all regions | data_archive/maine_work, identical copy | not yet: scripts read from C:\dev\maine_work |

data_archive/ and deposit/ stay out of git. Sealed truth files under data_archive are as restricted as the originals.

Remove the three checkouts with `git worktree remove <folder>`, run from CanopyGuard-AI, not by deleting them in Explorer.
