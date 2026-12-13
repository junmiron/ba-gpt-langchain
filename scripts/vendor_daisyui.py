"""Vendor pinned daisyUI 5.8.3 (MIT) CSS assets and verify SHA-256 manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
VENDOR_DIR = REPO_ROOT / "src" / "ba_agent" / "prototype_vendor" / "daisyui"
DEFAULT_SOURCE = REPO_ROOT / ".scratch" / "changes" / "prototype-ps1" / "daisyui-5.8.3" / "package"

DAISYUI_VERSION = "5.8.3"
DAISYUI_LICENSE = "MIT"

VENDORED_REL_PATHS: tuple[str, ...] = (
    "LICENSE",
    "base/properties.css",
    "base/reset.css",
    "base/rootcolor.css",
    "base/rootscrollgutter.css",
    "base/rootscrolllock.css",
    "base/svg.css",
    "theme/wireframe.css",
    "theme/light.css",
    "components/alert.css",
    "components/badge.css",
    "components/breadcrumbs.css",
    "components/button.css",
    "components/card.css",
    "components/checkbox.css",
    "components/fieldset.css",
    "components/fileinput.css",
    "components/filter.css",
    "components/input.css",
    "components/label.css",
    "components/link.css",
    "components/list.css",
    "components/loading.css",
    "components/menu.css",
    "components/modal.css",
    "components/navbar.css",
    "components/radio.css",
    "components/select.css",
    "components/skeleton.css",
    "components/stat.css",
    "components/steps.css",
    "components/tab.css",
    "components/table.css",
    "components/textarea.css",
    "components/timeline.css",
    "components/toast.css",
    "components/toggle.css",
    "components/tooltip.css",
    "components/validator.css",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def vendor_from_package(source_dir: Path, target_dir: Path = VENDOR_DIR) -> dict[str, Any]:
    """Copy pinned files from unpacked npm ``daisyui@5.8.3`` package and write ``manifest.json``."""
    pkg_json = source_dir / "package.json"
    if not pkg_json.is_file():
        raise FileNotFoundError(f"daisyUI package.json not found under {source_dir}")
    meta = json.loads(pkg_json.read_text(encoding="utf-8"))
    version = str(meta.get("version") or "")
    license_id = str(meta.get("license") or "")
    if version != DAISYUI_VERSION:
        raise ValueError(f"expected daisyUI {DAISYUI_VERSION}, found {version!r}")
    if license_id != DAISYUI_LICENSE:
        raise ValueError(f"expected MIT license, found {license_id!r}")

    files_hashes: dict[str, str] = {}
    for rel in VENDORED_REL_PATHS:
        src = source_dir / rel
        if not src.is_file():
            raise FileNotFoundError(f"missing daisyUI file {src}")
        dst = target_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        files_hashes[rel] = _sha256(dst)

    manifest = {
        "package": "daisyui",
        "version": version,
        "license": license_id,
        "files": files_hashes,
    }
    manifest_path = target_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def verify_manifest(target_dir: Path = VENDOR_DIR) -> tuple[bool, list[str]]:
    """Verify every vendored file matches ``manifest.json`` SHA-256 digests."""
    manifest_path = target_dir / "manifest.json"
    if not manifest_path.is_file():
        return False, [f"missing manifest.json at {manifest_path}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    if manifest.get("version") != DAISYUI_VERSION:
        errors.append(f"version mismatch: {manifest.get('version')!r} != {DAISYUI_VERSION!r}")
    if manifest.get("license") != DAISYUI_LICENSE:
        errors.append(f"license mismatch: {manifest.get('license')!r} != {DAISYUI_LICENSE!r}")
    files = manifest.get("files") or {}
    if set(files.keys()) != set(VENDORED_REL_PATHS):
        errors.append("manifest file list differs from pinned VENDORED_REL_PATHS")
    for rel, expected_hash in sorted(files.items()):
        fpath = target_dir / rel
        if not fpath.is_file():
            errors.append(f"missing vendored file: {rel}")
            continue
        actual = _sha256(fpath)
        if actual != expected_hash:
            errors.append(f"SHA-256 mismatch for {rel}: expected {expected_hash}, got {actual}")
    return not errors, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Vendor and verify pinned daisyUI CSS assets.")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="Path to unpacked daisyui/package dir")
    parser.add_argument("--verify", action="store_true", help="Verify vendored assets against manifest.json")
    args = parser.parse_args()

    if args.verify:
        ok, errors = verify_manifest()
        if not ok:
            for err in errors:
                print(f"ERROR: {err}")
            return 1
        print(f"OK: verified {len(VENDORED_REL_PATHS)} vendored daisyui@{DAISYUI_VERSION} ({DAISYUI_LICENSE}) files.")
        return 0

    manifest = vendor_from_package(args.source)
    print(f"Vendored {len(manifest['files'])} files for daisyui@{manifest['version']} ({manifest['license']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
