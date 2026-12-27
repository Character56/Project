"""Install the optional, original Kuroshiroya artwork into local assets.

The manifest links directly to the artist's published files.
No images are embedded in this installer. Only PNGs matching the
recorded checksum are saved. It does not execute downloaded content.
"""

import json
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
DESTINATION = ROOT / "assets" / "portraits"
TERMS = "https://www.kuroshiroya.com/p/blog-page_6.html"
MAX_BYTES = 5 * 1024 * 1024


def install():
    print("Optional character portraits by Kuroshiroya.")
    print("Artist's terms:", TERMS)
    print("The original images are installed locally, not committed to Git.")
    if (
        input("Type YES to download the portraits under the artist's terms: ").strip()
        != "YES"
    ):
        print("Cancelled. The game still works with pixel portraits.")
        return 0
    manifest = json.loads((TOOLS / "portraits.json").read_text(encoding="utf-8"))
    DESTINATION.mkdir(parents=True, exist_ok=True)
    failed = []
    for key, entry in manifest.items():
        dest = DESTINATION / f"{key}.png"
        try:
            if (
                dest.is_file()
                and sha256(dest.read_bytes()).hexdigest() == entry["sha256"]
            ):
                print(f"{key}: already installed")
                continue
            request = Request(entry["url"], headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(request, timeout=30) as response:
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Unexpected file format or size")
            if sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError("The source image differs from the verified original")
            dest.write_bytes(data)
            print(f"{key}: installed")
        except (OSError, ValueError) as exc:
            print(f"{key}: {exc}\nSource page: {entry['source']}")
            failed.append(key)
    if failed:
        print("Some portraits could not be installed. The game still works.")
        return 1
    print("All seven portraits installed. Run start_game.bat.")
    return 0


if __name__ == "__main__":
    sys.exit(install())
