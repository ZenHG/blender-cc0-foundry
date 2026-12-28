# SPDX-License-Identifier: GPL-3.0-only
"""Headless Blender 5.3+ Mid-Poly + WeightedNormal + 1K Procedural Trim Sheet Compiler.

Pure-CC0 hard-surface stage of blender-cc0-foundry (zero high-poly sculpting,
zero per-asset Cycles baking, zero AI dependencies, zero paid add-ons):
  1. Synthesizes a reusable 1K (1024x1024) 4-band CC0 Trim Sheet (BaseColor sRGB,
     Tangent-Space OpenGL Normal Non-Color, ORM [R=AO, G=Roughness, B=Metallic]
     Non-Color) with 16 px inner mip-safety margins:
       - Band 0 [0.00, 0.25]: Forged Gunmetal Steel + Rivet Row
       - Band 1 [0.25, 0.50]: Burnished Brass + Fluted Moulding
       - Band 2 [0.50, 0.75]: Oiled Oak Timber + Plank Seams
       - Band 3 [0.75, 1.00]: Neutral Tint Plate (mean sat <= 0.10 <= 0.25)
  2. Builds symmetrical Mid-Poly hard-surface presets (`shield` or F1 articulated
     `artillery_carriage` with preserved local barrel/wheel pivots) using 2-segment
     bevels + exact per-face Trim Sheet UV mapping on the +X half, then mirrors
     across X=0 reusing identical UVs so ~50% of triangles are genuine mirrored UV
     islands (`uv_det_blender < 0` -> `uv_det_gltf > 0`, requiring `TANGENT.w = -1`).
  3. Attaches Blender 5.3+ `Triangulate` (stack index 0) + `WeightedNormal` (index 1,
     `mode='FACE_AREA'`, `weight=50`, `keep_sharp=True`) and wires `ShaderNodeSeparateColor`
     (`mode='RGB'`) + `glTF Material Output` (`Occlusion`) with `use_backface_culling=True`.
  4. Exports uncompressed GLB with `export_tangents=True` strictly outside protected
     directories and runs `gates/glb_probe.py --pbr --json --require-pass` to prove:
     `mirrored_tris > 0`, `mirrored_bad_w_tris == 0`, `forward_bad_w_tris == 0`,
     and `orm_shared_materials >= 1`.

Headless run:
  blender -b -X -Y --python-exit-code 1 -P foundry/midpoly_trimsheet_prop.py -- \
      --preset shield --out-dir ./out/trimsheet \
      --probe-python <python-with-numpy-scipy> --save-blend --require-pass
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from typing import Any, Sequence

try:
    import numpy as np  # type: ignore
except ImportError:  # Pure-Python unit tests run without numpy
    np = None  # type: ignore

try:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Euler, Matrix, Vector  # type: ignore
except ImportError:  # Pure-Python unit tests run without bpy
    bmesh = None  # type: ignore
    bpy = None  # type: ignore
    Euler = None  # type: ignore
    Matrix = None  # type: ignore
    Vector = None  # type: ignore


DEFAULT_PROTECTED_SEGMENTS: tuple[str, ...] = ("/foundry/", "/gates/", "/skills/", "/recipes/", "/.github/")
SUPPORTED_PRESETS: tuple[str, ...] = ("shield", "artillery_carriage")
TRIM_TEX_SIZE = 1024
TRIM_MARGIN_PX = 16


@dataclass(frozen=True)
class TrimBandSpec:
    """Horizontal 1K Trim Sheet band definition in normalized V [0..1]."""

    band_id: int
    name: str
    v_min: float
    v_max: float
    pad_u: float
    pad_v: float
    base_rgb: tuple[float, float, float]
    roughness: float
    metallic: float

    @property
    def safe_u(self) -> tuple[float, float]:
        return (self.pad_u, 1.0 - self.pad_u)

    @property
    def safe_v(self) -> tuple[float, float]:
        return (self.v_min + self.pad_v, self.v_max - self.pad_v)


TRIM_BANDS: dict[str, TrimBandSpec] = {
    "steel_rivet": TrimBandSpec(
        band_id=0,
        name="steel_rivet",
        v_min=0.00,
        v_max=0.25,
        pad_u=0.02,
        pad_v=0.02,
        base_rgb=(0.24, 0.26, 0.29),
        roughness=0.34,
        metallic=0.88,
    ),
    "brass_trim": TrimBandSpec(
        band_id=1,
        name="brass_trim",
        v_min=0.25,
        v_max=0.50,
        pad_u=0.02,
        pad_v=0.02,
        base_rgb=(0.68, 0.53, 0.24),
        roughness=0.28,
        metallic=0.92,
    ),
    "oak_timber": TrimBandSpec(
        band_id=2,
        name="oak_timber",
        v_min=0.50,
        v_max=0.75,
        pad_u=0.02,
        pad_v=0.02,
        base_rgb=(0.30, 0.20, 0.12),
        roughness=0.72,
        metallic=0.00,
    ),
    "heraldry_plate": TrimBandSpec(
        band_id=3,
        name="heraldry_plate",
        v_min=0.75,
        v_max=1.00,
        pad_u=0.02,
        pad_v=0.02,
        base_rgb=(0.60, 0.60, 0.60),  # Neutral gray (sat=0.0 <= 0.25) for runtime faction tinting
        roughness=0.56,
        metallic=0.18,
    ),
}


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Blender 5.3+ Mid-Poly + WeightedNormal + 1K Trim Sheet compiler.")
    ap.add_argument(
        "--preset",
        choices=SUPPORTED_PRESETS,
        default="shield",
        help="Mid-poly hard-surface preset: shield or artillery_carriage (default: shield)",
    )
    ap.add_argument(
        "--out-dir",
        default="./out/trimsheet",
        help="Sandbox output directory (default: ./out/trimsheet)",
    )
    ap.add_argument("--name", default="", help="Output base name (defaults to midpoly_<preset>)")
    ap.add_argument("--tex-size", type=int, default=TRIM_TEX_SIZE, help="Trim Sheet size (<=1024, default 1024)")
    ap.add_argument("--bevel-width", type=float, default=0.008, help="Mid-poly bevel width in meters (default 0.008)")
    ap.add_argument("--bevel-segments", type=int, default=2, help="Bevel segments (1 or 2, default 2)")
    ap.add_argument("--max-tris", type=int, default=60_000, help="Hard triangle budget (default 60000)")
    ap.add_argument(
        "--probe-python",
        default=os.environ.get("PYTHON_PROBE", ""),
        help="Python executable with numpy+scipy to run gates/glb_probe.py --pbr",
    )
    ap.add_argument("--protect-dir", action="append", default=[], help="Extra protected directory segment")
    ap.add_argument("--save-blend", action="store_true", help="Save .blend with live Triangulate+WeightedNormal stack")
    ap.add_argument("--require-pass", action="store_true", help="Exit with code 3 if MikkTSpace/PBR probe fails")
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
# Pure-Python UV Frame, Handedness & Tangent-Space Math (testable w/o bpy)
# ---------------------------------------------------------------------------

def _cross3(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm3(a: tuple[float, float, float]) -> tuple[float, float, float]:
    mag = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    if mag < 1e-12:
        return (0.0, 0.0, 1.0)
    return (a[0] / mag, a[1] / mag, a[2] / mag)


def build_right_handed_face_basis(
    normal: tuple[float, float, float],
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Return orthonormal (T, B) in the face plane satisfying T x B == +N."""
    n = _norm3(normal)
    ref_up = (0.0, 0.0, 1.0) if abs(n[2]) < 0.85 else (0.0, 1.0, 0.0)
    t = _norm3(_cross3(ref_up, n))
    b = _norm3(_cross3(n, t))
    return t, b


def project_face_uvs_to_band(
    face_verts: Sequence[tuple[float, float, float]],
    normal: tuple[float, float, float],
    band: TrimBandSpec,
) -> list[tuple[float, float]]:
    """Project a planar face into a Trim Sheet band with strictly positive UV determinant."""
    t, b = build_right_handed_face_basis(normal)
    us = [_dot3(v, t) for v in face_verts]
    vs = [_dot3(v, b) for v in face_verts]
    u_lo, u_hi = min(us), max(us)
    v_lo, v_hi = min(vs), max(vs)
    span_u = max(u_hi - u_lo, 1e-4)
    span_v = max(v_hi - v_lo, 1e-4)

    su0, su1 = band.safe_u
    sv0, sv1 = band.safe_v
    du = su1 - su0
    dv = sv1 - sv0

    return [
        (su0 + ((u - u_lo) / span_u) * du, sv0 + ((v - v_lo) / span_v) * dv)
        for u, v in zip(us, vs)
    ]


def compute_uv_triangle_det_blender(
    uv0: tuple[float, float],
    uv1: tuple[float, float],
    uv2: tuple[float, float],
) -> float:
    """2D signed area determinant in Blender UV space (>0 forward w=+1, <0 mirrored w=-1)."""
    return (uv1[0] - uv0[0]) * (uv2[1] - uv0[1]) - (uv1[1] - uv0[1]) * (uv2[0] - uv0[0])


def height_gradients_to_tangent_normal(dh_dx: float, dh_dy: float, strength: float = 1.0) -> tuple[float, float, float]:
    """Encode OpenGL/glTF tangent-space normal (+X right, +Y up, +Z out) to [0..1] RGB."""
    nx, ny, nz = _norm3((-dh_dx * strength, -dh_dy * strength, 1.0))
    return (0.5 * nx + 0.5, 0.5 * ny + 0.5, 0.5 * nz + 0.5)


def validate_trim_band_layout(bands: Sequence[TrimBandSpec], tex_size: int = TRIM_TEX_SIZE) -> list[str]:
    """Verify 4 trim bands partition [0..1] without overlap and retain >= 12px mip padding."""
    errors: list[str] = []
    ordered = sorted(bands, key=lambda b: b.v_min)
    min_pad_uv = 12.0 / float(max(1, tex_size))
    for i, b in enumerate(ordered):
        if not (0.0 <= b.v_min < b.v_max <= 1.0):
            errors.append(f"{b.name}: invalid V range [{b.v_min}, {b.v_max}]")
        su0, su1 = b.safe_u
        sv0, sv1 = b.safe_v
        if su0 < min_pad_uv or (1.0 - su1) < min_pad_uv:
            errors.append(f"{b.name}: U padding below 12px mip safety")
        if (sv0 - b.v_min) < min_pad_uv or (b.v_max - sv1) < min_pad_uv:
            errors.append(f"{b.name}: V padding below 12px mip safety")
        if sv0 >= sv1 or su0 >= su1:
            errors.append(f"{b.name}: collapsed safe UV box")
        if i > 0 and ordered[i - 1].v_max > b.v_min + 1e-6:
            errors.append(f"{b.name}: overlaps previous band {ordered[i - 1].name}")
    return errors


# ---------------------------------------------------------------------------
# Procedural 1K Trim Sheet Synthesizer (CC0, pure NumPy inside Blender 5.3+)
# ---------------------------------------------------------------------------

def synthesize_1k_trim_sheet(out_dir: str, size: int = TRIM_TEX_SIZE) -> dict[str, str]:
    """Generate deterministic 1K BaseColor (sRGB), Normal (Non-Color) and ORM (Non-Color) PNGs."""
    if bpy is None or np is None:
        raise RuntimeError("synthesize_1k_trim_sheet requires Blender 5.3+ with numpy")

    size = max(256, min(1024, int(size)))
    os.makedirs(out_dir, exist_ok=True)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    albedo = np.zeros((size, size, 3), dtype=np.float32)
    height = np.zeros((size, size), dtype=np.float32)
    ao = np.ones((size, size), dtype=np.float32)
    rough = np.full((size, size), 0.5, dtype=np.float32)
    metal = np.zeros((size, size), dtype=np.float32)

    grain_x = 0.5 * np.sin(uu * 2.0 * math.pi * 43.0 + np.sin(vv * 2.0 * math.pi * 11.0)) + 0.5 * np.sin(
        uu * 2.0 * math.pi * 97.0 + vv * 2.0 * math.pi * 5.0
    )
    grain_y = 0.5 * np.sin(vv * 2.0 * math.pi * 53.0 + np.sin(uu * 2.0 * math.pi * 13.0))

    # Band 0: Forged Gunmetal Steel + Rivet Row (v in [0.00, 0.25))
    m0 = vv < 0.25
    vl0 = vv / 0.25
    b0 = TRIM_BANDS["steel_rivet"]
    rivet_u = (uu * 12.0) % 1.0 - 0.5
    rivet_v1 = (vl0 - 0.28) * 3.0
    rivet_v2 = (vl0 - 0.72) * 3.0
    r1 = np.sqrt(rivet_u * rivet_u + rivet_v1 * rivet_v1)
    r2 = np.sqrt(rivet_u * rivet_u + rivet_v2 * rivet_v2)
    r_min = np.minimum(r1, r2)
    dome = np.clip(1.0 - (r_min / 0.24) ** 2, 0.0, 1.0)
    ring_ao = 1.0 - 0.38 * np.exp(-((r_min - 0.25) / 0.06) ** 2)
    edge_groove0 = np.exp(-((vl0 - 0.08) / 0.018) ** 2) + np.exp(-((vl0 - 0.92) / 0.018) ** 2)
    h0 = 0.55 * dome - 0.28 * edge_groove0 + 0.03 * grain_x
    for c in range(3):
        albedo[..., c] = np.where(m0, np.clip(b0.base_rgb[c] * (0.94 + 0.10 * dome + 0.04 * grain_x), 0.0, 1.0), albedo[..., c])
    height = np.where(m0, h0, height)
    ao = np.where(m0, np.clip(ring_ao * (1.0 - 0.30 * edge_groove0), 0.35, 1.0), ao)
    rough = np.where(m0, np.clip(b0.roughness - 0.08 * dome + 0.05 * edge_groove0 + 0.03 * grain_x, 0.15, 0.95), rough)
    metal = np.where(m0, b0.metallic, metal)

    # Band 1: Burnished Brass + Fluted Moulding (v in [0.25, 0.50))
    m1 = (vv >= 0.25) & (vv < 0.50)
    vl1 = (vv - 0.25) / 0.25
    b1 = TRIM_BANDS["brass_trim"]
    flute = np.sin(vl1 * math.pi * 6.0)
    bevel_lip = np.exp(-((vl1 - 0.12) / 0.03) ** 2) + np.exp(-((vl1 - 0.88) / 0.03) ** 2)
    h1 = 0.35 * flute + 0.30 * bevel_lip + 0.02 * grain_x
    for c in range(3):
        albedo[..., c] = np.where(m1, np.clip(b1.base_rgb[c] * (0.92 + 0.10 * flute + 0.05 * bevel_lip), 0.0, 1.0), albedo[..., c])
    height = np.where(m1, h1, height)
    ao = np.where(m1, np.clip(0.84 + 0.16 * flute, 0.45, 1.0), ao)
    rough = np.where(m1, np.clip(b1.roughness - 0.06 * bevel_lip - 0.04 * flute + 0.02 * grain_x, 0.12, 0.85), rough)
    metal = np.where(m1, b1.metallic, metal)

    # Band 2: Oiled Oak Timber + Plank Seams (v in [0.50, 0.75))
    m2 = (vv >= 0.50) & (vv < 0.75)
    vl2 = (vv - 0.50) / 0.25
    b2 = TRIM_BANDS["oak_timber"]
    plank_seam = np.exp(-((vl2 - 0.33) / 0.015) ** 2) + np.exp(-((vl2 - 0.67) / 0.015) ** 2)
    wood_fiber = np.sin(vl2 * 2.0 * math.pi * 24.0 + 1.8 * np.sin(uu * 2.0 * math.pi * 3.0))
    h2 = 0.10 * wood_fiber - 0.45 * plank_seam + 0.04 * grain_y
    for c in range(3):
        albedo[..., c] = np.where(m2, np.clip(b2.base_rgb[c] * (0.90 + 0.14 * wood_fiber - 0.30 * plank_seam), 0.0, 1.0), albedo[..., c])
    height = np.where(m2, h2, height)
    ao = np.where(m2, np.clip(1.0 - 0.55 * plank_seam + 0.05 * wood_fiber, 0.35, 1.0), ao)
    rough = np.where(m2, np.clip(b2.roughness + 0.10 * plank_seam - 0.05 * wood_fiber, 0.45, 0.96), rough)
    metal = np.where(m2, b2.metallic, metal)

    # Band 3: Neutral Tint Plate (v in [0.75, 1.00], mean saturation == 0.0 <= 0.25)
    m3 = vv >= 0.75
    vl3 = (vv - 0.75) / 0.25
    b3 = TRIM_BANDS["heraldry_plate"]
    border3 = np.exp(-((vl3 - 0.10) / 0.025) ** 2) + np.exp(-((vl3 - 0.90) / 0.025) ** 2)
    hammer = 0.5 * np.sin(uu * 2.0 * math.pi * 16.0) * np.sin(vl3 * 2.0 * math.pi * 8.0)
    h3 = 0.22 * border3 + 0.08 * hammer
    gray3 = np.clip(b3.base_rgb[0] * (0.96 + 0.06 * border3 + 0.04 * hammer), 0.0, 1.0)
    for c in range(3):
        albedo[..., c] = np.where(m3, gray3, albedo[..., c])
    height = np.where(m3, h3, height)
    ao = np.where(m3, np.clip(0.95 - 0.12 * np.abs(hammer), 0.65, 1.0), ao)
    rough = np.where(m3, np.clip(b3.roughness - 0.05 * border3 + 0.03 * hammer, 0.25, 0.90), rough)
    metal = np.where(m3, b3.metallic, metal)

    dh_dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dh_dy = np.zeros_like(height)
    dh_dy[1:-1, :] = (height[2:, :] - height[:-2, :]) * 0.5
    band_px = size // 4
    for seam_row in (band_px - 1, band_px, 2 * band_px - 1, 2 * band_px, 3 * band_px - 1, 3 * band_px):
        if 0 <= seam_row < size:
            dh_dy[seam_row, :] = 0.0

    strength = 4.5
    nx = -dh_dx * strength
    ny = -dh_dy * strength
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack(
        [nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5],
        axis=-1,
    ).astype(np.float32)
    orm_rgb = np.stack([ao, rough, metal], axis=-1).astype(np.float32)

    def _save_png(name: str, rgb: Any, colorspace: str) -> str:
        rgba = np.ones((size, size, 4), dtype=np.float32)
        rgba[..., :3] = np.clip(rgb, 0.0, 1.0)
        img = bpy.data.images.new(name=name, width=size, height=size, alpha=False)
        img.colorspace_settings.name = colorspace
        img.pixels.foreach_set(rgba.ravel())
        out_path = os.path.join(out_dir, f"{name}.png")
        img.filepath_raw = out_path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
        return out_path

    return {
        "basecolor": _save_png("trim_1k_basecolor", albedo, "sRGB"),
        "normal": _save_png("trim_1k_normal", normal_rgb, "Non-Color"),
        "orm": _save_png("trim_1k_orm", orm_rgb, "Non-Color"),
    }


def _ensure_gltf_occlusion_group() -> Any:
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    ng.nodes.new("NodeGroupInput")
    return ng


def build_trimsheet_material(tex_paths: dict[str, str], mat_name: str = "Mat_TrimSheet_1K") -> Any:
    """Wire Blender 5.3+ PBR material with SeparateColor(RGB) + glTF Material Output (Occlusion)."""
    mat = bpy.data.materials.new(mat_name)
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

    img_alb = bpy.data.images.load(tex_paths["basecolor"])
    img_alb.colorspace_settings.name = "sRGB"
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    img_nrm = bpy.data.images.load(tex_paths["normal"])
    img_nrm.colorspace_settings.name = "Non-Color"
    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = img_nrm
    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.space = "TANGENT"
    nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    img_orm = bpy.data.images.load(tex_paths["orm"])
    img_orm.colorspace_settings.name = "Non-Color"
    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    occ_node = nt.nodes.new("ShaderNodeGroup")
    occ_node.node_tree = _ensure_gltf_occlusion_group()
    nt.links.new(sep.outputs["Red"], occ_node.inputs["Occlusion"])

    return mat


# ---------------------------------------------------------------------------
# Mid-Poly Symmetrical Geometry + Mirror UV + WeightedNormal Builders
# ---------------------------------------------------------------------------

def _add_beveled_box_to_bm(
    bm: Any,
    band_layer: Any,
    band_id: int,
    size: tuple[float, float, float],
    loc: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel_width: float = 0.008,
    bevel_segments: int = 2,
) -> None:
    sub = bmesh.new()
    try:
        bmesh.ops.create_cube(sub, size=1.0)
        mat = (
            Matrix.Translation(Vector(loc))
            @ Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        )
        bmesh.ops.transform(sub, matrix=mat, verts=sub.verts[:])
        max_w = 0.35 * min(size)
        bw = min(bevel_width, max_w)
        if bw > 1e-4 and bevel_segments > 0:
            bmesh.ops.bevel(
                sub,
                geom=list(sub.edges),
                offset=bw,
                offset_type="OFFSET",
                segments=bevel_segments,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces[:])
        tmp_me = bpy.data.meshes.new("_tmp_box")
        try:
            sub.to_mesh(tmp_me)
            prev_faces = set(bm.faces)
            bm.from_mesh(tmp_me)
            for f in bm.faces:
                if f not in prev_faces:
                    f[band_layer] = band_id
        finally:
            bpy.data.meshes.remove(tmp_me)
    finally:
        sub.free()


def _add_beveled_cone_to_bm(
    bm: Any,
    band_layer: Any,
    band_id: int,
    r1: float,
    r2: float,
    depth: float,
    loc: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    segments: int = 24,
    bevel_width: float = 0.006,
) -> None:
    sub = bmesh.new()
    try:
        bmesh.ops.create_cone(
            sub,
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
        )
        bmesh.ops.transform(sub, matrix=mat, verts=sub.verts[:])
        cap_edges = [e for e in sub.edges if any(len(f.verts) > 4 for f in e.link_faces)]
        bw = min(bevel_width, 0.25 * min(r1, r2, depth))
        if cap_edges and bw > 1e-4:
            bmesh.ops.bevel(
                sub,
                geom=cap_edges,
                offset=bw,
                offset_type="OFFSET",
                segments=2,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
        bmesh.ops.recalc_face_normals(sub, faces=sub.faces[:])
        tmp_me = bpy.data.meshes.new("_tmp_cone")
        try:
            sub.to_mesh(tmp_me)
            prev_faces = set(bm.faces)
            bm.from_mesh(tmp_me)
            for f in bm.faces:
                if f not in prev_faces:
                    f[band_layer] = band_id
        finally:
            bpy.data.meshes.remove(tmp_me)
    finally:
        sub.free()


def _bisect_map_and_mirror_x(bm: Any, band_layer: Any, weld_center: bool = True) -> dict[str, int]:
    """Keep X>=0 half, assign forward Trim Sheet UVs, then mirror to X<=0 reusing UVs."""
    band_by_id = {b.band_id: b for b in TRIM_BANDS.values()}

    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(
        bm,
        geom=geom,
        dist=1e-5,
        plane_co=Vector((0.0, 0.0, 0.0)),
        plane_no=Vector((1.0, 0.0, 0.0)),
        use_snap_center=True,
        clear_inner=True,
        clear_outer=False,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()

    uv_layer = bm.loops.layers.uv.verify()
    orig_faces = [f for f in bm.faces if f.calc_area() > 1e-9]
    for f in orig_faces:
        band = band_by_id.get(int(f[band_layer]), TRIM_BANDS["steel_rivet"])
        verts_co = [(v.co.x, v.co.y, v.co.z) for v in f.verts]
        n = (f.normal.x, f.normal.y, f.normal.z)
        uvs = project_face_uvs_to_band(verts_co, n, band)
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv

    bm.verts.ensure_lookup_table()
    v_mirror_map: dict[int, Any] = {}
    mirrored_faces_count = 0
    for f in orig_faces:
        m_verts = []
        src_uvs = [tuple(loop[uv_layer].uv) for loop in f.loops]
        for v in f.verts:
            if v.index not in v_mirror_map:
                if weld_center and abs(v.co.x) <= 1e-4:
                    v_mirror_map[v.index] = v
                else:
                    v_mirror_map[v.index] = bm.verts.new(Vector((-v.co.x, v.co.y, v.co.z)))
            m_verts.append(v_mirror_map[v.index])

        rev_verts = list(reversed(m_verts))
        rev_uvs = list(reversed(src_uvs))
        if len(set(rev_verts)) < 3:
            continue
        try:
            mf = bm.faces.new(rev_verts)
            mf[band_layer] = f[band_layer]
            for loop, uv in zip(mf.loops, rev_uvs):
                loop[uv_layer].uv = uv
            mirrored_faces_count += 1
        except ValueError:
            pass

    bm.normal_update()
    return {"forward_faces": len(orig_faces), "mirrored_faces": mirrored_faces_count}


def _finalize_midpoly_object(
    scene: Any,
    name: str,
    bm: Any,
    mat: Any,
    pivot_world: tuple[float, float, float] | None = None,
) -> Any:
    """Create object with Triangulate (index 0) + WeightedNormal (index 1), preserving pivot."""
    if pivot_world is not None:
        px, py, pz = pivot_world
        bmesh.ops.translate(bm, verts=bm.verts[:], vec=Vector((-px, -py, -pz)))

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    if len(me.polygons) > 0:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.materials.append(mat)

    obj = bpy.data.objects.new(name, me)
    scene.collection.objects.link(obj)
    if pivot_world is not None:
        obj.location = Vector(pivot_world)

    # Mandatory stack order: Triangulate[0] -> WeightedNormal[1]
    tri = obj.modifiers.new("Triangulate_MikkT", "TRIANGULATE")
    tri.quad_method = "BEAUTY"
    tri.ngon_method = "BEAUTY"

    wn = obj.modifiers.new("WeightedNormal_MidPoly", "WEIGHTED_NORMAL")
    wn.mode = "FACE_AREA"
    wn.weight = 50
    wn.keep_sharp = True

    return obj


def build_shield_preset(scene: Any, mat: Any, bevel_w: float, bevel_segs: int) -> tuple[list[Any], dict[str, Any]]:
    """Build a 0.94m tall pavise/tower shield seated at Z=0 facing -Y."""
    bm = bmesh.new()
    band_layer = bm.faces.layers.int.new("trim_band")

    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["steel_rivet"].band_id, (0.44, 0.14, 0.05), (0.0, 0.0, 0.025), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["heraldry_plate"].band_id, (0.52, 0.06, 0.86), (0.0, -0.01, 0.48), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["brass_trim"].band_id, (0.56, 0.085, 0.07), (0.0, -0.015, 0.905), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["brass_trim"].band_id, (0.56, 0.085, 0.07), (0.0, -0.015, 0.075), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["brass_trim"].band_id, (0.065, 0.085, 0.86), (0.255, -0.015, 0.49), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["steel_rivet"].band_id, (0.09, 0.10, 0.78), (0.0, -0.03, 0.49), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["steel_rivet"].band_id, (0.48, 0.095, 0.09), (0.0, -0.025, 0.56), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm, band_layer, TRIM_BANDS["oak_timber"].band_id, (0.34, 0.065, 0.62), (0.0, 0.045, 0.47), bevel_width=bevel_w, bevel_segments=bevel_segs)

    mirror_stats = _bisect_map_and_mirror_x(bm, band_layer, weld_center=True)
    obj = _finalize_midpoly_object(scene, "shield_midpoly", bm, mat, pivot_world=None)
    return [obj], mirror_stats


def build_artillery_carriage_preset(
    scene: Any,
    mat: Any,
    bevel_w: float,
    bevel_segs: int,
) -> tuple[list[Any], dict[str, Any]]:
    """Build F1 rigid articulated field artillery carriage (~0.90m tall, Z=0 grounded, -Y forward)."""
    stats = {"forward_faces": 0, "mirrored_faces": 0}

    bm_ch = bmesh.new()
    bl_ch = bm_ch.faces.layers.int.new("trim_band")
    _add_beveled_box_to_bm(bm_ch, bl_ch, TRIM_BANDS["oak_timber"].band_id, (0.11, 0.74, 0.18), (0.16, 0.08, 0.30), rot_deg=(-12.0, 0.0, 0.0), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm_ch, bl_ch, TRIM_BANDS["oak_timber"].band_id, (0.42, 0.24, 0.14), (0.0, 0.36, 0.08), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm_ch, bl_ch, TRIM_BANDS["brass_trim"].band_id, (0.44, 0.16, 0.10), (0.0, -0.10, 0.32), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm_ch, bl_ch, TRIM_BANDS["steel_rivet"].band_id, (0.76, 0.10, 0.10), (0.0, -0.08, 0.28), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm_ch, bl_ch, TRIM_BANDS["heraldry_plate"].band_id, (0.56, 0.055, 0.56), (0.0, -0.19, 0.62), rot_deg=(8.0, 0.0, 0.0), bevel_width=bevel_w, bevel_segments=bevel_segs)
    _add_beveled_box_to_bm(bm_ch, bl_ch, TRIM_BANDS["brass_trim"].band_id, (0.58, 0.07, 0.055), (0.0, -0.225, 0.885), rot_deg=(8.0, 0.0, 0.0), bevel_width=bevel_w, bevel_segments=bevel_segs)

    st_ch = _bisect_map_and_mirror_x(bm_ch, bl_ch, weld_center=True)
    stats["forward_faces"] += st_ch["forward_faces"]
    stats["mirrored_faces"] += st_ch["mirrored_faces"]
    obj_chassis = _finalize_midpoly_object(scene, "part_body", bm_ch, mat, pivot_world=None)

    bm_br = bmesh.new()
    bl_br = bm_br.faces.layers.int.new("trim_band")
    _add_beveled_cone_to_bm(bm_br, bl_br, TRIM_BANDS["brass_trim"].band_id, r1=0.095, r2=0.068, depth=0.72, loc=(0.0, -0.18, 0.44), rot_deg=(90.0, 0.0, 0.0), segments=20, bevel_width=0.006)
    _add_beveled_cone_to_bm(bm_br, bl_br, TRIM_BANDS["steel_rivet"].band_id, r1=0.105, r2=0.105, depth=0.055, loc=(0.0, -0.08, 0.44), rot_deg=(90.0, 0.0, 0.0), segments=20, bevel_width=0.005)
    _add_beveled_cone_to_bm(bm_br, bl_br, TRIM_BANDS["steel_rivet"].band_id, r1=0.085, r2=0.085, depth=0.045, loc=(0.0, -0.46, 0.44), rot_deg=(90.0, 0.0, 0.0), segments=20, bevel_width=0.005)
    _add_beveled_box_to_bm(bm_br, bl_br, TRIM_BANDS["steel_rivet"].band_id, (0.38, 0.07, 0.07), (0.0, -0.08, 0.42), bevel_width=0.005, bevel_segments=2)
    st_br = _bisect_map_and_mirror_x(bm_br, bl_br, weld_center=True)
    stats["forward_faces"] += st_br["forward_faces"]
    stats["mirrored_faces"] += st_br["mirrored_faces"]
    obj_barrel = _finalize_midpoly_object(scene, "artillery_barrel", bm_br, mat, pivot_world=(0.0, -0.08, 0.44))

    def _build_wheel(wname: str, x_sign: float) -> Any:
        bm_w = bmesh.new()
        bl_w = bm_w.faces.layers.int.new("trim_band")
        wx = x_sign * 0.34
        _add_beveled_cone_to_bm(bm_w, bl_w, TRIM_BANDS["steel_rivet"].band_id, r1=0.08, r2=0.08, depth=0.14, loc=(wx, -0.08, 0.28), rot_deg=(0.0, 90.0, 0.0), segments=16, bevel_width=0.005)
        for k in range(3):
            ang = k * 60.0
            _add_beveled_box_to_bm(bm_w, bl_w, TRIM_BANDS["oak_timber"].band_id, (0.05, 0.05, 0.50), (wx, -0.08, 0.28), rot_deg=(ang, 0.0, 0.0), bevel_width=0.004, bevel_segments=1)
        for k in range(8):
            ang_rad = math.radians(k * 45.0)
            ry = -0.08 + math.cos(ang_rad) * 0.245
            rz = 0.28 + math.sin(ang_rad) * 0.245
            _add_beveled_box_to_bm(bm_w, bl_w, TRIM_BANDS["steel_rivet"].band_id, (0.08, 0.065, 0.21), (wx, ry, rz), rot_deg=(k * 45.0, 0.0, 0.0), bevel_width=0.005, bevel_segments=1)

        bmesh.ops.recalc_face_normals(bm_w, faces=bm_w.faces[:])
        bm_w.normal_update()
        uv_layer = bm_w.loops.layers.uv.verify()
        band_by_id = {b.band_id: b for b in TRIM_BANDS.values()}
        for f in bm_w.faces:
            band = band_by_id.get(int(f[bl_w]), TRIM_BANDS["steel_rivet"])
            verts_co = [(v.co.x, v.co.y, v.co.z) for v in f.verts]
            n = (f.normal.x, f.normal.y, f.normal.z)
            uvs = project_face_uvs_to_band(verts_co, n, band)
            if x_sign < 0:
                uvs = [(1.0 - u, v) for u, v in uvs]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
        return _finalize_midpoly_object(scene, wname, bm_w, mat, pivot_world=(wx, -0.08, 0.28))

    obj_wl = _build_wheel("wheel_l", +1.0)
    obj_wr = _build_wheel("wheel_r", -1.0)
    for child in (obj_barrel, obj_wl, obj_wr):
        child.parent = obj_chassis

    return [obj_chassis, obj_barrel, obj_wl, obj_wr], stats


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
    out_name = args.name or f"midpoly_{args.preset}"
    repo_root = find_repo_root(__file__)
    protected = tuple(DEFAULT_PROTECTED_SEGMENTS) + tuple(args.protect_dir)
    out_dir = guard_output_path(args.out_dir, protected_segments=protected)
    os.makedirs(out_dir, exist_ok=True)

    band_errs = validate_trim_band_layout(list(TRIM_BANDS.values()), tex_size=args.tex_size)
    if band_errs:
        raise RuntimeError(f"Invalid Trim Sheet layout: {band_errs}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    tex_paths = synthesize_1k_trim_sheet(out_dir, size=args.tex_size)
    mat = build_trimsheet_material(tex_paths, mat_name="Mat_TrimSheet_1K")

    if args.preset == "artillery_carriage":
        objs, mirror_stats = build_artillery_carriage_preset(scene, mat, args.bevel_width, args.bevel_segments)
    else:
        objs, mirror_stats = build_shield_preset(scene, mat, args.bevel_width, args.bevel_segments)

    bpy.context.view_layer.update()

    dg = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    mn = Vector((math.inf, math.inf, math.inf))
    mx = Vector((-math.inf, -math.inf, -math.inf))
    for ob in objs:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            me.calc_loop_triangles()
            total_tris += len(me.loop_triangles)
            mw = ev.matrix_world
            for v in me.vertices:
                w = mw @ v.co
                mn.x = min(mn.x, w.x); mn.y = min(mn.y, w.y); mn.z = min(mn.z, w.z)
                mx.x = max(mx.x, w.x); mx.y = max(mx.y, w.y); mx.z = max(mx.z, w.z)
        finally:
            ev.to_mesh_clear()

    dims = [round(mx[i] - mn[i], 4) for i in range(3)]
    min_z = round(mn.z, 5)

    blend_path = ""
    if args.save_blend:
        blend_path = os.path.join(out_dir, f"{out_name}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    glb_path = os.path.join(out_dir, f"{out_name}.glb")
    res = bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=88,
    )
    if res != {"FINISHED"} or not os.path.isfile(glb_path) or os.path.getsize(glb_path) == 0:
        raise RuntimeError(f"glTF export failed: res={res}, path={glb_path}")

    file_bytes = os.path.getsize(glb_path)
    glb_sha = sha256_file(glb_path)
    probe_res = run_external_glb_probe(args.probe_python, repo_root, glb_path, max_tris=args.max_tris)

    errors: list[str] = []
    if total_tris <= 0 or total_tris > args.max_tris:
        errors.append(f"evaluated_tris {total_tris} outside (0, {args.max_tris}]")
    if file_bytes > 4 * 1024 * 1024:
        errors.append(f"GLB size {file_bytes / 1048576:.2f} MB > 4.0 MB budget")
    if abs(min_z) > 0.03:
        errors.append(f"min_z {min_z:.4f}m not seated on Z=0 (tol 0.03m)")

    if probe_res.get("ran"):
        rep = probe_res.get("report") or {}
        if probe_res.get("returncode") != 0 or not rep.get("pass", False):
            errors.append(f"glb_probe --pbr failed (rc={probe_res.get('returncode')}): {rep.get('errors')}")
        if rep.get("normal_mapped_prims", 0) <= 0:
            errors.append("glb_probe reported 0 normal_mapped_prims (Trim Sheet normal map missing)")
        if rep.get("tangent_prims", 0) <= 0:
            errors.append("glb_probe reported 0 tangent_prims (TANGENT VEC4 missing)")
        if rep.get("mirrored_tris", 0) <= 0:
            errors.append("mirrored_tris == 0 (expected mirrored UV islands to exercise MikkTSpace w=-1)")
        if rep.get("mirrored_bad_w_tris", 0) > 0:
            errors.append(f"MikkTSpace handedness failure: {rep['mirrored_bad_w_tris']} mirrored tris have w=+1")
        if rep.get("forward_bad_w_tris", 0) > 0:
            errors.append(f"MikkTSpace handedness failure: {rep['forward_bad_w_tris']} forward tris have w=-1")
        if rep.get("orm_shared_materials", 0) <= 0:
            errors.append("orm_shared_materials == 0 (ORM occlusion & metallicRoughness must share 1 image)")
    elif args.require_pass:
        errors.append("glb_probe was skipped (--probe-python / PYTHON_PROBE not provided under --require-pass)")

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
        "textures": {k: v.replace("\\", "/") for k, v in tex_paths.items()},
        "mesh_summary": {
            "objects": [o.name for o in objs],
            "evaluated_tris": total_tris,
            "dims_m": dims,
            "min_z_m": min_z,
            **mirror_stats,
        },
        "glb_probe": probe_res,
        "errors": errors,
    }
    atomic_write_json(os.path.join(out_dir, f"{out_name}_receipt.json"), report)
    print("@@JSON@@" + json.dumps(report, ensure_ascii=False))
    if args.require_pass and not report["pass"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
