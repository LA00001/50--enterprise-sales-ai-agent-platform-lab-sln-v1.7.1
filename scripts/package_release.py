from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "MANIFEST.sha256"
EXCLUDED_PARTS = {".git", ".pytest_cache", "__pycache__", "pytest-of-root", "trace-index"}
EXCLUDED_PREFIXES = ("control-plane-test-", "sales-agent-test-")
REQUIRED_ROOT_ENTRIES = {
    "INSTALL_AND_START.cmd",
    "VERSION",
    "src/enterprise_sales_ai_lab/application.py",
    "web/index.html",
    "docs/VERSION_EVOLUTION_v1.7.1.xlsx",
    "VERSION_EVOLUTION_v1.7.1.xlsx",
    "CUMULATIVE_HISTORY_TO_v1.7.1.md",
    "RELEASE_1.7.1.md",
    "SHA-256.txt",
}


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def release_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path == MANIFEST:
            continue
        relative = path.relative_to(ROOT)
        if any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if relative.parts and relative.parts[0].startswith(EXCLUDED_PREFIXES):
            continue
        if path.suffix.casefold() in {".pyc", ".pyo"}:
            continue
        if path.name.endswith(".xlsx.inspect.ndjson"):
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(ROOT).as_posix())


def write_manifest(files: list[Path]) -> None:
    lines = []
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        lines.append(f"{sha256_bytes(path.read_bytes())}  ./{relative}")
    MANIFEST.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_archive(output: Path) -> dict[str, object]:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = release_files()
    write_manifest(files)
    archive_files = [*files, MANIFEST]
    temporary = output.with_suffix(output.suffix + ".partial")
    if temporary.exists():
        temporary.unlink()
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in archive_files:
            archive.write(path, path.relative_to(ROOT).as_posix())
    temporary.replace(output)

    with zipfile.ZipFile(output) as archive:
        bad = archive.testzip()
        names = set(archive.namelist())
    missing = sorted(REQUIRED_ROOT_ENTRIES - names)
    nested_prefix = ROOT.name + "/"
    incorrectly_nested = sorted(name for name in names if name.startswith(nested_prefix))
    if bad or missing or incorrectly_nested:
        raise RuntimeError(
            json.dumps(
                {"corrupt_entry": bad, "missing": missing, "nested": incorrectly_nested[:20]},
                ensure_ascii=False,
            )
        )

    digest = sha256_bytes(output.read_bytes())
    sidecar = output.with_suffix(output.suffix + ".sha256")
    sidecar.write_text(f"{digest}  {output.name}\n", encoding="utf-8")
    return {
        "archive": str(output),
        "sha256": digest,
        "sha256_file": str(sidecar),
        "file_count": len(names),
        "root_flat": True,
        "manifest_entries": len(files),
        "size_bytes": output.stat().st_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and verify a root-flat release ZIP.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build_archive(args.output), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
