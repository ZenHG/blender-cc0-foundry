# SPDX-License-Identifier: MIT
"""Track-1 Pure-CC0 Library Anti-Pollution Manifest Gate (cc0_license_gate.py).

MIT License (pure Python stdlib, zero bpy dependency).

Generates and audits `license_manifest.json` with SHA-256 digests, enforcing:
  - `schema_version === 1`
  - `track === "track1_pure_cc0"`
  - `license === "CC0-1.0"`
  - `ai_generated === false`
  - `paid_addons_required === []`
  - Zero banned/contaminated sources (CC-BY-NC-SA / MeshCoder, Tencent Community EU/UK/KR
    exclusion / Hunyuan3D, NVIDIA NC / PartField, Adobe Mixamo raw redistribution, GPL assets,
    or unverified NOASSERTION licenses).

Usage:
  python gates/cc0_license_gate.py init-manifest --lib-dir ./out --out ./out/license_manifest.json
  python gates/cc0_license_gate.py check-manifest --manifest ./out/license_manifest.json --require-pass
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from typing import Any, Mapping, Sequence


DEFAULT_PROTECTED_SEGMENTS: tuple[str, ...] = ("/foundry/", "/gates/", "/skills/", "/recipes/", "/.github/")
TRACK1_ALLOWED_LICENSES: frozenset[str] = frozenset({"CC0-1.0"})

BANNED_LICENSE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CC-BY-NC / ShareAlike viral or non-commercial", re.compile(r"cc[-_\s]?by[-_\s]?nc|share[-_\s]?alike|(?<![a-z])nc(?![a-z])", re.IGNORECASE)),
    ("Regional-exclusion community license (EU/UK/KR)", re.compile(r"tencent|hunyuan|community[-_\s]?license", re.IGNORECASE)),
    ("NVIDIA Non-Commercial license", re.compile(r"nvidia[-_\s]?nc|partfield", re.IGNORECASE)),
    ("Adobe Mixamo raw redistribution ban", re.compile(r"mixamo|adobe[-_\s]?tos", re.IGNORECASE)),
    ("MeshCoder NC-SA contamination", re.compile(r"meshcoder", re.IGNORECASE)),
    ("Copyleft GPL asset contamination", re.compile(r"(?<![a-z])a?gpl(?![a-z])", re.IGNORECASE)),
    ("Unverified NOASSERTION license", re.compile(r"\bnoassertion\b", re.IGNORECASE)),
)

ASSET_EXTENSIONS: tuple[str, ...] = (".blend", ".glb", ".png", ".webp", ".ktx2")


def guard_output_path(path: str, protected_segments: Sequence[str] = DEFAULT_PROTECTED_SEGMENTS) -> str:
    abs_path = os.path.abspath(path)
    norm = abs_path.replace("\\", "/").lower() + "/"
    for seg in protected_segments:
        clean = seg.replace("\\", "/").lower().strip("/")
        if clean and f"/{clean}/" in norm:
            raise ValueError(f"Refusing to write output into protected directory '/{clean}/': {abs_path}")
    return abs_path


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_write_json(path: str, payload: dict[str, Any]) -> str:
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
    tmp = f"{abs_path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, abs_path)
    return abs_path


def validate_cc0_manifest(
    manifest: Mapping[str, Any],
    base_dir: str | None = None,
    verify_hashes: bool = True,
) -> tuple[bool, list[str]]:
    """Validate Track-1 pure-CC0 library manifest against contamination and tampering."""
    errors: list[str] = []

    if manifest.get("schema_version") != 1:
        errors.append(f"schema_version must be 1 (got {manifest.get('schema_version')!r})")
    if manifest.get("track") != "track1_pure_cc0":
        errors.append(f"track must be 'track1_pure_cc0' (got {manifest.get('track')!r})")

    assets = manifest.get("assets")
    if not isinstance(assets, list) or len(assets) == 0:
        errors.append("manifest 'assets' must be a non-empty list")
        return False, errors

    seen_paths: set[str] = set()
    for idx, entry in enumerate(assets):
        if not isinstance(entry, Mapping):
            errors.append(f"assets[{idx}] is not an object")
            continue
        rel = str(entry.get("path", "")).replace("\\", "/").strip()
        if not rel:
            errors.append(f"assets[{idx}] missing relative 'path'")
            continue
        if rel in seen_paths:
            errors.append(f"duplicate asset entry: {rel}")
        seen_paths.add(rel)

        lic = str(entry.get("license", "")).strip()
        src = str(entry.get("source", "")).strip()
        notes = str(entry.get("notes", "")).strip()
        combined = f"{lic} {src} {notes}"

        if lic not in TRACK1_ALLOWED_LICENSES:
            errors.append(f"{rel}: license {lic!r} is not strictly CC0-1.0")
        for label, pat in BANNED_LICENSE_PATTERNS:
            if pat.search(combined):
                errors.append(f"{rel}: banned contamination source/license detected ({label})")

        if entry.get("ai_generated") is not False:
            errors.append(f"{rel}: ai_generated must be explicitly false in Track-1 pure-CC0 library")

        paid = entry.get("paid_addons_required", [])
        if not isinstance(paid, list) or len(paid) > 0:
            errors.append(f"{rel}: paid_addons_required must be empty [] (got {paid!r})")

        expected_sha = str(entry.get("sha256", "")).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
            errors.append(f"{rel}: invalid or missing 64-char sha256 digest")
        elif verify_hashes and base_dir is not None:
            disk = os.path.join(base_dir, rel)
            if not os.path.isfile(disk):
                errors.append(f"{rel}: file missing on disk at {disk}")
            else:
                actual_sha = sha256_file(disk)
                if actual_sha != expected_sha:
                    errors.append(f"{rel}: sha256 mismatch (manifest={expected_sha[:12]} vs disk={actual_sha[:12]})")

    return len(errors) == 0, errors


def build_cc0_manifest_from_dir(lib_dir: str, source_label: str = "authored_blender53_native") -> dict[str, Any]:
    root = os.path.abspath(lib_dir)
    entries: list[dict[str, Any]] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for fname in sorted(filenames):
            if not fname.lower().endswith(ASSET_EXTENSIONS):
                continue
            full = os.path.join(dirpath, fname)
            rel = os.path.relpath(full, root).replace("\\", "/")
            entries.append({
                "path": rel,
                "license": "CC0-1.0",
                "ai_generated": False,
                "paid_addons_required": [],
                "source": source_label,
                "sha256": sha256_file(full),
                "bytes": os.path.getsize(full),
            })
    entries.sort(key=lambda e: e["path"])
    return {
        "schema_version": 1,
        "track": "track1_pure_cc0",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "assets": entries,
    }


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Pure-CC0 Track-1 library manifest gate (MIT, zero bpy).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init-manifest", help="Scan a CC0 output directory and emit license_manifest.json")
    p_init.add_argument("--lib-dir", required=True)
    p_init.add_argument("--out", required=True)
    p_init.add_argument("--source", default="authored_blender53_native")
    p_init.add_argument("--protect-dir", action="append", default=[])

    p_chk = sub.add_parser("check-manifest", help="Audit license_manifest.json for CC0 purity & SHA-256 integrity")
    p_chk.add_argument("--manifest", required=True)
    p_chk.add_argument("--no-hash-check", action="store_true")
    p_chk.add_argument("--require-pass", action="store_true")

    return ap.parse_args(argv)


def main() -> None:
    args = _parse_args()
    if args.cmd == "init-manifest":
        protected = tuple(DEFAULT_PROTECTED_SEGMENTS) + tuple(args.protect_dir)
        out_path = guard_output_path(args.out, protected_segments=protected)
        manifest = build_cc0_manifest_from_dir(args.lib_dir, source_label=args.source)
        atomic_write_json(out_path, manifest)
        print("@@JSON@@" + json.dumps({"ok": True, "manifest": out_path.replace("\\", "/"), "assets": len(manifest["assets"])}))
        return

    if args.cmd == "check-manifest":
        mpath = os.path.abspath(args.manifest)
        with open(mpath, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        passed, errors = validate_cc0_manifest(
            manifest,
            base_dir=os.path.dirname(mpath),
            verify_hashes=not args.no_hash_check,
        )
        print("@@JSON@@" + json.dumps({"ok": True, "pass": passed, "manifest": mpath.replace("\\", "/"), "errors": errors}))
        if args.require_pass and not passed:
            sys.exit(3)
        return


if __name__ == "__main__":
    main()
