"""Gibt den Text für das Release aus: den Abschnitt der aktuellen Version in CHANGELOG.md.

Bricht ab, wenn der Abschnitt fehlt oder der Git-Tag (auf GitHub) nicht zu VERSION in models/app_info.py passt.
"""
from __future__ import annotations

import os
import re
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WURZEL)
from models import app_info


def abschnitt(text: str, version: str) -> str:
    """Zeilen unter „## <version> …“ bis zur nächsten Version, leer wenn es sie nicht gibt."""
    treffer = re.search(rf"^## {re.escape(version)}(?!\S)[^\n]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return treffer.group(1).strip() if treffer else ""


def main() -> None:
    tag = os.environ.get("GITHUB_REF_NAME", "") if os.environ.get("GITHUB_REF_TYPE") == "tag" else ""
    if tag and tag != f"v{app_info.VERSION}":
        sys.exit(f"Der Tag {tag} passt nicht zu VERSION {app_info.VERSION} in models/app_info.py.")
    with open(os.path.join(WURZEL, "CHANGELOG.md"), encoding="utf-8") as datei:
        text = abschnitt(datei.read(), app_info.VERSION)
    if not text:
        sys.exit(f"In CHANGELOG.md fehlt der Abschnitt „## {app_info.VERSION}“.")
    print(text)


if __name__ == "__main__":
    main()
