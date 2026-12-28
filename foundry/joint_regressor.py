# SPDX-License-Identifier: GPL-3.0-only
"""Parametric Shape-Key Joint Regressor for Blender 5.3+ (foundry/joint_regressor.py).

Evaluates standardized body Shape Keys `V(beta) = V0 + sum(beta_i * S_i)`
(`Body_Height`, `Body_Bulk`, `Shoulder_Width`, `Head_Scale`) and recomputes
Armature EditBone head/tail pivots `J(beta)` from `JNT_HEAD_<Bone>` /
`JNT_TAIL_<Bone>` vertex-group anchor rings so bulky or slim variants never
suffer embedded arm pivots or non-uniform bone scaling distortion.

Pure-Python math helpers (`evaluate_shape_key_vertices`, `compute_regressed_joints`)
are safely importable without `bpy` for automated unit testing.

Headless Blender 5.3 usage:
  blender -b -X -Y --python-exit-code 1 -P foundry/joint_regressor.py -- \
      --in-blend ./out/cc0_base.blend --out-blend ./out/bulky_base.blend \
      --shape Body_Height=0.15 --shape Body_Bulk=0.45 --shape Shoulder_Width=0.35
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any, Mapping, Sequence

try:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore
except ImportError:  # Pure-Python import allowed for unit tests
    bpy = None  # type: ignore
    Vector = None  # type: ignore


DEFAULT_PROTECTED_SEGMENTS: tuple[str, ...] = ("/foundry/", "/gates/", "/skills/", "/recipes/", "/.github/")
STANDARD_SHAPE_KEYS: tuple[str, ...] = ("Body_Height", "Body_Bulk", "Shoulder_Width", "Head_Scale")


def guard_output_path(path: str, protected_segments: Sequence[str] = DEFAULT_PROTECTED_SEGMENTS) -> str:
    abs_path = os.path.abspath(path)
    norm = abs_path.replace("\\", "/").lower() + "/"
    for seg in protected_segments:
        clean = seg.replace("\\", "/").lower().strip("/")
        if clean and f"/{clean}/" in norm:
            raise ValueError(f"Refusing to write output into protected directory '/{clean}/': {abs_path}")
    return abs_path


def atomic_write_json(path: str, payload: dict[str, Any]) -> str:
    abs_path = os.path.abspath(path)
    os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
    tmp = f"{abs_path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, abs_path)
    return abs_path


# ---------------------------------------------------------------------------
# Pure-Python Parametric Shape-Key Joint Regressor Math Core (testable w/o bpy)
# ---------------------------------------------------------------------------

def evaluate_shape_key_vertices(
    basis_verts: Sequence[tuple[float, float, float]],
    shape_deltas: Mapping[str, Sequence[tuple[float, float, float]]],
    betas: Mapping[str, float],
) -> list[tuple[float, float, float]]:
    """Compute V(beta) = V0 + sum(beta_i * (V_i - V0)) in pure Python."""
    n = len(basis_verts)
    out = [list(v) for v in basis_verts]
    for key_name, weight in betas.items():
        if abs(weight) < 1e-12:
            continue
        deltas = shape_deltas.get(key_name)
        if deltas is None:
            continue
        if len(deltas) != n:
            raise ValueError(f"Shape key {key_name!r} length {len(deltas)} != basis length {n}")
        for i, d in enumerate(deltas):
            out[i][0] += weight * d[0]
            out[i][1] += weight * d[1]
            out[i][2] += weight * d[2]
    return [(v[0], v[1], v[2]) for v in out]


def compute_regressed_joints(
    deformed_verts: Sequence[tuple[float, float, float]],
    bone_anchor_groups: Mapping[str, tuple[Sequence[int], Sequence[int]]],
    min_bone_len_m: float = 0.01,
) -> dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]:
    """Recompute exact bone (head, tail) pivots J(beta) from deformed anchor vertex rings."""
    def _centroid(indices: Sequence[int]) -> tuple[float, float, float]:
        if not indices:
            raise ValueError("Joint anchor index list cannot be empty")
        sx = sy = sz = 0.0
        for idx in indices:
            vx, vy, vz = deformed_verts[idx]
            sx += vx
            sy += vy
            sz += vz
        inv = 1.0 / float(len(indices))
        return (round(sx * inv, 6), round(sy * inv, 6), round(sz * inv, 6))

    regressed: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {}
    for bone_name, (head_ids, tail_ids) in bone_anchor_groups.items():
        head = _centroid(head_ids)
        tail = _centroid(tail_ids)
        dx = tail[0] - head[0]
        dy = tail[1] - head[1]
        dz = tail[2] - head[2]
        length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if length < min_bone_len_m:
            raise ValueError(f"Regressed bone {bone_name!r} collapsed to length {length:.5f}m < {min_bone_len_m}m")
        regressed[bone_name] = (head, tail)
    return regressed


# ---------------------------------------------------------------------------
# Blender 5.3 Headless Execution
# ---------------------------------------------------------------------------

def _parse_shape_assignments(items: Sequence[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for raw in items:
        if "=" not in raw:
            raise ValueError(f"Expected KEY=VALUE for --shape, got {raw!r}")
        k, v = raw.split("=", 1)
        out[k.strip()] = float(v.strip())
    return out


def run_blender_joint_regression(args: argparse.Namespace) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("joint_regressor.py requires Blender 5.3 bpy runtime")

    protected = tuple(DEFAULT_PROTECTED_SEGMENTS) + tuple(args.protect_dir)
    out_blend = guard_output_path(args.out_blend, protected_segments=protected)
    os.makedirs(os.path.dirname(out_blend) or ".", exist_ok=True)
    betas = _parse_shape_assignments(args.shape)

    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.in_blend))
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not arms or not meshes:
        raise RuntimeError(f"Input .blend must contain an Armature and MESH (found arms={len(arms)}, meshes={len(meshes)})")

    arm = arms[0]
    body = next((o for o in meshes if o.data.shape_keys is not None), meshes[0])

    applied_keys: dict[str, float] = {}
    if body.data.shape_keys is not None:
        for k, val in betas.items():
            kb = body.data.shape_keys.key_blocks.get(k)
            if kb is not None:
                kb.value = val
                applied_keys[k] = val

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    ev_me = ev.to_mesh()
    try:
        mw = ev.matrix_world
        arm_inv = arm.matrix_world.inverted()
        deformed = [tuple(arm_inv @ (mw @ v.co)) for v in ev_me.vertices]
    finally:
        ev.to_mesh_clear()

    # Discover anchor groups following `JNT_HEAD_<Bone>` / `JNT_TAIL_<Bone>` convention
    gnames = [g.name for g in body.vertex_groups]
    vg_verts: dict[str, list[int]] = {n: [] for n in gnames}
    for v in body.data.vertices:
        for g in v.groups:
            if g.weight > 0.5 and g.group < len(gnames):
                vg_verts[gnames[g.group]].append(v.index)

    bone_anchors: dict[str, tuple[list[int], list[int]]] = {}
    for b in arm.data.bones:
        h_ids = vg_verts.get(f"JNT_HEAD_{b.name}", [])
        t_ids = vg_verts.get(f"JNT_TAIL_{b.name}", [])
        if h_ids and t_ids:
            bone_anchors[b.name] = (h_ids, t_ids)

    regressed = compute_regressed_joints(deformed, bone_anchors) if bone_anchors else {}

    if regressed:
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            for bname, (head, tail) in regressed.items():
                eb = arm.data.edit_bones.get(bname)
                if eb is not None:
                    eb.head = Vector(head)
                    eb.tail = Vector(tail)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")

    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    report: dict[str, Any] = {
        "ok": True,
        "pass": True,
        "in_blend": os.path.abspath(args.in_blend).replace("\\", "/"),
        "out_blend": out_blend.replace("\\", "/"),
        "applied_shape_keys": applied_keys,
        "regressed_bones": sorted(regressed.keys()),
        "regressed_count": len(regressed),
    }
    if args.receipt:
        receipt_path = guard_output_path(args.receipt, protected_segments=protected)
        report["receipt_path"] = atomic_write_json(receipt_path, report).replace("\\", "/")
    return report


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Apply Shape Keys and recompute EditBone pivots in Blender 5.3.")
    ap.add_argument("--in-blend", required=True)
    ap.add_argument("--out-blend", required=True)
    ap.add_argument("--shape", action="append", default=[], help="Shape key assignment KEY=FLOAT (repeatable)")
    ap.add_argument("--protect-dir", action="append", default=[], help="Extra protected output path segments")
    ap.add_argument("--receipt", default="", help="Optional atomic JSON receipt output path")
    return ap.parse_args(argv)


def main() -> None:
    args = _parse_args()
    res = run_blender_joint_regression(args)
    print("@@JSON@@" + json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
