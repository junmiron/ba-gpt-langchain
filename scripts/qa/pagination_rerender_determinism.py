"""Committed QA probe: control re-renders are text-identical across trees (goldfish #28/#29).

Prints page count + extracted-text sha256 for each control render on disk and for the goldfish
#28 evidence backup (gitignored scratch: scratch/goldfish/28_backup_control/). Cited by
docs/baseline/11-table-pagination.md. Run from the repo root:
    .venv/Scripts/python scripts/qa/pagination_rerender_determinism.py
"""

import hashlib
from pathlib import Path

from pypdf import PdfReader

PAIRS = [
    (
        Path("scratch/goldfish/28_backup_control/frozen/functional_specification.pdf"),
        Path("scratch_e2e/pagination_control_20261203/frozen/functional_specification.pdf"),
    ),
    (
        Path("scratch/goldfish/28_backup_control/rearm4/functional_specification.pdf"),
        Path("scratch_e2e/pagination_control_20261203/rearm4/functional_specification.pdf"),
    ),
]


def text_sha(path: Path) -> tuple[int, str]:
    reader = PdfReader(str(path))
    digest = hashlib.sha256()
    for page in reader.pages:
        digest.update((page.extract_text() or "").encode("utf-8", "ignore"))
    return len(reader.pages), digest.hexdigest()[:16]


for a, b in PAIRS:
    if not a.exists() or not b.exists():
        print("missing:", a if not a.exists() else b)
        continue
    ta, tb = text_sha(a), text_sha(b)
    print(a.parent.name, ta, tb, "text-identical" if ta == tb else "DIFFERENT")
