# SPDX-License-Identifier: MIT
"""Light GLB geometry & PBR contract probe: reads GLB JSON + BIN directly, never decodes textures.

MIT License (zero bpy dependency).

Topology is computed on raw mesh triangles (SaveGLB exports have identity node transforms).
water = open==0, nonman==0, each half-edge used once (winding consistent), 1 face-component.

PBR contract checks (--pbr / --require-pass):
  - MikkTSpace TANGENT presence & mirrored UV island handedness (in glTF v_gltf = 1 - v_blender:
    uv_det_gltf > 0 indicates a mirrored UV triangle requiring TANGENT.w == -1; wrong w == +1
    causes 53.41 deg normal tilt / 12.74 dB AgX error).
  - TEXCOORD_0 sanity (NaN/Inf, out-of-range ratio, degenerate UV triangles).
  - Physical delivery budgets (<= 4 MB single GLB, <= 60k tris) and SHA-256 evidence digest.
  - Explicit detection of EXT_meshopt_compression bufferViews (fails cleanly instead of garbage reads).
  - Optional rig contract (--require-rig): verifies SkinnedMesh (skins + JOINTS_0/WEIGHTS_0),
    humanoid skeleton bone count within [12, 128], and 6 standard tactical clip states.

Usage:
  python gates/glb_probe.py <a.glb> [b.glb ...]
  python gates/glb_probe.py <asset.glb> --pbr --json --require-pass [--require-rig]
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
MAX_SINGLE_GLB_BYTES = 4 * 1024 * 1024
MAX_SINGLE_TRIS = 60_000
MIN_RIG_BONES = 12
MAX_RIG_BONES = 128

# Standard 6-state clip-name matchers (override or extend per target runtime contract)
CLIP_MATCHERS = (
    ("die", re.compile(r"(?:^|[_\-\s.|/])(die|death|fall|collapse|dead|ko)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("hit", re.compile(r"(?:^|[_\-\s.|/])(hit|hurt|damage|flinch|impact|recoil)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("attack", re.compile(r"(?:^|[_\-\s.|/])(attack|slash|strike|shoot|fire|swing|stab|cast)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("defend", re.compile(r"(?:^|[_\-\s.|/])(defend|block|brace|shield|guard_?up)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("move", re.compile(r"(?:^|[_\-\s.|/])(move|walk|run|stride|march|step|charge)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("idle", re.compile(r"(?:^|[_\-\s.|/])(idle|stand|breath|guard|wait|rest)(?:$|[_\-\s.\d])", re.IGNORECASE)),
)


def _sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _open_glb(p):
    f = open(p, "rb")
    magic, version, total_len = struct.unpack("<4sII", f.read(12))
    if magic != b"glTF" or version != 2:
        f.close()
        raise ValueError(f"{p}: not a valid glTF 2.0 binary (.glb)")
    ln, ctype = struct.unpack("<II", f.read(8))
    if ctype != 0x4E4F534A or ln > total_len - 20:
        f.close()
        raise ValueError(f"{p}: invalid GLB JSON chunk")
    j = json.loads(f.read(ln))
    bin_off = None
    if f.tell() + 8 <= total_len:
        _bln, btype = struct.unpack("<II", f.read(8))
        if btype == 0x004E4942:
            bin_off = f.tell()
    return f, j, bin_off


def _read_accessor(f, j, bin_off, idx):
    a = j["accessors"][idx]
    if "bufferView" not in a:
        raise ValueError(f"accessor {idx} has no bufferView (sparse-only accessor unsupported)")
    bv = j["bufferViews"][a["bufferView"]]
    exts = bv.get("extensions") or {}
    if "EXT_meshopt_compression" in exts or "KHR_meshopt_compression" in exts:
        raise ValueError(
            "GLB uses meshopt bufferView compression; run glb_probe.py on pre-compression GLB "
            "or run foundry/audit_gltf_rig.py inside Blender for full re-import QA"
        )
    if bin_off is None:
        raise ValueError("GLB has no BIN chunk")
    dt = np.dtype(CT[a["componentType"]])
    n = NC[a["type"]]
    off = bin_off + bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride") or dt.itemsize * n
    f.seek(off)
    count = a["count"]
    if count == 0:
        return np.empty((0, n), dtype=dt) if n > 1 else np.empty((0,), dtype=dt)
    raw = f.read((count - 1) * stride + n * dt.itemsize)
    out = np.ndarray((count, n), dtype=dt, buffer=raw, strides=(stride, dt.itemsize)).copy()
    return out if n > 1 else out.reshape(count)


def load_glb_arrays(p):
    f, j, bin_off = _open_glb(p)
    try:
        V, F, base = [], [], 0
        for m in j.get("meshes", []):
            for pr in m.get("primitives", []):
                if pr.get("mode", 4) != 4 or "POSITION" not in pr.get("attributes", {}):
                    continue
                pos = _read_accessor(f, j, bin_off, pr["attributes"]["POSITION"]).astype(np.float64)
                idx = (
                    _read_accessor(f, j, bin_off, pr["indices"]).astype(np.int64)
                    if "indices" in pr
                    else np.arange(len(pos), dtype=np.int64)
                )
                V.append(pos)
                F.append(idx.reshape(-1, 3) + base)
                base += len(pos)
        imgs = [
            (
                j["bufferViews"][im["bufferView"]]["byteLength"] if "bufferView" in im else 0,
                im.get("mimeType"),
            )
            for im in j.get("images", [])
        ]
        nmats = len(j.get("materials", []))
    finally:
        f.close()
    if not V:
        raise ValueError(f"{p}: no triangle primitives with POSITION attribute found")
    V = np.concatenate(V)
    F = np.concatenate(F)
    used = np.unique(F)
    remap = np.full(len(V), -1, np.int64)
    remap[used] = np.arange(len(used))
    V = V[used]
    F = remap[F]
    return V, F, imgs, nmats


def probe(p):
    V, F, imgs, nmats = load_glb_arrays(p)
    n, nf = len(V), len(F)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    fids = np.tile(np.arange(nf, dtype=np.int64), 3)
    du = e[:, 0] * n + e[:, 1]
    key = np.minimum(du, e[:, 1] * n + e[:, 0])
    order = np.argsort(key)
    ks = key[order]
    fs = fids[order]
    uk, cnt = np.unique(key, return_counts=True)
    dcnt = np.unique(du, return_counts=True)[1]
    pair = ks[:-1] == ks[1:]
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    a, b = fs[:-1][pair], fs[1:][pair]
    g = coo_matrix(
        (np.ones(2 * len(a), np.int8), (np.concatenate([a, b]), np.concatenate([b, a]))),
        shape=(nf, nf),
    )
    nc = int(connected_components(g, directed=False)[0])
    bb = V.max(0) - V.min(0)
    open_e = int((cnt == 1).sum())
    nonman_e = int((cnt > 2).sum())
    w_ok = bool((dcnt == 1).all())
    return (
        dict(
            tris=int(nf),
            verts=int(n),
            open=open_e,
            nonman=nonman_e,
            comps=nc,
            euler=int(n - len(uk) + nf),
            winding=w_ok,
            water=bool(open_e == 0 and nonman_e == 0 and w_ok and nc == 1),
            diag=round(float(np.linalg.norm(bb)), 6),
        ),
        imgs,
        nmats,
    )


def _inspect_rig(j):
    """Extract glTF skin/bone/animation summary against CLIP_MATCHERS."""
    skins = j.get("skins", [])
    nodes = j.get("nodes", [])
    skinned_nodes = [n.get("name", f"node_{i}") for i, n in enumerate(nodes) if "skin" in n and "mesh" in n]
    skinned_prims = 0
    for m in j.get("meshes", []):
        for pr in m.get("primitives", []):
            attrs = pr.get("attributes", {})
            if "JOINTS_0" in attrs and "WEIGHTS_0" in attrs:
                skinned_prims += 1
    joint_counts = [len(s.get("joints", [])) for s in skins]
    bone_count = max(joint_counts) if joint_counts else 0
    clip_names = [str(a.get("name", "")) for a in j.get("animations", [])]
    matched_clips = {}
    for cname in clip_names:
        for state, pat in CLIP_MATCHERS:
            if state not in matched_clips and pat.search(cname):
                matched_clips[state] = cname
                break
    missing_clips = [state for state, _ in CLIP_MATCHERS if state not in matched_clips]
    return {
        "skin_count": len(skins),
        "skinned_nodes": skinned_nodes,
        "skinned_prims": skinned_prims,
        "bone_count": bone_count,
        "clip_names": clip_names,
        "matched_clips": matched_clips,
        "missing_clips": missing_clips,
    }


def probe_pbr_contract(p, max_bytes=MAX_SINGLE_GLB_BYTES, max_tris=MAX_SINGLE_TRIS, require_rig=False):
    """Inspect GLB PBR/MikkTSpace tangent handedness, UVs, textures, delivery budgets, and optional rig."""
    file_bytes = os.path.getsize(p)
    sha256 = _sha256_file(p)
    f, j, bin_off = _open_glb(p)
    errors = []
    warnings = []
    exts_used = list(j.get("extensionsUsed", []))
    uses_meshopt = any("meshopt_compression" in e for e in exts_used)
    materials = j.get("materials", [])
    images = j.get("images", [])
    rig = _inspect_rig(j)

    total_tris = 0
    normal_mapped_prims = 0
    tangent_prims = 0
    uv_prims = 0
    mirrored_tris = 0
    mirrored_bad_w_tris = 0
    forward_bad_w_tris = 0
    bad_w_magnitude_verts = 0
    collapsed_uv_tris = 0
    out_of_range_uv_verts = 0
    total_uv_verts = 0
    double_sided_mats = [m.get("name", f"mat_{i}") for i, m in enumerate(materials) if m.get("doubleSided")]

    try:
        for mi, m in enumerate(j.get("meshes", [])):
            mname = m.get("name", f"mesh_{mi}")
            for pi, pr in enumerate(m.get("primitives", [])):
                if pr.get("mode", 4) != 4:
                    continue
                attrs = pr.get("attributes", {})
                if "POSITION" not in attrs:
                    continue
                mat_idx = pr.get("material")
                mat = materials[mat_idx] if mat_idx is not None and mat_idx < len(materials) else {}
                has_normal_tex = "normalTexture" in mat
                if has_normal_tex:
                    normal_mapped_prims += 1
                has_uv = "TEXCOORD_0" in attrs
                has_tangent = "TANGENT" in attrs
                if has_uv:
                    uv_prims += 1
                if has_tangent:
                    tangent_prims += 1

                tri_count = (
                    j["accessors"][pr["indices"]]["count"] // 3
                    if "indices" in pr
                    else j["accessors"][attrs["POSITION"]]["count"] // 3
                )
                total_tris += int(tri_count)

                if has_normal_tex and not has_uv:
                    errors.append(f"{mname}[{pi}]: material uses normalTexture but primitive lacks TEXCOORD_0")

                if uses_meshopt:
                    if has_normal_tex and not has_tangent:
                        warnings.append(
                            f"{mname}[{pi}]: normal-mapped meshopt GLB lacks explicit TANGENT attribute "
                            "(verify mirrored UV handedness on pre-compression GLB)"
                        )
                    continue

                if not has_uv:
                    continue

                uv = _read_accessor(f, j, bin_off, attrs["TEXCOORD_0"]).astype(np.float64)
                if uv.ndim != 2 or uv.shape[1] != 2:
                    errors.append(f"{mname}[{pi}]: TEXCOORD_0 must be VEC2, got shape {tuple(uv.shape)}")
                    continue
                if not np.isfinite(uv).all():
                    errors.append(f"{mname}[{pi}]: TEXCOORD_0 contains NaN/Inf values")
                    continue
                total_uv_verts += len(uv)
                oor = int(((uv[:, 0] < -0.05) | (uv[:, 0] > 1.05) | (uv[:, 1] < -0.05) | (uv[:, 1] > 1.05)).sum())
                out_of_range_uv_verts += oor

                idx = (
                    _read_accessor(f, j, bin_off, pr["indices"]).astype(np.int64)
                    if "indices" in pr
                    else np.arange(len(uv), dtype=np.int64)
                ).reshape(-1, 3)

                uv0 = uv[idx[:, 0]]
                uv1 = uv[idx[:, 1]]
                uv2 = uv[idx[:, 2]]
                uv_det = (uv1[:, 0] - uv0[:, 0]) * (uv2[:, 1] - uv0[:, 1]) - (uv1[:, 1] - uv0[:, 1]) * (
                    uv2[:, 0] - uv0[:, 0]
                )
                collapsed = int((np.abs(uv_det) <= 1e-10).sum())
                collapsed_uv_tris += collapsed
                mirror_mask = uv_det > 1e-10
                forward_mask = uv_det < -1e-10
                n_mirrored = int(mirror_mask.sum())
                mirrored_tris += n_mirrored

                if has_normal_tex and n_mirrored > 0 and not has_tangent:
                    errors.append(
                        f"{mname}[{pi}]: normal-mapped mesh has {n_mirrored} mirrored UV tris but NO TANGENT "
                        "accessor (export with export_tangents=True and verify mirrored w=-1)"
                    )
                elif has_normal_tex and not has_tangent:
                    warnings.append(
                        f"{mname}[{pi}]: normal-mapped mesh has no explicit TANGENT accessor (0 mirrored tris)"
                    )

                if has_tangent:
                    tan = _read_accessor(f, j, bin_off, attrs["TANGENT"]).astype(np.float64)
                    if tan.ndim != 2 or tan.shape[1] != 4:
                        errors.append(f"{mname}[{pi}]: TANGENT must be VEC4, got shape {tuple(tan.shape)}")
                        continue
                    if not np.isfinite(tan).all():
                        errors.append(f"{mname}[{pi}]: TANGENT contains NaN/Inf values")
                        continue
                    w = tan[:, 3]
                    bad_mag = int((np.abs(np.abs(w) - 1.0) > 0.05).sum())
                    bad_w_magnitude_verts += bad_mag
                    if bad_mag > 0:
                        errors.append(f"{mname}[{pi}]: {bad_mag} vertices have invalid |TANGENT.w| != 1")

                    tri_w = w[idx]
                    if n_mirrored > 0:
                        bad_m = int((tri_w[mirror_mask] > 0).all(axis=1).sum())
                        mirrored_bad_w_tris += bad_m
                        if bad_m > 0 and has_normal_tex:
                            errors.append(
                                f"{mname}[{pi}]: {bad_m}/{n_mirrored} mirrored UV tris have TANGENT.w=+1 "
                                "(must be w=-1; wrong handedness tilts normals 53.41 deg / 12.74 dB AgX)"
                            )
                        elif bad_m > 0:
                            warnings.append(
                                f"{mname}[{pi}]: {bad_m}/{n_mirrored} mirrored UV tris have TANGENT.w=+1 (no normalTexture)"
                            )
                    if int(forward_mask.sum()) > 0:
                        bad_f = int((tri_w[forward_mask] < 0).all(axis=1).sum())
                        forward_bad_w_tris += bad_f
                        if bad_f > 0 and has_normal_tex:
                            errors.append(
                                f"{mname}[{pi}]: {bad_f} forward UV tris have TANGENT.w=-1 (expected w=+1)"
                            )
    finally:
        f.close()

    if file_bytes > max_bytes:
        errors.append(f"file size {file_bytes / 1048576:.2f} MB > {max_bytes / 1048576:.1f} MB single-GLB budget")
    if total_tris > max_tris:
        errors.append(f"triangle count {total_tris} > {max_tris} physical poly budget")
    if total_uv_verts > 0 and out_of_range_uv_verts / total_uv_verts > 0.05:
        warnings.append(
            f"UV out-of-range vertices: {out_of_range_uv_verts}/{total_uv_verts} "
            f"({out_of_range_uv_verts / total_uv_verts * 100:.1f}%) outside [-0.05, 1.05]"
        )
    if total_tris > 0 and collapsed_uv_tris / total_tris > 0.02:
        warnings.append(
            f"collapsed UV triangles: {collapsed_uv_tris}/{total_tris} ({collapsed_uv_tris / total_tris * 100:.1f}%)"
        )
    if double_sided_mats:
        warnings.append(f"doubleSided materials (check Backface Culling): {double_sided_mats[:8]}")
    if uses_meshopt:
        warnings.append("EXT_meshopt_compression detected: binary UV/TANGENT values skipped")

    if require_rig:
        if rig["skin_count"] == 0 or rig["skinned_prims"] == 0:
            errors.append("--require-rig failed: no SkinnedMesh (skins + JOINTS_0/WEIGHTS_0) found")
        if not (MIN_RIG_BONES <= rig["bone_count"] <= MAX_RIG_BONES):
            errors.append(
                f"--require-rig failed: bone count {rig['bone_count']} outside [{MIN_RIG_BONES}, {MAX_RIG_BONES}]"
            )
        if rig["missing_clips"]:
            errors.append(
                f"--require-rig failed: missing animation clip(s) matching CLIP_MATCHERS: {rig['missing_clips']}"
            )

    orm_shared = 0
    for mat in materials:
        pbr = mat.get("pbrMetallicRoughness") or {}
        mr = pbr.get("metallicRoughnessTexture")
        occ = mat.get("occlusionTexture")
        if mr and occ and mr.get("index") == occ.get("index"):
            orm_shared += 1

    return {
        "ok": True,
        "pass": len(errors) == 0,
        "file": p.replace("\\", "/"),
        "sha256": sha256,
        "file_bytes": file_bytes,
        "tris": total_tris,
        "materials": len(materials),
        "images": len(images),
        "uses_meshopt": uses_meshopt,
        "normal_mapped_prims": normal_mapped_prims,
        "tangent_prims": tangent_prims,
        "uv_prims": uv_prims,
        "orm_shared_materials": orm_shared,
        "mirrored_tris": mirrored_tris,
        "mirrored_bad_w_tris": mirrored_bad_w_tris,
        "forward_bad_w_tris": forward_bad_w_tris,
        "bad_w_magnitude_verts": bad_w_magnitude_verts,
        "collapsed_uv_tris": collapsed_uv_tris,
        "out_of_range_uv_verts": out_of_range_uv_verts,
        "rig": rig,
        "errors": errors,
        "warnings": warnings,
    }


def _parse_args(argv):
    ap = argparse.ArgumentParser(description="Light GLB geometry & PBR contract probe.")
    ap.add_argument("files", nargs="+", help="GLB file path(s)")
    ap.add_argument("--pbr", action="store_true", help="Run PBR / MikkTSpace TANGENT handedness & budget checks")
    ap.add_argument("--require-rig", action="store_true", help="Require SkinnedMesh (12-128 bones) and 6 animation clips")
    ap.add_argument("--json", action="store_true", help="Emit structured JSON output")
    ap.add_argument("--require-pass", action="store_true", help="Exit with code 3 when PBR/rig contract check fails")
    ap.add_argument("--max-tris", type=int, default=MAX_SINGLE_TRIS, help="Single-asset triangle budget")
    ap.add_argument("--max-mb", type=float, default=MAX_SINGLE_GLB_BYTES / 1048576.0, help="Single-GLB size budget (MB)")
    return ap.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    run_pbr = args.pbr or args.require_pass or args.require_rig
    all_passed = True
    reports = []
    for p in args.files:
        if run_pbr:
            rep = probe_pbr_contract(
                p,
                max_bytes=int(args.max_mb * 1048576),
                max_tris=args.max_tris,
                require_rig=args.require_rig,
            )
            if not rep["uses_meshopt"]:
                topo, imgs, _nmats = probe(p)
                rep["topology"] = topo
                rep["image_table"] = imgs
            if not rep["pass"]:
                all_passed = False
            reports.append(rep)
            if not args.json:
                status = "PASS" if rep["pass"] else "FAIL"
                print(
                    f"[{status}] {os.path.basename(p)} sha256={rep['sha256'][:12]} "
                    f"size={rep['file_bytes']/1048576:.2f}MB tris={rep['tris']} "
                    f"normPrims={rep['normal_mapped_prims']} tanPrims={rep['tangent_prims']} "
                    f"mirrored={rep['mirrored_tris']} badW={rep['mirrored_bad_w_tris']} "
                    f"bones={rep['rig']['bone_count']} clips={len(rep['rig']['matched_clips'])}/6"
                )
                for err in rep["errors"]:
                    print("   ERROR:", err)
                for warn in rep["warnings"]:
                    print("   WARN :", warn)
        else:
            s, imgs, nmats = probe(p)
            if args.json:
                reports.append({"ok": True, "file": p.replace("\\", "/"), "topology": s, "images": imgs, "materials": nmats})
            else:
                print(p.replace("\\", "/").split("/")[-1], s)
                print("   images(byte,mime):", imgs, "| materials:", nmats)
    if args.json:
        out = reports[0] if len(reports) == 1 else {"ok": True, "pass": all_passed, "reports": reports}
        print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.require_pass and not all_passed:
        sys.exit(3)
