# SPDX-License-Identifier: GPL-3.0-only
"""Headless Blender 5.3+ OpenVDB Volume Grid SDF Blockout Compiler (openvdb_sdf_blockout.py).

Pure-CC0 Stage 1 of blender-cc0-foundry (zero AI dependencies, zero paid add-ons):
  1. Builds parametric primitive assemblies in standard coordinate convention
     (+Z up, -Y forward, Z=0 grounded) using pure bmesh.
  2. Wires Blender 5.3+ native OpenVDB SDF Geometry Nodes:
     GeometryNodeMeshToSDFGrid -> GeometryNodeSDFGridBoolean (UNION & DIFFERENCE)
     -> GeometryNodeSDFGridFillet -> GeometryNodeGridToMesh.
  3. Extracts a single watertight manifold island, decimates within the <= 60k tris
     budget, seats min_z = 0.0, exports uncompressed GLB strictly outside protected
     source directories (defaults to ./out/sdf).
  4. Verifies topology via in-process bmesh AND external gates/glb_probe.py
     (water=True, open=0, nonman=0, comps=1, winding=True).

Headless run:
  blender -b -X -Y --python-exit-code 1 -P foundry/openvdb_sdf_blockout.py -- \
      --preset cuirass --out-dir ./out/sdf \
      --probe-python <python-with-numpy-scipy> --save-blend --require-pass
"""

from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from typing import Any, Sequence

try:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Euler, Matrix, Vector  # type: ignore
except ImportError:  # Allow pure-Python import for unit tests
    bmesh = None  # type: ignore
    bpy = None  # type: ignore
    Euler = None  # type: ignore
    Matrix = None  # type: ignore
    Vector = None  # type: ignore


DEFAULT_PROTECTED_SEGMENTS: tuple[str, ...] = ("/foundry/", "/gates/", "/skills/", "/recipes/", "/.github/")
REQUIRED_SDF_NODES: tuple[str, ...] = (
    "GeometryNodeMeshToSDFGrid",
    "GeometryNodeSDFGridBoolean",
    "GeometryNodeSDFGridFillet",
    "GeometryNodeGridToMesh",
)
SUPPORTED_PRESETS: tuple[str, ...] = ("cuirass", "pauldron", "plinth")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Blender 5.3+ OpenVDB SDF blockout + glb_probe QA compiler.")
    ap.add_argument(
        "--preset",
        choices=SUPPORTED_PRESETS,
        default="cuirass",
        help="Built-in pure-CC0 primitive assembly preset (default: cuirass)",
    )
    ap.add_argument(
        "--out-dir",
        default="./out/sdf",
        help="Sandbox output directory (default: ./out/sdf)",
    )
    ap.add_argument("--name", default="", help="Output base filename (defaults to sdf_<preset>_blockout)")
    ap.add_argument("--voxel-size", type=float, default=0.008, help="OpenVDB SDF voxel size in meters (default 0.008)")
    ap.add_argument("--band-width", type=int, default=4, help="OpenVDB narrow band half-width in voxels (default 4)")
    ap.add_argument("--fillet-iters", type=int, default=2, help="SDFGridFillet iterations for seam beveling (default 2)")
    ap.add_argument("--adaptivity", type=float, default=0.025, help="GridToMesh adaptivity [0..1] (default 0.025)")
    ap.add_argument("--target-tris", type=int, default=24_000, help="Decimate target triangle ceiling (default 24000)")
    ap.add_argument("--max-tris", type=int, default=60_000, help="Hard triangle budget (default 60000)")
    ap.add_argument(
        "--probe-python",
        default=os.environ.get("PYTHON_PROBE", ""),
        help="Python executable with numpy+scipy to run gates/glb_probe.py",
    )
    ap.add_argument("--protect-dir", action="append", default=[], help="Extra protected directory segment")
    ap.add_argument("--save-blend", action="store_true", help="Also save inspectable .blend with GN tree intact")
    ap.add_argument("--require-pass", action="store_true", help="Exit with code 3 if topology or glb_probe fails")
    return ap.parse_args(argv)


def find_repo_root(start_path: str) -> str:
    cur = os.path.abspath(start_path)
    if os.path.isfile(cur):
        cur = os.path.dirname(cur)
    for _ in range(8):
        if os.path.isfile(os.path.join(cur, "gates", "glb_probe.py")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.getcwd()


def guard_output_path(path: str, protected_segments: Sequence[str] = DEFAULT_PROTECTED_SEGMENTS) -> str:
    abs_path = os.path.abspath(path)
    norm = abs_path.replace("\\", "/").lower() + "/"
    for seg in protected_segments:
        clean = seg.replace("\\", "/").lower().strip("/")
        if clean and f"/{clean}/" in norm:
            raise ValueError(f"Refusing to write foundry output into protected directory '/{clean}/': {abs_path}")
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


# ---------------------------------------------------------------------------
# Pure bmesh Primitive Builders (zero bpy.ops context fragility)
# ---------------------------------------------------------------------------

def _make_mesh_object(name: str, bm: Any, col: Any) -> Any:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj


def _add_cone(
    name: str,
    col: Any,
    r1: float,
    r2: float,
    depth: float,
    loc: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    segments: int = 32,
) -> Any:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=r1,
        radius2=r2,
        depth=depth,
    )
    mat = (
        Matrix.Translation(Vector(loc))
        @ Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    )
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts[:])
    return _make_mesh_object(name, bm, col)


def _add_uv_sphere(
    name: str,
    col: Any,
    radius: float,
    loc: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    u_segs: int = 32,
    v_segs: int = 20,
) -> Any:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=radius)
    mat = (
        Matrix.Translation(Vector(loc))
        @ Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    )
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts[:])
    return _make_mesh_object(name, bm, col)


def _add_box(
    name: str,
    col: Any,
    size: tuple[float, float, float],
    loc: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Any:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    mat = (
        Matrix.Translation(Vector(loc))
        @ Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    )
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts[:])
    return _make_mesh_object(name, bm, col)


def build_blockout_source_collections(
    scene: Any,
    preset: str = "cuirass",
) -> tuple[Any, Any, Any]:
    """Create 3 primitive collections in standard coordinates (+Z up, -Y forward, Z=0 base)."""
    col_core = bpy.data.collections.new("SDF_Core_Union")
    col_armor = bpy.data.collections.new("SDF_Armor_Union")
    col_cut = bpy.data.collections.new("SDF_Detail_Cut")
    for c in (col_core, col_armor, col_cut):
        scene.collection.children.link(c)

    if preset == "pauldron":
        _add_uv_sphere("Pauldron_Dome", col_core, radius=0.145, loc=(0.0, 0.0, 0.14), scale=(1.12, 0.96, 0.85))
        _add_cone("Pauldron_Lame_1", col_armor, r1=0.155, r2=0.135, depth=0.07, loc=(0.0, 0.0, 0.075), scale=(1.12, 0.96, 1.0))
        _add_box("Pauldron_Ridge", col_armor, size=(0.036, 0.24, 0.06), loc=(0.0, 0.0, 0.235))
        _add_uv_sphere("Pauldron_Hollow", col_cut, radius=0.118, loc=(0.0, 0.0, 0.09), scale=(1.08, 0.92, 0.95))
        _add_cone("Pauldron_Emblem_Cut", col_cut, r1=0.042, r2=0.042, depth=0.05, loc=(0.0, -0.145, 0.145), rot_deg=(90.0, 0.0, 0.0), segments=6)
        return col_core, col_armor, col_cut

    if preset == "plinth":
        _add_cone("Plinth_Base", col_core, r1=0.36, r2=0.33, depth=0.07, loc=(0.0, 0.0, 0.035), segments=8)
        _add_cone("Plinth_Step", col_armor, r1=0.30, r2=0.28, depth=0.07, loc=(0.0, 0.0, 0.105), segments=8)
        _add_cone("Plinth_Rim", col_armor, r1=0.315, r2=0.315, depth=0.022, loc=(0.0, 0.0, 0.072), segments=8)
        _add_cone("Plinth_Top_Inlay_Cut", col_cut, r1=0.235, r2=0.235, depth=0.025, loc=(0.0, 0.0, 0.14), segments=8)
        return col_core, col_armor, col_cut

    # Default: "cuirass" — stylized armored bust-on-pedestal (~1.22m unit scale)
    _add_cone("Pedestal_Base", col_core, r1=0.31, r2=0.28, depth=0.09, loc=(0.0, 0.0, 0.045), segments=12)
    _add_cone("Skirt_Lower", col_core, r1=0.24, r2=0.16, depth=0.42, loc=(0.0, 0.0, 0.28), scale=(1.05, 0.88, 1.0))
    _add_cone("Torso_Cuirass", col_core, r1=0.16, r2=0.24, depth=0.40, loc=(0.0, -0.01, 0.66), scale=(1.12, 0.82, 1.0))
    _add_cone("Gorget_Collar", col_core, r1=0.145, r2=0.115, depth=0.14, loc=(0.0, 0.0, 0.90), scale=(1.05, 0.96, 1.0))
    _add_uv_sphere("Helm_Dome", col_core, radius=0.135, loc=(0.0, -0.005, 1.06), scale=(0.94, 1.04, 1.10))
    _add_box("Helm_Crest", col_core, size=(0.045, 0.22, 0.12), loc=(0.0, 0.01, 1.17), rot_deg=(-10.0, 0.0, 0.0))

    _add_uv_sphere(
        "Pauldron_L",
        col_armor,
        radius=0.145,
        loc=(0.245, -0.005, 0.785),
        rot_deg=(0.0, 18.0, 0.0),
        scale=(1.08, 0.95, 0.88),
    )
    _add_uv_sphere(
        "Pauldron_R",
        col_armor,
        radius=0.145,
        loc=(-0.245, -0.005, 0.785),
        rot_deg=(0.0, -18.0, 0.0),
        scale=(1.08, 0.95, 0.88),
    )
    _add_cone("Belt_Ring", col_armor, r1=0.185, r2=0.185, depth=0.075, loc=(0.0, 0.0, 0.47), scale=(1.10, 0.90, 1.0))
    _add_box("Chest_Keel", col_armor, size=(0.07, 0.10, 0.30), loc=(0.0, -0.175, 0.67), rot_deg=(12.0, 0.0, 0.0))

    _add_cone(
        "Cut_Chest_Emblem",
        col_cut,
        r1=0.072,
        r2=0.072,
        depth=0.09,
        loc=(0.0, -0.215, 0.68),
        rot_deg=(90.0, 0.0, 0.0),
        segments=6,
    )
    _add_box("Cut_Visor_Slit", col_cut, size=(0.17, 0.12, 0.032), loc=(0.0, -0.13, 1.055))
    _add_box("Cut_Back_Relief", col_cut, size=(0.14, 0.08, 0.18), loc=(0.0, 0.185, 0.68))

    return col_core, col_armor, col_cut


# ---------------------------------------------------------------------------
# Blender 5.3+ Geometry Nodes OpenVDB SDF Graph Builder
# ---------------------------------------------------------------------------

def _find_socket(sockets: Sequence[Any], candidates: Sequence[str], require_enabled: bool = True) -> Any:
    pool = [s for s in sockets if (not require_enabled or getattr(s, "enabled", True))]
    lower_map = {s.name.lower(): s for s in pool}
    for name in candidates:
        hit = lower_map.get(name.lower())
        if hit is not None:
            return hit
    if pool:
        return pool[0]
    raise RuntimeError(f"No matching socket among {[s.name for s in sockets]} for {candidates}")


def _set_optional_socket(node: Any, candidates: Sequence[str], value: Any) -> str | None:
    lower_map = {s.name.lower(): s for s in node.inputs if getattr(s, "enabled", True)}
    for name in candidates:
        sock = lower_map.get(name.lower())
        if sock is not None and hasattr(sock, "default_value"):
            sock.default_value = value
            return sock.name
    return None


def _wire_sdf_boolean(
    links: Any,
    bool_node: Any,
    operation: str,
    grid_outputs: Sequence[Any],
) -> dict[str, Any]:
    bool_node.operation = operation
    enabled_in = [s for s in bool_node.inputs if getattr(s, "enabled", True)]
    wired: list[str] = []

    if operation == "DIFFERENCE":
        s_main = _find_socket(enabled_in, ("Grid 1", "Grid"))
        rest = [s for s in enabled_in if s is not s_main]
        s_cut = _find_socket(rest, ("Grid 2", "Grid"))
        links.new(grid_outputs[0], s_main)
        wired.append(f"main->{s_main.name}")
        for g in grid_outputs[1:]:
            links.new(g, s_cut)
            wired.append(f"cut->{s_cut.name}")
    else:
        multi = next((s for s in enabled_in if getattr(s, "is_multi_input", False)), None)
        if multi is not None:
            for idx, g in enumerate(grid_outputs):
                links.new(g, multi)
                wired.append(f"in{idx}->{multi.name}(multi)")
        else:
            for idx, (sock, g) in enumerate(zip(enabled_in, grid_outputs)):
                links.new(g, sock)
                wired.append(f"in{idx}->{sock.name}")

    out_sock = _find_socket(bool_node.outputs, ("Grid", "SDF Grid"))
    return {"operation": operation, "wired": wired, "output": out_sock.name, "_out_sock": out_sock}


def build_sdf_node_tree(
    col_core: Any,
    col_armor: Any,
    col_cut: Any,
    voxel_size: float,
    band_width: int,
    fillet_iters: int,
    adaptivity: float,
) -> tuple[Any, dict[str, Any]]:
    ng = bpy.data.node_groups.new("NG_OpenVDB_SDF_Blockout", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")

    nodes = ng.nodes
    links = ng.links
    trace: dict[str, Any] = {"nodes": {}}

    for bl_id in REQUIRED_SDF_NODES:
        if not hasattr(bpy.types, bl_id):
            raise RuntimeError(
                f"Required Blender 5.0+ OpenVDB SDF node {bl_id!r} not registered in {bpy.app.version_string}"
            )

    def _col_to_sdf(col: Any, tag: str, y_off: float) -> Any:
        n_col = nodes.new("GeometryNodeCollectionInfo")
        n_col.location = (-900, y_off)
        n_col.transform_space = "RELATIVE"
        _find_socket(n_col.inputs, ("Collection",)).default_value = col

        n_real = nodes.new("GeometryNodeRealizeInstances")
        n_real.location = (-680, y_off)
        links.new(_find_socket(n_col.outputs, ("Instances", "Geometry")), _find_socket(n_real.inputs, ("Geometry",)))

        n_sdf = nodes.new("GeometryNodeMeshToSDFGrid")
        n_sdf.location = (-440, y_off)
        links.new(_find_socket(n_real.outputs, ("Geometry",)), _find_socket(n_sdf.inputs, ("Mesh", "Geometry")))
        vs_name = _set_optional_socket(n_sdf, ("Voxel Size",), float(voxel_size))
        bw_name = _set_optional_socket(n_sdf, ("Band Width",), int(band_width))
        out_sock = _find_socket(n_sdf.outputs, ("SDF Grid", "Grid"))
        trace["nodes"][f"MeshToSDFGrid_{tag}"] = {
            "inputs": [s.name for s in n_sdf.inputs if getattr(s, "enabled", True)],
            "set": {"voxel_size": vs_name, "band_width": bw_name},
            "output": out_sock.name,
        }
        return out_sock

    g_core = _col_to_sdf(col_core, "core", 260.0)
    g_armor = _col_to_sdf(col_armor, "armor", 0.0)
    g_cut = _col_to_sdf(col_cut, "cut", -260.0)

    n_union = nodes.new("GeometryNodeSDFGridBoolean")
    n_union.location = (-160, 130.0)
    u_info = _wire_sdf_boolean(links, n_union, "UNION", [g_core, g_armor])
    trace["nodes"]["SDFGridBoolean_union"] = {k: v for k, v in u_info.items() if not k.startswith("_")}

    n_diff = nodes.new("GeometryNodeSDFGridBoolean")
    n_diff.location = (80, 0.0)
    d_info = _wire_sdf_boolean(links, n_diff, "DIFFERENCE", [u_info["_out_sock"], g_cut])
    trace["nodes"]["SDFGridBoolean_diff"] = {k: v for k, v in d_info.items() if not k.startswith("_")}

    n_fillet = nodes.new("GeometryNodeSDFGridFillet")
    n_fillet.location = (320, 0.0)
    links.new(d_info["_out_sock"], _find_socket(n_fillet.inputs, ("Grid", "SDF Grid")))
    it_name = _set_optional_socket(n_fillet, ("Iterations",), int(fillet_iters))
    rad_name = _set_optional_socket(n_fillet, ("Width", "Radius"), float(voxel_size * 2.0))
    fillet_out = _find_socket(n_fillet.outputs, ("Grid", "SDF Grid"))
    trace["nodes"]["SDFGridFillet"] = {
        "inputs": [s.name for s in n_fillet.inputs if getattr(s, "enabled", True)],
        "set": {"iterations": it_name, "radius_or_width": rad_name},
        "output": fillet_out.name,
    }

    n_mesh = nodes.new("GeometryNodeGridToMesh")
    n_mesh.location = (560, 0.0)
    links.new(fillet_out, _find_socket(n_mesh.inputs, ("Grid", "SDF Grid")))
    th_name = _set_optional_socket(n_mesh, ("Threshold",), 0.0)
    ad_name = _set_optional_socket(n_mesh, ("Adaptivity",), float(adaptivity))
    mesh_out = _find_socket(n_mesh.outputs, ("Mesh", "Geometry"))
    trace["nodes"]["GridToMesh"] = {
        "inputs": [s.name for s in n_mesh.inputs if getattr(s, "enabled", True)],
        "set": {"threshold": th_name, "adaptivity": ad_name},
        "output": mesh_out.name,
    }

    n_out = nodes.new("NodeGroupOutput")
    n_out.location = (800, 0.0)
    links.new(mesh_out, _find_socket(n_out.inputs, ("Geometry",)))

    return ng, trace


# ---------------------------------------------------------------------------
# Post-SDF Manifold Cleanup, Grounding & Verification
# ---------------------------------------------------------------------------

def _largest_face_island_only(bm: Any) -> int:
    bm.faces.ensure_lookup_table()
    if not bm.faces:
        return 0
    visited = [False] * len(bm.faces)
    islands: list[list[Any]] = []
    for f in bm.faces:
        if visited[f.index]:
            continue
        comp: list[Any] = []
        q: deque[Any] = deque([f])
        visited[f.index] = True
        while q:
            cur = q.popleft()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if not visited[lf.index]:
                        visited[lf.index] = True
                        q.append(lf)
        islands.append(comp)
    if len(islands) > 1:
        biggest = max(islands, key=len)
        keep = set(biggest)
        to_del = [f for f in bm.faces if f not in keep]
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        loose_edges = [e for e in bm.edges if not e.link_faces]
        if loose_edges:
            bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
        loose_verts = [v for v in bm.verts if not v.link_faces]
        if loose_verts:
            bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    return len(islands)


def _measure_bmesh_topology(me: Any) -> dict[str, Any]:
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.verts.ensure_lookup_table()

        open_e = sum(1 for e in bm.edges if len(e.link_faces) == 1)
        nonman_e = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        tris = sum(max(0, len(f.verts) - 2) for f in bm.faces)

        visited = [False] * len(bm.faces)
        comps = 0
        for f in bm.faces:
            if visited[f.index]:
                continue
            comps += 1
            q: deque[Any] = deque([f])
            visited[f.index] = True
            while q:
                cur = q.popleft()
                for e in cur.edges:
                    for lf in e.link_faces:
                        if not visited[lf.index]:
                            visited[lf.index] = True
                            q.append(lf)

        xs = [v.co.x for v in bm.verts]
        ys = [v.co.y for v in bm.verts]
        zs = [v.co.z for v in bm.verts]
        dims = (
            [round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4), round(max(zs) - min(zs), 4)]
            if bm.verts
            else [0.0, 0.0, 0.0]
        )
        min_z = round(min(zs), 5) if zs else 0.0

        return {
            "tris": tris,
            "verts": len(bm.verts),
            "open_edges": open_e,
            "nonman_edges": nonman_e,
            "comps": comps,
            "water": bool(open_e == 0 and nonman_e == 0 and comps == 1 and tris > 0),
            "dims_m": dims,
            "min_z_m": min_z,
        }
    finally:
        bm.free()


def bake_clean_sdf_mesh(
    host_obj: Any,
    name: str,
    target_tris: int,
) -> tuple[Any, dict[str, Any]]:
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = host_obj.evaluated_get(dg)
    raw_me = ev.to_mesh()
    try:
        bm = bmesh.new()
        bm.from_mesh(raw_me)
    finally:
        ev.to_mesh_clear()

    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    raw_islands = _largest_face_island_only(bm)
    raw_tris = len(bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    if bm.verts:
        xs = [v.co.x for v in bm.verts]
        ys = [v.co.y for v in bm.verts]
        zs = [v.co.z for v in bm.verts]
        shift = Vector((-0.5 * (min(xs) + max(xs)), -0.5 * (min(ys) + max(ys)), -min(zs)))
        bmesh.ops.translate(bm, verts=bm.verts[:], vec=shift)

    out_me = bpy.data.meshes.new(name)
    bm.to_mesh(out_me)
    bm.free()

    # Smooth shading without UV seam splits so raw GLB keeps welded vertices for glb_probe
    if len(out_me.polygons) > 0:
        out_me.polygons.foreach_set("use_smooth", [True] * len(out_me.polygons))

    out_obj = bpy.data.objects.new(name, out_me)
    bpy.context.scene.collection.objects.link(out_obj)

    mat = bpy.data.materials.new("Mat_SDF_Clay")
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.52, 0.50, 0.47, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.62
        bsdf.inputs["Metallic"].default_value = 0.0
    out_me.materials.append(mat)

    decimated = False
    if raw_tris > target_tris > 0:
        ratio = max(0.05, min(1.0, float(target_tris) / float(raw_tris)))
        dec = out_obj.modifiers.new("Decimate_Budget", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = ratio
        dec.use_collapse_triangulate = True
        bpy.context.view_layer.update()

        dg2 = bpy.context.evaluated_depsgraph_get()
        ev2 = out_obj.evaluated_get(dg2)
        dec_me = ev2.to_mesh()
        try:
            bm2 = bmesh.new()
            bm2.from_mesh(dec_me)
        finally:
            ev2.to_mesh_clear()

        out_obj.modifiers.remove(dec)
        bmesh.ops.triangulate(bm2, faces=bm2.faces[:])
        _largest_face_island_only(bm2)
        bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:])
        if bm2.verts:
            min_z2 = min(v.co.z for v in bm2.verts)
            bmesh.ops.translate(bm2, verts=bm2.verts[:], vec=Vector((0.0, 0.0, -min_z2)))
        bm2.to_mesh(out_me)
        bm2.free()
        if len(out_me.polygons) > 0:
            out_me.polygons.foreach_set("use_smooth", [True] * len(out_me.polygons))
        out_me.update()
        decimated = True

    topo = _measure_bmesh_topology(out_me)
    return out_obj, {
        "raw_tris": raw_tris,
        "raw_islands": raw_islands,
        "decimated": decimated,
        "bmesh_topology": topo,
    }


def run_external_glb_probe(
    probe_python: str,
    repo_root: str,
    glb_path: str,
    max_tris: int,
) -> dict[str, Any]:
    probe_script = os.path.join(repo_root, "gates", "glb_probe.py")
    if not os.path.isfile(probe_script):
        return {"ran": False, "error": f"glb_probe.py not found at {probe_script}"}
    if not probe_python:
        return {
            "ran": False,
            "skipped_reason": "Pass --probe-python <python-with-numpy-scipy> or set PYTHON_PROBE env var",
            "command_hint": f"python gates/glb_probe.py {glb_path} --pbr --json --require-pass",
        }

    cmd = [
        probe_python,
        probe_script,
        glb_path,
        "--pbr",
        "--json",
        "--max-tris",
        str(max_tris),
        "--require-pass",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    parsed: dict[str, Any] | None = None
    try:
        parsed = json.loads(proc.stdout)
    except Exception:
        parsed = None

    return {
        "ran": True,
        "returncode": proc.returncode,
        "command": cmd,
        "report": parsed,
        "stderr": proc.stderr.strip() if proc.stderr else "",
    }


def main() -> None:
    if bpy is None:
        raise RuntimeError("Blender bpy module unavailable; invoke inside Blender 5.3+ headless")

    t0 = time.time()
    args = parse_args()
    out_name = args.name or f"sdf_{args.preset}_blockout"
    repo_root = find_repo_root(__file__)
    protected = tuple(DEFAULT_PROTECTED_SEGMENTS) + tuple(args.protect_dir)
    out_dir = guard_output_path(args.out_dir, protected_segments=protected)
    os.makedirs(out_dir, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    col_core, col_armor, col_cut = build_blockout_source_collections(scene, preset=args.preset)
    ng, gn_trace = build_sdf_node_tree(
        col_core=col_core,
        col_armor=col_armor,
        col_cut=col_cut,
        voxel_size=args.voxel_size,
        band_width=args.band_width,
        fillet_iters=args.fillet_iters,
        adaptivity=args.adaptivity,
    )

    host_me = bpy.data.meshes.new("SDF_Host_Mesh")
    host_obj = bpy.data.objects.new("SDF_Host", host_me)
    scene.collection.objects.link(host_obj)
    mod = host_obj.modifiers.new("OpenVDB_SDF_Fusion", "NODES")
    mod.node_group = ng

    out_obj, bake_info = bake_clean_sdf_mesh(host_obj, name=out_name, target_tris=args.target_tris)

    blend_path = ""
    if args.save_blend:
        for c in (col_core, col_armor, col_cut):
            c.hide_viewport = True
            c.hide_render = True
        host_obj.hide_viewport = True
        host_obj.hide_render = True
        blend_path = os.path.join(out_dir, f"{out_name}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    out_obj.select_set(True)
    bpy.context.view_layer.objects.active = out_obj

    glb_path = os.path.join(out_dir, f"{out_name}.glb")
    res = bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=False,
        export_tangents=False,
        export_materials="EXPORT",
    )
    if res != {"FINISHED"} or not os.path.isfile(glb_path) or os.path.getsize(glb_path) == 0:
        raise RuntimeError(f"glTF export failed: res={res}, path={glb_path}")

    file_bytes = os.path.getsize(glb_path)
    glb_sha = sha256_file(glb_path)

    probe_res = run_external_glb_probe(args.probe_python, repo_root, glb_path, max_tris=args.max_tris)

    errors: list[str] = []
    bmesh_topo = bake_info["bmesh_topology"]
    if not bmesh_topo["water"]:
        errors.append(
            f"in-process bmesh not watertight: open={bmesh_topo['open_edges']}, "
            f"nonman={bmesh_topo['nonman_edges']}, comps={bmesh_topo['comps']}"
        )
    if bmesh_topo["tris"] > args.max_tris:
        errors.append(f"tris {bmesh_topo['tris']} > budget {args.max_tris}")
    if file_bytes > 4 * 1024 * 1024:
        errors.append(f"GLB size {file_bytes / 1048576:.2f} MB > 4.0 MB budget")

    if probe_res.get("ran"):
        rep = probe_res.get("report") or {}
        ptopo = rep.get("topology") or {}
        if probe_res.get("returncode") != 0 or not rep.get("pass", False):
            errors.append(f"glb_probe --pbr failed (rc={probe_res.get('returncode')}): {rep.get('errors')}")
        if not ptopo.get("water", False):
            errors.append(
                f"glb_probe topology not watertight: open={ptopo.get('open')}, "
                f"nonman={ptopo.get('nonman')}, comps={ptopo.get('comps')}, winding={ptopo.get('winding')}"
            )
    elif args.require_pass:
        errors.append("glb_probe was skipped (--probe-python / PYTHON_PROBE not provided under --require-pass)")

    receipt_path = os.path.join(out_dir, f"{out_name}_receipt.json")
    report: dict[str, Any] = {
        "ok": True,
        "pass": len(errors) == 0,
        "license": "CC0-1.0",
        "ai_generated": False,
        "preset": args.preset,
        "elapsed_s": round(time.time() - t0, 3),
        "blender_version": bpy.app.version_string,
        "glb_path": glb_path.replace("\\", "/"),
        "glb_sha256": glb_sha,
        "glb_bytes": file_bytes,
        "blend_path": blend_path.replace("\\", "/") if blend_path else None,
        "params": {
            "voxel_size": args.voxel_size,
            "band_width": args.band_width,
            "fillet_iters": args.fillet_iters,
            "adaptivity": args.adaptivity,
            "target_tris": args.target_tris,
        },
        "gn_trace": gn_trace,
        "bake": bake_info,
        "glb_probe": probe_res,
        "errors": errors,
    }
    atomic_write_json(receipt_path, report)
    print("@@JSON@@" + json.dumps(report, ensure_ascii=False))

    if args.require_pass and not report["pass"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
