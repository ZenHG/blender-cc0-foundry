# SPDX-License-Identifier: GPL-3.0-only
"""Headless Blender 5.3+ Native 2D-Pattern Cloth Sewing Compiler (cloth_sewing_garment.py).

Pure-CC0 decoupled garment stage (zero paid cloth suites, zero AI weights):
  1. Creates a clean collision mannequin (or loads an optional CC0 `--base-blend` mesh)
     seated at Z=0 facing -Y.
  2. Constructs flat/ruled uniform-quad 2D garment panels (`coat_skirt` with center-front
     slit, or `shoulder_cloak`) carrying distortion-free planar [0..1] UVs and loose
     side-seam sewing edges (zero faces bridging the legs).
  3. Runs Blender native `Cloth` modifier with `use_sewing_springs=True` and body
     `Collision` (>= 12 mm outer margin) for `--sim-frames` frames.
  4. Evaluates & freezes the draped mesh, strips loose sewing edges, welds only closed
     side seams (preserving the physical front slit), adds optional `Solidify`, paints
     clean `Skirt_F/B/L/R` or `Cloak_01..03` weights with strictly 0.0 leg-bone weights,
     and verifies quad topology, UV bounds, and minimum clearance to the collision body.

Headless run:
  blender -b -X -Y --python-exit-code 1 -P foundry/cloth_sewing_garment.py -- \
      --garment coat_skirt --out-dir ./out/sewing --save-blend --require-pass
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from typing import Any, Sequence

try:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Matrix, Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore
except ImportError:  # Allow pure-Python import for unit tests
    bmesh = None  # type: ignore
    bpy = None  # type: ignore
    Matrix = None  # type: ignore
    Vector = None  # type: ignore
    BVHTree = None  # type: ignore


DEFAULT_PROTECTED_SEGMENTS: tuple[str, ...] = ("/foundry/", "/gates/", "/skills/", "/recipes/", "/.github/")
SUPPORTED_GARMENTS: tuple[str, ...] = ("coat_skirt", "shoulder_cloak")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Blender 5.3+ native 2D Cloth Sewing decoupled garment generator.")
    ap.add_argument("--garment", choices=SUPPORTED_GARMENTS, default="coat_skirt")
    ap.add_argument("--base-blend", default="", help="Optional CC0 base .blend providing collision body meshes")
    ap.add_argument("--out-dir", default="./out/sewing")
    ap.add_argument("--name", default="", help="Output base name (defaults to sewn_<garment>)")
    ap.add_argument("--sim-frames", type=int, default=36, help="Cloth sewing simulation frames (default 36)")
    ap.add_argument("--sewing-force", type=float, default=10.0, help="Max sewing spring force (default 10.0)")
    ap.add_argument("--collision-margin", type=float, default=0.014, help="Body collision clearance in meters (default 0.014)")
    ap.add_argument("--weld-dist", type=float, default=0.012, help="Max side-seam weld distance in meters (default 0.012)")
    ap.add_argument("--solidify-mm", type=float, default=0.0, help="Optional Solidify thickness in mm (0 = single-shell quad)")
    ap.add_argument("--min-clearance-mm", type=float, default=4.0, help="Minimum allowed garment-to-body clearance (mm)")
    ap.add_argument("--protect-dir", action="append", default=[], help="Extra protected directory segment")
    ap.add_argument("--save-blend", action="store_true", help="Save .blend with mannequin + frozen garment")
    ap.add_argument("--require-pass", action="store_true", help="Exit with code 3 when QA checks fail")
    return ap.parse_args(argv)


def guard_output_path(path: str, protected_segments: Sequence[str] = DEFAULT_PROTECTED_SEGMENTS) -> str:
    abs_path = os.path.abspath(path)
    norm = abs_path.replace("\\", "/").lower() + "/"
    for seg in protected_segments:
        clean = seg.replace("\\", "/").lower().strip("/")
        if clean and f"/{clean}/" in norm:
            raise ValueError(f"Refusing to write sewing output into protected directory '/{clean}/': {abs_path}")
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


def _set_attr_safe(obj: Any, attr: str, value: Any, trace: dict[str, Any]) -> None:
    if hasattr(obj, attr):
        setattr(obj, attr, value)
        trace[attr] = value
    else:
        trace[f"missing:{attr}"] = value


# ---------------------------------------------------------------------------
# Pure-Python Pattern Spec & Weight Partition (testable w/o bpy)
# ---------------------------------------------------------------------------

def compute_coat_skirt_chain_weights(x: float, y: float, z: float, z_bot: float, z_top: float) -> dict[str, float]:
    """Assign normalized Pelvis + Skirt_F/B/L/R weights with strictly ZERO leg bones.

    Blender convention: +Z up, -Y forward, +X character-left.
    """
    span = max(1e-6, z_top - z_bot)
    t_up = max(0.0, min(1.0, (z - z_bot) / span))
    pelvis_w = max(0.0, (t_up - 0.55) / 0.45) * 0.65
    skirt_total = 1.0 - pelvis_w

    ang = math.atan2(x, -y)  # 0 at front (-Y), +pi/2 at left (+X), +/-pi at back (+Y)
    raw = {
        "Skirt_F": max(0.0, math.cos(ang)) ** 2,
        "Skirt_B": max(0.0, -math.cos(ang)) ** 2,
        "Skirt_L": max(0.0, math.sin(ang)) ** 2,
        "Skirt_R": max(0.0, -math.sin(ang)) ** 2,
    }
    s = sum(raw.values())
    if s < 1e-8:
        raw["Skirt_B"] = 1.0
        s = 1.0

    weights: dict[str, float] = {}
    if pelvis_w > 1e-4:
        weights["Pelvis"] = round(pelvis_w, 6)
    for k, v in raw.items():
        w = skirt_total * (v / s)
        if w > 1e-4:
            weights[k] = round(w, 6)

    top4 = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)[:4]
    norm = sum(w for _, w in top4)
    return {k: round(w / norm, 6) for k, w in top4}


def compute_cloak_chain_weights(z: float, z_bot: float, z_top: float) -> dict[str, float]:
    """Assign smooth Chest -> Cloak_01 -> Cloak_02 -> Cloak_03 weights (zero leg bones)."""
    span = max(1e-6, z_top - z_bot)
    t_down = max(0.0, min(1.0, (z_top - z) / span))
    tiers = ("Chest", "Cloak_01", "Cloak_02", "Cloak_03")
    pos = t_down * (len(tiers) - 1)
    i0 = min(len(tiers) - 2, int(math.floor(pos)))
    frac = pos - i0
    w0 = 1.0 - frac
    w1 = frac
    out: dict[str, float] = {}
    if w0 > 1e-4:
        out[tiers[i0]] = round(w0, 6)
    if w1 > 1e-4:
        out[tiers[i0 + 1]] = round(w1, 6)
    return out


# ---------------------------------------------------------------------------
# Blender 5.3 Mannequin & 2D Pattern Builders
# ---------------------------------------------------------------------------

def _build_collision_mannequin(scene: Any) -> Any:
    """Create a stylized 1.22m humanoid collision proxy seated at Z=0, facing -Y."""
    bm = bmesh.new()

    def _add_part(fn: str, mat: Any, **kwargs: Any) -> None:
        if fn == "cone":
            ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, **kwargs)
        else:
            ret = bmesh.ops.create_uvsphere(bm, **kwargs)
        bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])

    for sx in (-1.0, 1.0):
        _add_part(
            "cone",
            Matrix.Translation(Vector((sx * 0.088, 0.0, 0.28))),
            segments=20,
            radius1=0.056,
            radius2=0.072,
            depth=0.52,
        )
    _add_part(
        "cone",
        Matrix.Translation(Vector((0.0, 0.0, 0.56))) @ Matrix.Diagonal((1.05, 0.84, 1.0, 1.0)),
        segments=24,
        radius1=0.145,
        radius2=0.132,
        depth=0.16,
    )
    _add_part(
        "cone",
        Matrix.Translation(Vector((0.0, 0.0, 0.77))) @ Matrix.Diagonal((1.10, 0.80, 1.0, 1.0)),
        segments=24,
        radius1=0.132,
        radius2=0.175,
        depth=0.30,
    )
    _add_part(
        "sphere",
        Matrix.Translation(Vector((0.0, 0.0, 1.05))) @ Matrix.Diagonal((0.92, 1.0, 1.08, 1.0)),
        u_segments=20,
        v_segments=14,
        radius=0.105,
    )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("CC0_Collision_Mannequin")
    bm.to_mesh(me)
    bm.free()

    obj = bpy.data.objects.new("CC0_Collision_Mannequin", me)
    scene.collection.objects.link(obj)
    obj.modifiers.new("Collision_Body", "COLLISION")
    if hasattr(obj, "collision") and obj.collision is not None:
        obj.collision.thickness_outer = 0.012
        obj.collision.thickness_inner = 0.01
        obj.collision.damping = 0.45
    return obj


def _make_panel_grid(
    bm: Any,
    uv_layer: Any,
    cols: int,
    rows: int,
    pos_fn: Any,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
) -> list[list[Any]]:
    """Build an all-quad panel grid with exact planar 2D UV mapping."""
    grid: list[list[Any]] = []
    for r in range(rows + 1):
        tv = float(r) / float(rows)
        row_verts: list[Any] = []
        for c in range(cols + 1):
            tu = float(c) / float(cols)
            row_verts.append(bm.verts.new(pos_fn(tu, tv)))
        grid.append(row_verts)

    u0, u1 = u_range
    v0, v1 = v_range
    for r in range(rows):
        tv0 = v0 + (v1 - v0) * (float(r) / float(rows))
        tv1 = v0 + (v1 - v0) * (float(r + 1) / float(rows))
        for c in range(cols):
            tu0 = u0 + (u1 - u0) * (float(c) / float(cols))
            tu1 = u0 + (u1 - u0) * (float(c + 1) / float(cols))
            v_a = grid[r][c]
            v_b = grid[r][c + 1]
            v_c = grid[r + 1][c + 1]
            v_d = grid[r + 1][c]
            f = bm.faces.new((v_a, v_b, v_c, v_d))
            uvs = ((tu0, tv0), (tu1, tv0), (tu1, tv1), (tu0, tv1))
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
    return grid


def build_coat_skirt_pattern(scene: Any) -> tuple[Any, list[tuple[int, int]], tuple[float, float]]:
    """Build 3 uniform-quad 2D coat-skirt panels (front-L, front-R, back) with loose side seams."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    z_top = 0.59
    z_bot = 0.16
    rows = 14
    rx_top, ry_top = 0.190, 0.165
    rx_bot, ry_bot = 0.255, 0.230

    def _arc_pos(theta_a: float, theta_b: float, radial_pad: float):
        def _fn(tu: float, tv: float) -> Vector:
            th = theta_a + (theta_b - theta_a) * tu
            rx = rx_bot + (rx_top - rx_bot) * tv + radial_pad * (1.0 - tv)
            ry = ry_bot + (ry_top - ry_bot) * tv + radial_pad * (1.0 - tv)
            z = z_bot + (z_top - z_bot) * tv
            return Vector((math.sin(th) * rx, -math.cos(th) * ry, z))
        return _fn

    g_fl = _make_panel_grid(
        bm, uv_layer, cols=6, rows=rows,
        pos_fn=_arc_pos(math.radians(10.0), math.radians(78.0), 0.018),
        u_range=(0.03, 0.24), v_range=(0.05, 0.95),
    )
    g_fr = _make_panel_grid(
        bm, uv_layer, cols=6, rows=rows,
        pos_fn=_arc_pos(math.radians(-78.0), math.radians(-10.0), 0.018),
        u_range=(0.27, 0.48), v_range=(0.05, 0.95),
    )
    g_bk = _make_panel_grid(
        bm, uv_layer, cols=12, rows=rows,
        pos_fn=_arc_pos(math.radians(102.0), math.radians(258.0), 0.018),
        u_range=(0.52, 0.97), v_range=(0.05, 0.95),
    )

    seam_pairs_verts: list[tuple[Any, Any]] = []
    for r in range(rows + 1):
        v_fl_outer = g_fl[r][-1]
        v_bk_left = g_bk[r][0]
        bm.edges.new((v_fl_outer, v_bk_left))
        seam_pairs_verts.append((v_fl_outer, v_bk_left))

        v_fr_outer = g_fr[r][0]
        v_bk_right = g_bk[r][-1]
        bm.edges.new((v_fr_outer, v_bk_right))
        seam_pairs_verts.append((v_fr_outer, v_bk_right))

    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    pin_indices = sorted({v.index for g in (g_fl, g_fr, g_bk) for v in g[-1]})
    seam_pairs = [(a.index, b.index) for a, b in seam_pairs_verts]

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("part_coat_skirt")
    bm.to_mesh(me)
    bm.free()
    if len(me.polygons) > 0:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))

    obj = bpy.data.objects.new("part_coat_skirt", me)
    scene.collection.objects.link(obj)
    vg_pin = obj.vertex_groups.new(name="Pin_Waist")
    vg_pin.add(pin_indices, 1.0, "REPLACE")

    return obj, seam_pairs, (z_bot, z_top)


def build_shoulder_cloak_pattern(scene: Any) -> tuple[Any, list[tuple[int, int]], tuple[float, float]]:
    """Build an all-quad draped shoulder cloak panel anchored across upper back/shoulders."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    z_top = 0.90
    z_bot = 0.24
    rows = 16
    cols = 12

    def _cloak_pos(tu: float, tv: float) -> Vector:
        th = math.radians(105.0) + math.radians(150.0) * tu
        rx = 0.275 - 0.085 * tv
        ry = 0.235 - 0.070 * tv
        z = z_bot + (z_top - z_bot) * tv
        return Vector((math.sin(th) * rx, -math.cos(th) * ry + 0.025, z))

    grid = _make_panel_grid(
        bm, uv_layer, cols=cols, rows=rows,
        pos_fn=_cloak_pos,
        u_range=(0.05, 0.95), v_range=(0.05, 0.95),
    )

    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    pin_indices = [v.index for v in grid[-1]]

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("part_cloak")
    bm.to_mesh(me)
    bm.free()
    if len(me.polygons) > 0:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))

    obj = bpy.data.objects.new("part_cloak", me)
    scene.collection.objects.link(obj)
    vg_pin = obj.vertex_groups.new(name="Pin_Waist")
    vg_pin.add(pin_indices, 1.0, "REPLACE")

    return obj, [], (z_bot, z_top)


def run_cloth_sewing_sim(
    scene: Any,
    garment_obj: Any,
    sim_frames: int,
    sewing_force: float,
    collision_margin: float,
) -> dict[str, Any]:
    trace: dict[str, Any] = {}
    mod = garment_obj.modifiers.new("Cloth_Sewing", "CLOTH")
    cs = mod.settings
    _set_attr_safe(cs, "quality", 6, trace)
    _set_attr_safe(cs, "mass", 0.35, trace)
    _set_attr_safe(cs, "tension_stiffness", 18.0, trace)
    _set_attr_safe(cs, "compression_stiffness", 15.0, trace)
    _set_attr_safe(cs, "shear_stiffness", 12.0, trace)
    _set_attr_safe(cs, "bending_stiffness", 0.8, trace)
    _set_attr_safe(cs, "use_sewing_springs", True, trace)
    _set_attr_safe(cs, "sewing_force_max", float(sewing_force), trace)
    _set_attr_safe(cs, "vertex_group_mass", "Pin_Waist", trace)

    cset = mod.collision_settings
    _set_attr_safe(cset, "use_collision", True, trace)
    _set_attr_safe(cset, "distance_min", float(collision_margin), trace)
    _set_attr_safe(cset, "use_self_collision", True, trace)
    _set_attr_safe(cset, "self_distance_min", 0.008, trace)

    scene.frame_start = 1
    scene.frame_end = max(2, int(sim_frames))
    for f in range(1, scene.frame_end + 1):
        scene.frame_set(f)
        bpy.context.view_layer.update()

    return trace


def freeze_and_clean_garment(
    garment_obj: Any,
    seam_pairs: Sequence[tuple[int, int]],
    weld_dist: float,
    solidify_mm: float,
    garment_kind: str,
    z_bounds: tuple[float, float],
) -> dict[str, Any]:
    dg = bpy.context.evaluated_depsgraph_get()
    ev = garment_obj.evaluated_get(dg)
    ev_me = ev.to_mesh()
    try:
        bm = bmesh.new()
        bm.from_mesh(ev_me)
    finally:
        ev.to_mesh_clear()

    for m in list(garment_obj.modifiers):
        garment_obj.modifiers.remove(m)

    loose_edges = [e for e in bm.edges if not e.link_faces]
    loose_removed = len(loose_edges)
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")

    bm.verts.ensure_lookup_table()
    seam_verts = []
    for a_idx, b_idx in seam_pairs:
        if a_idx < len(bm.verts) and b_idx < len(bm.verts):
            va, vb = bm.verts[a_idx], bm.verts[b_idx]
            if (va.co - vb.co).length <= weld_dist:
                seam_verts.extend([va, vb])
    welded_candidates = len(set(seam_verts))
    if seam_verts:
        bmesh.ops.remove_doubles(bm, verts=list(set(seam_verts)), dist=weld_dist)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(garment_obj.data)
    bm.free()

    if solidify_mm > 0.0:
        sol = garment_obj.modifiers.new("Solidify_Coat", "SOLIDIFY")
        sol.thickness = float(solidify_mm) * 0.001
        sol.offset = 1.0
        bpy.context.view_layer.update()
        dg2 = bpy.context.evaluated_depsgraph_get()
        ev2 = garment_obj.evaluated_get(dg2)
        me2 = ev2.to_mesh()
        try:
            bm2 = bmesh.new()
            bm2.from_mesh(me2)
        finally:
            ev2.to_mesh_clear()
        garment_obj.modifiers.remove(sol)
        bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:])
        bm2.to_mesh(garment_obj.data)
        bm2.free()

    me = garment_obj.data
    if len(me.polygons) > 0:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()

    garment_obj.vertex_groups.clear()
    z_bot, z_top = z_bounds
    vg_cache: dict[str, Any] = {}
    for v in me.vertices:
        w = (
            compute_coat_skirt_chain_weights(v.co.x, v.co.y, v.co.z, z_bot, z_top)
            if garment_kind == "coat_skirt"
            else compute_cloak_chain_weights(v.co.z, z_bot, z_top)
        )
        for bname, weight in w.items():
            vg = vg_cache.get(bname)
            if vg is None:
                vg = garment_obj.vertex_groups.new(name=bname)
                vg_cache[bname] = vg
            vg.add([v.index], weight, "REPLACE")

    # Neutral-gray tint-ready material (saturation = 0.0 <= 0.25)
    mat = bpy.data.materials.new("Mat_Cloak")
    mat.use_backface_culling = False
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.58, 0.58, 0.58, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.78
        bsdf.inputs["Metallic"].default_value = 0.0
    me.materials.clear()
    me.materials.append(mat)

    return {
        "loose_sewing_edges_removed": loose_removed,
        "seam_weld_candidates": welded_candidates,
        "vertex_groups": sorted(vg_cache.keys()),
    }


def audit_sewn_garment(garment_obj: Any, body_objs: Sequence[Any]) -> dict[str, Any]:
    me = garment_obj.data
    n_polys = len(me.polygons)
    n_quads = sum(1 for p in me.polygons if len(p.vertices) == 4)
    n_tris = sum(max(0, len(p.vertices) - 2) for p in me.polygons)
    quad_pct = round(100.0 * n_quads / n_polys, 2) if n_polys > 0 else 0.0

    uv_layer = me.uv_layers.active
    uv_in_unit = True
    if uv_layer is not None and len(uv_layer.data) > 0:
        for d in uv_layer.data:
            if not (0.0 <= d.uv[0] <= 1.0 and 0.0 <= d.uv[1] <= 1.0):
                uv_in_unit = False
                break
    else:
        uv_in_unit = False

    dg = bpy.context.evaluated_depsgraph_get()
    b_verts: list[Any] = []
    b_tris: list[tuple[int, int, int]] = []
    for ob in body_objs:
        ev = ob.evaluated_get(dg)
        bme = ev.to_mesh()
        try:
            bme.calc_loop_triangles()
            off = len(b_verts)
            mw = ev.matrix_world
            b_verts.extend(mw @ v.co for v in bme.vertices)
            b_tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in bme.loop_triangles)
        finally:
            ev.to_mesh_clear()

    min_clearance_mm = 0.0
    overlaps = 0
    if b_tris:
        body_bvh = BVHTree.FromPolygons(b_verts, b_tris, epsilon=0.0)
        gw = garment_obj.matrix_world
        g_verts = [gw @ v.co for v in me.vertices]
        me.calc_loop_triangles()
        g_tris = [(t.vertices[0], t.vertices[1], t.vertices[2]) for t in me.loop_triangles]
        g_bvh = BVHTree.FromPolygons(g_verts, g_tris, epsilon=0.0)
        overlaps = len(g_bvh.overlap(body_bvh))

        min_dist = math.inf
        for v in g_verts:
            _loc, _nrm, _idx, dist = body_bvh.find_nearest(v)
            if dist is not None and dist < min_dist:
                min_dist = dist
        min_clearance_mm = round(min_dist * 1000.0, 3) if math.isfinite(min_dist) else 0.0

    zs = [(garment_obj.matrix_world @ v.co).z for v in me.vertices]
    min_z = round(min(zs), 4) if zs else 0.0

    return {
        "polygons": n_polys,
        "quads": n_quads,
        "quad_pct": quad_pct,
        "evaluated_tris": n_tris,
        "has_unit_uv": uv_in_unit,
        "body_bvh_overlaps": overlaps,
        "min_clearance_mm": min_clearance_mm,
        "min_z_m": min_z,
    }


def main() -> None:
    if bpy is None:
        raise RuntimeError("Blender bpy module unavailable; invoke inside Blender 5.3+ headless")

    t0 = time.time()
    args = parse_args()
    out_name = args.name or f"sewn_{args.garment}"
    protected = tuple(DEFAULT_PROTECTED_SEGMENTS) + tuple(args.protect_dir)
    out_dir = guard_output_path(args.out_dir, protected_segments=protected)
    os.makedirs(out_dir, exist_ok=True)

    if args.base_blend:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.base_blend))
        scene = bpy.context.scene
        body_objs = [o for o in scene.objects if o.type == "MESH"]
        for ob in body_objs:
            if not any(m.type == "COLLISION" for m in ob.modifiers):
                ob.modifiers.new("Collision_Body", "COLLISION")
            if hasattr(ob, "collision") and ob.collision is not None:
                ob.collision.thickness_outer = 0.012
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        body_objs = [_build_collision_mannequin(scene)]

    if args.garment == "coat_skirt":
        garment_obj, seam_pairs, z_bounds = build_coat_skirt_pattern(scene)
    else:
        garment_obj, seam_pairs, z_bounds = build_shoulder_cloak_pattern(scene)

    cloth_trace = run_cloth_sewing_sim(
        scene,
        garment_obj=garment_obj,
        sim_frames=args.sim_frames,
        sewing_force=args.sewing_force,
        collision_margin=args.collision_margin,
    )
    freeze_info = freeze_and_clean_garment(
        garment_obj=garment_obj,
        seam_pairs=seam_pairs,
        weld_dist=args.weld_dist,
        solidify_mm=args.solidify_mm,
        garment_kind=args.garment,
        z_bounds=z_bounds,
    )
    audit = audit_sewn_garment(garment_obj, body_objs)

    blend_path = ""
    if args.save_blend:
        blend_path = os.path.join(out_dir, f"{out_name}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    garment_obj.select_set(True)
    bpy.context.view_layer.objects.active = garment_obj

    glb_path = os.path.join(out_dir, f"{out_name}.glb")
    res = bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_tangents=False,
        export_materials="EXPORT",
    )
    if res != {"FINISHED"} or not os.path.isfile(glb_path) or os.path.getsize(glb_path) == 0:
        raise RuntimeError(f"glTF export failed: res={res}, path={glb_path}")

    errors: list[str] = []
    if audit["quad_pct"] < 99.0:
        errors.append(f"sewn garment quad ratio {audit['quad_pct']}% < 99.0%")
    if not audit["has_unit_uv"]:
        errors.append("sewn garment missing clean [0..1] planar UVs")
    if audit["body_bvh_overlaps"] > 0:
        errors.append(f"sewn garment intersects collision body ({audit['body_bvh_overlaps']} BVH overlaps)")
    if audit["min_clearance_mm"] < args.min_clearance_mm:
        errors.append(
            f"sewn garment min clearance {audit['min_clearance_mm']:.2f} mm < {args.min_clearance_mm:.2f} mm"
        )
    if audit["min_z_m"] < 0.0:
        errors.append(f"sewn garment penetrates floor (min_z={audit['min_z_m']:.4f} m)")

    report: dict[str, Any] = {
        "ok": True,
        "pass": len(errors) == 0,
        "license": "CC0-1.0",
        "ai_generated": False,
        "garment": args.garment,
        "elapsed_s": round(time.time() - t0, 3),
        "blender_version": bpy.app.version_string,
        "glb_path": glb_path.replace("\\", "/"),
        "glb_sha256": sha256_file(glb_path),
        "glb_bytes": os.path.getsize(glb_path),
        "blend_path": blend_path.replace("\\", "/") if blend_path else None,
        "cloth_trace": cloth_trace,
        "freeze": freeze_info,
        "audit": audit,
        "errors": errors,
    }
    atomic_write_json(os.path.join(out_dir, f"{out_name}_receipt.json"), report)
    print("@@JSON@@" + json.dumps(report, ensure_ascii=False))
    if args.require_pass and not report["pass"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
