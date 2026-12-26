#!/usr/bin/env python3
"""Record which model files are installed. The app starts a model only if the files still match.

  python scripts/model_manifest.py "%LOCALAPPDATA%\\InvestigationAI\\models"

Run it after checking the download against the SHA-256 published on the model's own page.
"""

import hashlib
import json
import sys
from pathlib import Path


def main() -> int:
    folder = Path(sys.argv[1])
    files = []
    for path in sorted(folder.glob("*.gguf")):
        with path.open("rb") as f:
            files.append({"file": path.name, "sha256": hashlib.file_digest(f, "sha256").hexdigest()})
        print(files[-1]["sha256"], path.name)
    if not files:
        print(f"no .gguf file in {folder}")
        return 1
    (folder / "manifest.json").write_text(json.dumps({"files": files}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
