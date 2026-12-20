"""Whether a service answered is metaseed's rule, asked, never restated (#394).

``metaseed.availability.service_did_not_answer`` says a transport failure, a
``429`` or a ``5xx`` means the service did not answer. The hub's repository
import, SRAM introspection and SEEK check each kept a copy that stopped at
``>= 500``, so a rate-limited answer was reported as a failed accession, a
refused token or an error to fix.
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub"

#: A status compared with the server-error range, or rate limiting named, in code.
_RESTATES = re.compile(r">=\s*500\b|>\s*499\b|\bINTERNAL_SERVER_ERROR\b|\b429\b|TOO_MANY_REQUESTS")


def test_no_hub_module_restates_whether_a_service_answered() -> None:
    offenders = [
        f"{path.relative_to(SRC)}:{number}"
        for path in sorted(SRC.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _RESTATES.search(line.split("#", 1)[0])
    ]

    assert offenders == [], "ask metaseed.availability.service_did_not_answer"
