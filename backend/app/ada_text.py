"""The wording of the assistance-event report, and whether a lawyer has approved it.

Nobody can approve wording from code. So the report carries a visible "draft" line until the client's
lawyer has approved the text. After that, set:
  ADA_WORDING_REVIEWED_BY="Name of reviewer or firm"
  ADA_WORDING_REVIEWED_ON="2027-02-01"
and (optionally) ADA_WORDING_FILE=/path/to/approved.txt, a UTF-8 text file with the approved paragraphs, one per
line. Blank lines are kept. When a file is given it replaces the built-in paragraphs word for word.
"""
from pathlib import Path

from .config import get_settings

DEFAULT_PARAGRAPHS = [
    "This report lists digital assistance events recorded by the platform.",
    "It is a record of what the platform logged. It is not legal advice.",
]


def wording() -> dict:
    s = get_settings()
    reviewed = bool(s.ada_reviewed_by.strip() and s.ada_reviewed_on.strip())
    paragraphs = DEFAULT_PARAGRAPHS
    if reviewed and s.ada_wording_file:
        path = Path(s.ada_wording_file)
        if path.is_file():
            paragraphs = path.read_text(encoding="utf-8").splitlines()
    if reviewed:
        status = f"Wording reviewed by {s.ada_reviewed_by.strip()} on {s.ada_reviewed_on.strip()}."
    else:
        status = "DRAFT WORDING: this text has not yet been reviewed by a lawyer."
    return {"reviewed": reviewed, "status_line": status, "paragraphs": paragraphs}
