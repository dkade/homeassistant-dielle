"""Sync the canonical pydielle source into the HA integration package.

HACS custom integrations cannot rely on pip installs, so the library is
vendored. Run this after changing src/pydielle.
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "pydielle"
DST = ROOT / "custom_components" / "dielle" / "pydielle"


def main() -> None:
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(
        SRC,
        DST,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    print(f"vendored {SRC} -> {DST}")


if __name__ == "__main__":
    main()
