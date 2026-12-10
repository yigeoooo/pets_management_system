"""Build the WeChat Cloud Hosting upload from backend sources."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent


def main():
    archive = ROOT / "dist" / "petsback.zip"
    archive.parent.mkdir(exist_ok=True)
    files = [
        *(ROOT / name for name in (
            "Dockerfile", ".dockerignore", "cloudrun.sh", "pyproject.toml", "uv.lock"
        )),
        *sorted((ROOT / "pets").rglob("*.py")),
        *sorted((ROOT / "migrations").glob("*.sql")),
    ]
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for file in files:
            package.writestr(file.relative_to(ROOT).as_posix(), file.read_bytes().replace(b"\r\n", b"\n"))
    print(archive)


if __name__ == "__main__":
    main()
