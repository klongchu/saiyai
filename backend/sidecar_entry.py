from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

# Ensure bundled app imports resolve cleanly when frozen with PyInstaller
if getattr(sys, "frozen", False):
    exe_dir = Path(sys.executable).resolve().parent
    if not os.environ.get("KLONGCHU_ROOT"):
        os.environ["KLONGCHU_ROOT"] = str(exe_dir / "klongchu_data")

from app.main import app  # noqa: E402


def main() -> None:
    port = int(os.getenv("KLONGCHU_PORT", "8010"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
