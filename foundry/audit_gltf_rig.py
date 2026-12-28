# SPDX-License-Identifier: GPL-3.0-only
"""Standalone glTF Rig & Node-Animation Deformation Auditor (audit_gltf_rig.py).

Read-only Blender 5.3+ headless auditor for both skinned humanoid/quadruped rigs
(Track A1) and 0-Armature stepped rigid puppets / F1 mechanical assets (Track A2 / F1).

Capabilities:
  1. Strict deformation ceilings: max_stretch=1.35x, hard_max_stretch=1.65x,
     over_threshold_pct <= 1.0%, rigid_max_stretch <= 1.02x (min edge >= 8 mm).
  2. Cloth/skirt leg-bone zero-leakage gate (`--cloth-leg-zero`): asserts that every
     mesh matching cloak/skirt/coat_hem/cape/robe carries strictly 0.0 weight on any
     thigh/shin/calf/foot/knee/leg bone.
  3. Node-only animation support (`--allow-node-only`): audits 0-Armature / 0-Skin
     GLBs across Blender 5.3+ multi-object slotted actions for floor min_z, 1 mm loop
     seam closure, and per-frame BVH penetration delta.

Run headless in Blender 5.3+:
  blender -b -X -Y --python-exit-code 1 -P foundry/audit_gltf_rig.py -- \
      ./out/officer_a1.glb --cloth-leg-zero --require-pass --receipt ./out/audit.json

  blender -b -X -Y --python-exit-code 1 -P foundry/audit_gltf_rig.py -- \
      ./out/officer_a2_stepped.glb --allow-node-only --require-pass --receipt ./out/audit_a2.json
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import math
import os
import re
import sys
import time
from typing import Any, Mapping, Sequence

try:
    import bpy  # type: ignore
    from mathutils import Matrix, Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore
except ImportError:  # Pure-Python import allowed for unit tests
    bpy = None  # type: ignore
    Matrix = None  # type: ignore
    Vector = None  # type: ignore
    BVHTree = None  # type: ignore

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)


# ---------------------------------------------------------------------------
# Pure-Python Classification, Thresholds & Math Helpers (testable w/o bpy)
# ---------------------------------------------------------------------------

PART_PATTERNS: dict[str, re.Pattern[str]] = {
    "pedestal": re.compile(r"(?:^|[_.\-\s])(?:part[_.\-]?)?pedestal(?:$|[_.\-\s\d])", re.IGNORECASE),
    "weapon": re.compile(r"(?:^|[_.\-\s])weapon(?:$|[_.\-\s\d])", re.IGNORECASE),
    "shield": re.compile(r"(?:^|[_.\-\s])shield(?:$|[_.\-\s\d])", re.IGNORECASE),
    "barrel": re.compile(r"(?:^|[_.\-\s])barrel(?:$|[_.\-\s\d])", re.IGNORECASE),
    "head": re.compile(r"(?:^|[_.\-\s])(?:part[_.\-]?)?head(?:$|[_.\-\s\d])", re.IGNORECASE),
    "hair": re.compile(r"(?:^|[_.\-\s])(?:part[_.\-]?)?(?:hair|plume)(?:$|[_.\-\s\d])", re.IGNORECASE),
    "cloak": re.compile(
        r"(?:^|[_.\-\s])(?:part[_.\-]?)?(?:cloak|skirt|coat[_.\-]?hem|cape|robe|tabard)(?:$|[_.\-\s\d])",
        re.IGNORECASE,
    ),
    "arm": re.compile(r"(?:^|[_.\-\s])(?:part[_.\-]?)?arm(?:[_.\-]?[lr])?(?:$|[_.\-\s\d])", re.IGNORECASE),
    "body": re.compile(r"(?:^|[_.\-\s])(?:part[_.\-]?)?body(?:$|[_.\-\s\d])", re.IGNORECASE),
}

CLOTH_MESH_PATTERN: re.Pattern[str] = re.compile(
    r"(?:^|[_.\-\s])(?:part[_.\-]?)?(?:cloak|skirt|coat[_.\-]?hem|cape|robe|tabard|apron)(?:$|[_.\-\s\d])",
    re.IGNORECASE,
)

LEG_BONE_PATTERN: re.Pattern[str] = re.compile(
    r"(?:thigh|shin|calf|foot|feet|ankle|knee|upleg|upperleg|lowerleg|(?<![a-z])leg(?![a-z]))",
    re.IGNORECASE,
)

RIGID_PART_KEYS: frozenset[str] = frozenset({"weapon", "shield", "barrel", "head", "hair"})
WEAPON_FORBIDDEN_OVERLAP_PARTNERS: frozenset[str] = frozenset({"head", "hair", "cloak"})

# Standard 6-state clip-name matchers (priority order)
CLIP_STATE_MATCHERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("die", re.compile(r"(?:^|[_\-\s.|/])(die|death|fall|collapse|dead|ko)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("hit", re.compile(r"(?:^|[_\-\s.|/])(hit|hurt|damage|flinch|impact|recoil)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("attack", re.compile(r"(?:^|[_\-\s.|/])(attack|slash|strike|shoot|fire|swing|stab|cast)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("defend", re.compile(r"(?:^|[_\-\s.|/])(defend|block|brace|shield|guard_?up)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("move", re.compile(r"(?:^|[_\-\s.|/])(move|walk|run|stride|march|step|charge)(?:$|[_\-\s.\d])", re.IGNORECASE)),
    ("idle", re.compile(r"(?:^|[_\-\s.|/])(idle|stand|breath|guard|wait|rest)(?:$|[_\-\s.\d])", re.IGNORECASE)),
)
LOOP_STATES: frozenset[str] = frozenset({"idle", "move", "defend"})

WEAPON_BONE_PRIORITY: tuple[str, ...] = (
    "Weapon_Socket",
    "Hand_R",
    "Hand.R",
    "CC_Base_R_Hand",
    "RL_R_Hand",
    "DEF-hand.R",
    "RightHand",
    "mixamorig:RightHand",
    "hand.R",
    "hand_r",
    "Forearm_R",
    "LowerArm.R",
    "CC_Base_R_Forearm",
    "RL_R_Forearm",
    "DEF-forearm.R",
    "RightForeArm",
    "mixamorig:RightForeArm",
)


@dataclass(frozen=True)
class RigAuditThresholds:
    """Strict quantitative pass/fail gates for glTF deformation & isolation."""

    max_stretch: float = 1.35
    hard_max_stretch: float = 1.65
    max_stretch_pct: float = 1.0
    rigid_max_stretch: float = 1.02
    min_edge_len_m: float = 0.008
    max_weapon_angle_deg: float = 15.0
    max_weapon_dist_mm: float = 25.0
    min_z_floor_m: float = -0.002
    max_loop_seam_mm: float = 1.0
    max_bvh_overlap_delta: int = 100
    weapon_forbidden_overlaps: int = 0
    enforce_cloth_leg_zero: bool = True
    allow_node_only: bool = False


def classify_mesh_part(name: str) -> str:
    for key, pat in PART_PATTERNS.items():
        if pat.search(name):
            return key
    return "other"


def is_cloth_mesh(name: str) -> bool:
    return bool(CLOTH_MESH_PATTERN.search(name))


def is_leg_bone(name: str) -> bool:
    return bool(LEG_BONE_PATTERN.search(name))


def classify_clip_state(name: str) -> str | None:
    for state, pat in CLIP_STATE_MATCHERS:
        if pat.search(name):
            return state
    return None


def is_weapon_forbidden_pair(part_a: str, part_b: str) -> bool:
    pair = {part_a, part_b}
    return "weapon" in pair and bool(pair & WEAPON_FORBIDDEN_OVERLAP_PARTNERS)


def build_subframe_samples(f0: float, f1: float, min_samples: int = 24) -> list[float]:
    if f1 <= f0:
        return [float(f0)]
    count = max(2, int(min_samples))
    step = (f1 - f0) / float(count - 1)
    return [f0 + step * i for i in range(count - 1)] + [float(f1)]


def compute_edge_stretch_stats(
    rest_lengths: Sequence[float],
    pose_lengths: Sequence[float],
    threshold: float = 1.35,
    min_rest_len: float = 0.008,
) -> dict[str, Any]:
    if len(rest_lengths) != len(pose_lengths):
        raise ValueError("rest_lengths and pose_lengths must have identical length")
    max_ratio = 1.0
    over_count = 0
    evaluated = 0
    for lr, lp in zip(rest_lengths, pose_lengths):
        if lr < min_rest_len:
            continue
        evaluated += 1
        ratio = lp / lr
        if ratio > max_ratio:
            max_ratio = ratio
        if ratio > threshold:
            over_count += 1
    pct = (100.0 * over_count / evaluated) if evaluated > 0 else 0.0
    return {
        "evaluated_edges": evaluated,
        "max_stretch": round(max_ratio, 6),
        "over_threshold_edges": over_count,
        "over_threshold_pct": round(pct, 4),
    }


def compute_rigid_socket_drift(
    expected_pos: Sequence[float],
    actual_pos: Sequence[float],
    expected_quat: Sequence[float],
    actual_quat: Sequence[float],
) -> tuple[float, float]:
    dx = float(actual_pos[0]) - float(expected_pos[0])
    dy = float(actual_pos[1]) - float(expected_pos[1])
    dz = float(actual_pos[2]) - float(expected_pos[2])
    dist_mm = math.sqrt(dx * dx + dy * dy + dz * dz) * 1000.0

    def _norm_q(q: Sequence[float]) -> tuple[float, float, float, float]:
        mag = math.sqrt(sum(float(c) * float(c) for c in q))
        if mag < 1e-12:
            return (1.0, 0.0, 0.0, 0.0)
        return (float(q[0]) / mag, float(q[1]) / mag, float(q[2]) / mag, float(q[3]) / mag)

    qa = _norm_q(expected_quat)
    qb = _norm_q(actual_quat)
    dot = abs(qa[0] * qb[0] + qa[1] * qb[1] + qa[2] * qb[2] + qa[3] * qb[3])
    dot = max(-1.0, min(1.0, dot))
    angle_deg = math.degrees(2.0 * math.acos(dot))
    return (round(angle_deg, 4), round(dist_mm, 4))


def audit_cloth_leg_weights_pure(
    cloth_vertex_weights: Mapping[str, Sequence[Mapping[str, float]]],
    eps: float = 1e-6,
) -> dict[str, Any]:
    """Pure-Python evaluator for cloth/skirt leg-bone zero-leakage invariant."""
    audited_meshes: list[str] = []
    violating_meshes: dict[str, dict[str, Any]] = {}
    total_violating_verts = 0
    global_max_leg_weight = 0.0
    global_total_leg_weight = 0.0
    leg_bones_hit: set[str] = set()

    for mesh_name, vertices in sorted(cloth_vertex_weights.items()):
        if not is_cloth_mesh(mesh_name):
            continue
        audited_meshes.append(mesh_name)
        bad_verts = 0
        max_w = 0.0
        sum_w = 0.0
        mesh_bones: set[str] = set()
        for vweights in vertices:
            v_leg_sum = 0.0
            for bname, w in vweights.items():
                if w > eps and is_leg_bone(bname):
                    v_leg_sum += float(w)
                    mesh_bones.add(bname)
            if v_leg_sum > eps:
                bad_verts += 1
                max_w = max(max_w, v_leg_sum)
                sum_w += v_leg_sum
        if bad_verts > 0:
            total_violating_verts += bad_verts
            global_max_leg_weight = max(global_max_leg_weight, max_w)
            global_total_leg_weight += sum_w
            leg_bones_hit.update(mesh_bones)
            violating_meshes[mesh_name] = {
                "violating_verts": bad_verts,
                "max_leg_weight": round(max_w, 6),
                "total_leg_weight": round(sum_w, 6),
                "leg_bones_hit": sorted(mesh_bones),
            }

    return {
        "cloth_meshes_audited": audited_meshes,
        "violating_verts": total_violating_verts,
        "max_leg_weight": round(global_max_leg_weight, 6),
        "total_leg_weight": round(global_total_leg_weight, 6),
        "leg_bones_hit": sorted(leg_bones_hit),
        "per_mesh": violating_meshes,
    }


def evaluate_rig_audit_pass(
    metrics: Mapping[str, Any],
    thresholds: RigAuditThresholds,
) -> tuple[bool, list[str]]:
    errors: list[str] = []

    mode = str(metrics.get("animation_mode", "none"))
    actions_audited = int(metrics.get("actions_audited", 0))
    if mode == "node_only" and not thresholds.allow_node_only:
        errors.append("GLB has 0 Armatures (node-only animation); pass --allow-node-only to audit Track A2 / F1")
    if actions_audited <= 0:
        errors.append("no animation actions audited in GLB")

    stretch = metrics.get("edge_stretch", {})
    if stretch.get("rigid_max_stretch", 1.0) > thresholds.rigid_max_stretch:
        errors.append(
            f"rigid part stretched {stretch['rigid_max_stretch']:.4f}x > {thresholds.rigid_max_stretch:.4f}x"
        )
    if stretch.get("max_stretch", 1.0) > thresholds.hard_max_stretch:
        errors.append(
            f"max edge stretch {stretch['max_stretch']:.4f}x > strict ceiling {thresholds.hard_max_stretch:.4f}x"
        )
    if stretch.get("over_threshold_pct", 0.0) > thresholds.max_stretch_pct:
        errors.append(
            f"over-threshold stretched edges {stretch['over_threshold_pct']:.2f}% > {thresholds.max_stretch_pct:.2f}% "
            f"(threshold {thresholds.max_stretch:.2f}x)"
        )

    weapon = metrics.get("weapon_grip", {})
    if weapon.get("audited", False):
        if weapon.get("max_angle_deg", 0.0) > thresholds.max_weapon_angle_deg:
            errors.append(
                f"weapon detachment angle {weapon['max_angle_deg']:.2f} deg > {thresholds.max_weapon_angle_deg:.2f} deg"
            )
        if weapon.get("max_dist_mm", 0.0) > thresholds.max_weapon_dist_mm:
            errors.append(
                f"weapon grip drift {weapon['max_dist_mm']:.2f} mm > {thresholds.max_weapon_dist_mm:.2f} mm"
            )

    grounding = metrics.get("grounding", {})
    if grounding.get("min_z_non_pedestal_m", 0.0) < thresholds.min_z_floor_m:
        errors.append(
            f"non-pedestal min_z {grounding['min_z_non_pedestal_m']:.4f}m < floor {thresholds.min_z_floor_m:.4f}m"
        )
    if grounding.get("min_z_weapon_m") is not None and grounding["min_z_weapon_m"] < thresholds.min_z_floor_m:
        errors.append(
            f"weapon min_z {grounding['min_z_weapon_m']:.4f}m < floor {thresholds.min_z_floor_m:.4f}m"
        )

    seam = metrics.get("loop_seam", {})
    if seam.get("max_seam_mm", 0.0) > thresholds.max_loop_seam_mm:
        errors.append(
            f"loop seam mismatch {seam['max_seam_mm']:.3f} mm > {thresholds.max_loop_seam_mm:.3f} mm "
            f"(worst clip: {seam.get('worst_clip')})"
        )

    bvh = metrics.get("bvh_penetration", {})
    if bvh.get("weapon_forbidden_max_overlaps", 0) > thresholds.weapon_forbidden_overlaps:
        errors.append(
            f"weapon vs head/hair/cloak BVH overlap count {bvh['weapon_forbidden_max_overlaps']} > 0"
        )
    if bvh.get("max_general_delta", 0) > thresholds.max_bvh_overlap_delta:
        errors.append(
            f"general BVH penetration delta {bvh['max_general_delta']} > {thresholds.max_bvh_overlap_delta}"
        )

    cloth = metrics.get("cloth_leg_isolation", {})
    if thresholds.enforce_cloth_leg_zero and cloth.get("violating_verts", 0) > 0:
        errors.append(
            f"cloth/skirt leg-bone leakage: {cloth['violating_verts']} verts carry leg weights "
            f"(max={cloth.get('max_leg_weight', 0.0):.4f}, bones={cloth.get('leg_bones_hit', [])})"
        )

    return (len(errors) == 0, errors)


# ---------------------------------------------------------------------------
# Blender 5.3+ Clean Re-Import & Multi-Object Slotted Action Evaluation
# ---------------------------------------------------------------------------

def _strip_gltf_not_exported() -> int:
    removed = 0
    for col in list(bpy.data.collections):
        if "gltf_not_exported" in col.name.lower():
            for obj in list(col.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
                removed += 1
            bpy.data.collections.remove(col)
    return removed


def _collect_action_bindings(all_objs: Sequence[Any]) -> dict[str, list[tuple[Any, Any | None]]]:
    bindings: dict[str, list[tuple[Any, Any | None]]] = {}
    seen: dict[str, set[tuple[str, int]]] = {}

    def _add(act_name: str, obj: Any, slot: Any | None) -> None:
        handle = int(getattr(slot, "handle", -1)) if slot is not None else -1
        key = (obj.name, handle)
        bucket = seen.setdefault(act_name, set())
        if key in bucket:
            return
        bucket.add(key)
        bindings.setdefault(act_name, []).append((obj, slot))

    for obj in all_objs:
        ad = obj.animation_data
        if ad is None:
            continue
        if ad.action is not None:
            _add(ad.action.name, obj, getattr(ad, "action_slot", None))
        for tr in ad.nla_tracks:
            for st in tr.strips:
                if st.action is not None:
                    _add(st.action.name, obj, getattr(st, "action_slot", None))
    return bindings


def _mute_all_nla_tracks() -> int:
    muted = 0
    for obj in bpy.data.objects:
        ad = obj.animation_data
        if ad is None:
            continue
        for tr in ad.nla_tracks:
            if not tr.mute:
                tr.mute = True
                muted += 1
    return muted


def _assign_action_slot_safe(obj: Any, action: Any | None, slot: Any | None = None) -> None:
    if obj.animation_data is None:
        if action is None:
            return
        obj.animation_data_create()
    obj.animation_data.action = action
    if action is None:
        return
    if hasattr(obj.animation_data, "action_slot") and hasattr(action, "slots"):
        chosen = slot
        if chosen is None:
            chosen = next((s for s in action.slots if getattr(s, "target_id_type", "OBJECT") == "OBJECT"), None)
        if chosen is None and len(action.slots) > 0:
            chosen = action.slots[0]
        if chosen is not None:
            obj.animation_data.action_slot = chosen


def _capture_base_trs(all_objs: Sequence[Any]) -> dict[str, tuple[Any, Any, Any, str]]:
    saved: dict[str, tuple[Any, Any, Any, str]] = {}
    for obj in all_objs:
        rot = obj.rotation_quaternion.copy() if obj.rotation_mode == "QUATERNION" else obj.rotation_euler.copy()
        saved[obj.name] = (obj.location.copy(), rot, obj.scale.copy(), obj.rotation_mode)
    return saved


def _reset_scene_to_rest(
    all_objs: Sequence[Any],
    arms: Sequence[Any],
    base_trs: Mapping[str, tuple[Any, Any, Any, str]],
) -> None:
    for obj in all_objs:
        if obj.animation_data is not None:
            obj.animation_data.action = None
        if obj.name in base_trs:
            loc, rot, scl, rmode = base_trs[obj.name]
            obj.rotation_mode = rmode
            obj.location = loc.copy()
            if rmode == "QUATERNION":
                obj.rotation_quaternion = rot.copy()
            else:
                obj.rotation_euler = rot.copy()
            obj.scale = scl.copy()
    for arm in arms:
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.location = Vector((0.0, 0.0, 0.0))
            pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            pb.scale = Vector((1.0, 1.0, 1.0))
    bpy.context.scene.frame_set(0)
    bpy.context.view_layer.update()


def _eval_world_verts_and_edges(
    ob: Any, dg: Any
) -> tuple[list[Any], list[tuple[int, int]], list[tuple[int, int, int]]]:
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        mw = ev.matrix_world
        verts = [mw @ v.co for v in me.vertices]
        edges = [(e.vertices[0], e.vertices[1]) for e in me.edges]
        tris = [(t.vertices[0], t.vertices[1], t.vertices[2]) for t in me.loop_triangles]
        return verts, edges, tris
    finally:
        ev.to_mesh_clear()


def _pick_triad_indices(verts: Sequence[Any]) -> tuple[int, int, int] | None:
    n = len(verts)
    if n < 3:
        return None
    centroid = sum(verts, Vector((0.0, 0.0, 0.0))) / float(n)
    i0 = max(range(n), key=lambda i: (verts[i] - centroid).length_squared)
    v0 = verts[i0]
    i1 = max(range(n), key=lambda i: (verts[i] - v0).length_squared)
    v1 = verts[i1]
    e1 = v1 - v0
    if e1.length < 1e-6:
        return None
    i2 = max(range(n), key=lambda i: (verts[i] - v0).cross(e1).length_squared)
    if (verts[i2] - v0).cross(e1).length < 1e-8:
        return None
    return (i0, i1, i2)


def _frame_from_verts(verts: Sequence[Any], triad: tuple[int, int, int]) -> Any:
    n = len(verts)
    centroid = sum(verts, Vector((0.0, 0.0, 0.0))) / float(n)
    v0, v1, v2 = verts[triad[0]], verts[triad[1]], verts[triad[2]]
    x_axis = (v1 - v0).normalized()
    z_axis = x_axis.cross(v2 - v0).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, centroid.x),
        (x_axis.y, y_axis.y, z_axis.y, centroid.y),
        (x_axis.z, y_axis.z, z_axis.z, centroid.z),
        (0.0, 0.0, 0.0, 1.0),
    ))


def _find_weapon_reference_bone(arm_obj: Any, weapon_centroid: Any) -> Any | None:
    lower_map = {pb.name.lower(): pb for pb in arm_obj.pose.bones}
    for cand in WEAPON_BONE_PRIORITY:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    if not arm_obj.pose.bones:
        return None
    mw = arm_obj.matrix_world
    return min(
        arm_obj.pose.bones,
        key=lambda pb: ((mw @ pb.head) - weapon_centroid).length_squared,
    )


def _build_part_bvhs(
    meshes: Sequence[Any], part_by_obj: Mapping[str, str], dg: Any
) -> dict[str, Any]:
    part_verts: dict[str, list[Any]] = {}
    part_tris: dict[str, list[tuple[int, int, int]]] = {}
    for ob in meshes:
        pkey = part_by_obj[ob.name]
        if pkey == "pedestal":
            continue
        verts, _edges, tris = _eval_world_verts_and_edges(ob, dg)
        if not tris:
            continue
        vlist = part_verts.setdefault(pkey, [])
        tlist = part_tris.setdefault(pkey, [])
        offset = len(vlist)
        vlist.extend(verts)
        tlist.extend((a + offset, b + offset, c + offset) for a, b, c in tris)

    bvhs: dict[str, Any] = {}
    for pkey, vlist in part_verts.items():
        tlist = part_tris[pkey]
        if tlist:
            bvhs[pkey] = BVHTree.FromPolygons(vlist, tlist, epsilon=0.0)
    return bvhs


def _count_bvh_pairs(bvhs: Mapping[str, Any]) -> dict[tuple[str, str], int]:
    keys = sorted(bvhs.keys())
    counts: dict[tuple[str, str], int] = {}
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ka, kb = keys[i], keys[j]
            counts[(ka, kb)] = len(bvhs[ka].overlap(bvhs[kb]))
    return counts


def _extract_cloth_vertex_weights(meshes: Sequence[Any], arm_obj: Any | None) -> dict[str, list[dict[str, float]]]:
    bone_set = {b.name for b in arm_obj.data.bones} if arm_obj is not None else None
    out: dict[str, list[dict[str, float]]] = {}
    for ob in meshes:
        if not is_cloth_mesh(ob.name):
            continue
        gnames = [g.name for g in ob.vertex_groups]
        verts_data: list[dict[str, float]] = []
        for v in ob.data.vertices:
            row: dict[str, float] = {}
            for g in v.groups:
                if g.group < len(gnames) and g.weight > 1e-6:
                    bname = gnames[g.group]
                    if bone_set is None or bname in bone_set:
                        row[bname] = float(g.weight)
            verts_data.append(row)
        out[ob.name] = verts_data
    return out


def run_audit(args: argparse.Namespace) -> dict[str, Any]:
    if bpy is None:
        raise RuntimeError("Blender bpy module unavailable; run audit_gltf_rig.py inside Blender 5.3+")

    import _bpyx as bx  # noqa: E402

    glb_path = os.path.abspath(args.glb)
    if not os.path.isfile(glb_path):
        raise FileNotFoundError(f"GLB not found: {glb_path}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = bpy.ops.import_scene.gltf(filepath=glb_path)
    if res != {"FINISHED"}:
        raise RuntimeError(f"glTF import failed: {res}")

    stripped_helpers = _strip_gltf_not_exported()
    bpy.context.view_layer.update()

    all_objs = list(bpy.context.scene.objects)
    arms = [o for o in all_objs if o.type == "ARMATURE"]
    meshes = [o for o in all_objs if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("Imported GLB has 0 MESH objects after stripping glTF_not_exported")

    action_bindings = _collect_action_bindings(all_objs)
    muted_nla = _mute_all_nla_tracks()
    base_trs = _capture_base_trs(all_objs)
    _reset_scene_to_rest(all_objs, arms, base_trs)

    arm_mods_forced = 0
    for ob in meshes:
        for m in ob.modifiers:
            if m.type == "ARMATURE":
                m.use_deform_preserve_volume = False
                arm_mods_forced += 1

    part_by_obj = {o.name: classify_mesh_part(o.name) for o in meshes}
    arm_obj = arms[0] if arms else None
    anim_mode = "skeletal" if arm_obj is not None else "node_only"

    cloth_weights = _extract_cloth_vertex_weights(meshes, arm_obj)
    cloth_report = audit_cloth_leg_weights_pure(cloth_weights)

    dg = bpy.context.evaluated_depsgraph_get()
    rest_edges_by_obj: dict[str, tuple[list[tuple[int, int]], list[float]]] = {}
    total_eval_edges = 0
    weapon_obj = next((o for o in meshes if part_by_obj[o.name] == "weapon"), None)
    weapon_triad: tuple[int, int, int] | None = None
    weapon_ref_bone: Any | None = None
    weapon_rel_rest: Any | None = None

    with bx.evaluable(meshes):
        for ob in meshes:
            verts, edges, _tris = _eval_world_verts_and_edges(ob, dg)
            if part_by_obj[ob.name] != "pedestal":
                rest_lens = [(verts[a] - verts[b]).length for a, b in edges]
                rest_edges_by_obj[ob.name] = (edges, rest_lens)
                total_eval_edges += sum(1 for lr in rest_lens if lr >= args.min_edge_len)
            if ob == weapon_obj and arm_obj is not None:
                weapon_triad = _pick_triad_indices(verts)
                if weapon_triad is not None:
                    wep_mat = _frame_from_verts(verts, weapon_triad)
                    weapon_ref_bone = _find_weapon_reference_bone(arm_obj, wep_mat.to_translation())
                    if weapon_ref_bone is not None:
                        bone_world_rest = arm_obj.matrix_world @ weapon_ref_bone.matrix
                        weapon_rel_rest = bone_world_rest.inverted() @ wep_mat

        rest_bvhs = _build_part_bvhs(meshes, part_by_obj, dg)
        rest_pair_counts = _count_bvh_pairs(rest_bvhs)

    actions = sorted(list(bpy.data.actions), key=lambda a: a.name)
    global_max_stretch = 1.0
    rigid_max_stretch = 1.0
    global_over_edges: set[tuple[str, int]] = set()
    weapon_angles: list[float] = []
    weapon_dists: list[float] = []
    min_z_non_pedestal = math.inf
    min_z_weapon: float | None = None
    weapon_forbidden_max = 0
    max_general_bvh_delta = 0
    bvh_worst_pairs: dict[str, dict[str, Any]] = {}
    loop_seams_mm: dict[str, float] = {}
    per_clip: list[dict[str, Any]] = []
    audited_action_count = 0

    scene = bpy.context.scene
    with bx.evaluable(meshes):
        for act in actions:
            targets = action_bindings.get(act.name, [])
            if not targets and arm_obj is not None:
                targets = [(arm_obj, None)]
            if not targets:
                continue

            _reset_scene_to_rest(all_objs, arms, base_trs)
            for obj, slot in targets:
                _assign_action_slot_safe(obj, act, slot)

            audited_action_count += 1
            f0, f1 = float(act.frame_range[0]), float(act.frame_range[1])
            frames = build_subframe_samples(f0, f1, min_samples=args.samples_per_clip)
            clip_state = classify_clip_state(act.name)

            clip_max_stretch = 1.0
            clip_max_angle = 0.0
            clip_max_dist = 0.0
            clip_min_z = math.inf
            clip_forbidden_max = 0
            first_verts: dict[str, list[Any]] = {}
            last_verts: dict[str, list[Any]] = {}

            for idx, fr in enumerate(frames):
                scene.frame_set(int(math.floor(fr)), subframe=float(fr - math.floor(fr)))
                bpy.context.view_layer.update()
                dg = bpy.context.evaluated_depsgraph_get()

                for ob in meshes:
                    pkey = part_by_obj[ob.name]
                    verts, _edges, _tris = _eval_world_verts_and_edges(ob, dg)
                    if idx == 0:
                        first_verts[ob.name] = verts
                    if idx == len(frames) - 1:
                        last_verts[ob.name] = verts

                    if pkey != "pedestal":
                        if verts:
                            ob_min_z = min(v.z for v in verts)
                            min_z_non_pedestal = min(min_z_non_pedestal, ob_min_z)
                            clip_min_z = min(clip_min_z, ob_min_z)
                            if pkey == "weapon":
                                min_z_weapon = ob_min_z if min_z_weapon is None else min(min_z_weapon, ob_min_z)

                        edges_rest, lens_rest = rest_edges_by_obj[ob.name]
                        lens_pose = [(verts[a] - verts[b]).length for a, b in edges_rest]
                        st = compute_edge_stretch_stats(
                            lens_rest, lens_pose, threshold=args.max_stretch, min_rest_len=args.min_edge_len
                        )
                        clip_max_stretch = max(clip_max_stretch, st["max_stretch"])
                        global_max_stretch = max(global_max_stretch, st["max_stretch"])
                        if pkey in RIGID_PART_KEYS:
                            rigid_max_stretch = max(rigid_max_stretch, st["max_stretch"])
                        if st["over_threshold_edges"] > 0:
                            for ei, (lr, lp) in enumerate(zip(lens_rest, lens_pose)):
                                if lr >= args.min_edge_len and (lp / lr) > args.max_stretch:
                                    global_over_edges.add((ob.name, ei))

                    if (
                        ob == weapon_obj
                        and arm_obj is not None
                        and weapon_triad is not None
                        and weapon_ref_bone is not None
                        and weapon_rel_rest is not None
                    ):
                        wep_pose = _frame_from_verts(verts, weapon_triad)
                        bone_pose = arm_obj.matrix_world @ weapon_ref_bone.matrix
                        wep_expected = bone_pose @ weapon_rel_rest
                        ang, dist_mm = compute_rigid_socket_drift(
                            tuple(wep_expected.to_translation()),
                            tuple(wep_pose.to_translation()),
                            tuple(wep_expected.to_quaternion()),
                            tuple(wep_pose.to_quaternion()),
                        )
                        weapon_angles.append(ang)
                        weapon_dists.append(dist_mm)
                        clip_max_angle = max(clip_max_angle, ang)
                        clip_max_dist = max(clip_max_dist, dist_mm)

                frame_bvhs = _build_part_bvhs(meshes, part_by_obj, dg)
                frame_counts = _count_bvh_pairs(frame_bvhs)
                for (ka, kb), fcnt in frame_counts.items():
                    rcnt = rest_pair_counts.get((ka, kb), 0)
                    forb = is_weapon_forbidden_pair(ka, kb)
                    delta = max(0, int(fcnt) - int(rcnt))
                    pair_key = f"{ka}_vs_{kb}"
                    if forb:
                        weapon_forbidden_max = max(weapon_forbidden_max, fcnt)
                        clip_forbidden_max = max(clip_forbidden_max, fcnt)
                    else:
                        max_general_bvh_delta = max(max_general_bvh_delta, delta)
                    prev = bvh_worst_pairs.get(pair_key)
                    if prev is None or fcnt > prev["max_frame_overlaps"]:
                        bvh_worst_pairs[pair_key] = {
                            "rest_overlaps": rcnt,
                            "max_frame_overlaps": fcnt,
                            "max_delta": delta,
                            "forbidden_weapon_pair": forb,
                            "worst_clip": act.name,
                            "worst_frame": round(fr, 3),
                        }

            clip_seam_mm: float | None = None
            if clip_state in LOOP_STATES:
                max_disp_m = 0.0
                for ob in meshes:
                    v0 = first_verts.get(ob.name, [])
                    v1 = last_verts.get(ob.name, [])
                    for a, b in zip(v0, v1):
                        d = (a - b).length
                        if d > max_disp_m:
                            max_disp_m = d
                clip_seam_mm = round(max_disp_m * 1000.0, 4)
                loop_seams_mm[act.name] = clip_seam_mm

            per_clip.append({
                "clip": act.name,
                "state": clip_state,
                "targets": len(targets),
                "frames_sampled": len(frames),
                "max_stretch": round(clip_max_stretch, 6),
                "weapon_max_angle_deg": round(clip_max_angle, 4),
                "weapon_max_dist_mm": round(clip_max_dist, 4),
                "min_z_non_pedestal_m": round(clip_min_z, 4) if math.isfinite(clip_min_z) else None,
                "loop_seam_mm": clip_seam_mm,
                "weapon_forbidden_max_overlaps": clip_forbidden_max,
            })

    _reset_scene_to_rest(all_objs, arms, base_trs)

    thresholds = RigAuditThresholds(
        max_stretch=args.max_stretch,
        hard_max_stretch=args.hard_max_stretch,
        max_stretch_pct=args.max_stretch_pct,
        rigid_max_stretch=args.rigid_max_stretch,
        min_edge_len_m=args.min_edge_len,
        max_weapon_angle_deg=args.max_weapon_angle_deg,
        max_weapon_dist_mm=args.max_weapon_dist_mm,
        min_z_floor_m=args.min_z_floor,
        max_loop_seam_mm=args.max_loop_seam_mm,
        max_bvh_overlap_delta=args.max_bvh_overlap_delta,
        enforce_cloth_leg_zero=not args.no_cloth_leg_zero,
        allow_node_only=args.allow_node_only,
    )

    worst_loop_clip = max(loop_seams_mm, key=lambda k: loop_seams_mm[k]) if loop_seams_mm else None
    max_seam_mm = loop_seams_mm[worst_loop_clip] if worst_loop_clip is not None else 0.0
    over_pct = (100.0 * len(global_over_edges) / total_eval_edges) if total_eval_edges > 0 else 0.0

    metrics: dict[str, Any] = {
        "animation_mode": anim_mode,
        "actions_audited": audited_action_count,
        "edge_stretch": {
            "evaluated_edges": total_eval_edges,
            "min_edge_len_m": thresholds.min_edge_len_m,
            "max_stretch": round(global_max_stretch, 6),
            "rigid_max_stretch": round(rigid_max_stretch, 6),
            "over_threshold_edges": len(global_over_edges),
            "over_threshold_pct": round(over_pct, 4),
            "threshold": thresholds.max_stretch,
            "hard_ceiling": thresholds.hard_max_stretch,
        },
        "weapon_grip": {
            "audited": len(weapon_angles) > 0,
            "weapon_mesh": weapon_obj.name if weapon_obj else None,
            "reference_bone": weapon_ref_bone.name if weapon_ref_bone else None,
            "max_angle_deg": round(max(weapon_angles), 4) if weapon_angles else 0.0,
            "max_dist_mm": round(max(weapon_dists), 4) if weapon_dists else 0.0,
            "mean_dist_mm": round(sum(weapon_dists) / len(weapon_dists), 4) if weapon_dists else 0.0,
        },
        "grounding": {
            "min_z_non_pedestal_m": round(min_z_non_pedestal, 4) if math.isfinite(min_z_non_pedestal) else 0.0,
            "min_z_weapon_m": round(min_z_weapon, 4) if min_z_weapon is not None else None,
            "floor_m": thresholds.min_z_floor_m,
        },
        "loop_seam": {
            "max_seam_mm": max_seam_mm,
            "worst_clip": worst_loop_clip,
            "per_clip_mm": loop_seams_mm,
            "limit_mm": thresholds.max_loop_seam_mm,
        },
        "bvh_penetration": {
            "weapon_forbidden_max_overlaps": weapon_forbidden_max,
            "max_general_delta": max_general_bvh_delta,
            "pairs": bvh_worst_pairs,
        },
        "cloth_leg_isolation": cloth_report,
    }

    passed, errors = evaluate_rig_audit_pass(metrics, thresholds)

    report: dict[str, Any] = {
        "ok": True,
        "pass": passed,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "blender_version": bpy.app.version_string,
        "file": glb_path.replace("\\", "/"),
        "glb_sha256": bx.sha256_file(glb_path),
        "import_hygiene": {
            "stripped_gltf_not_exported": stripped_helpers,
            "muted_nla_tracks": muted_nla,
            "armature_mods_lbs_forced": arm_mods_forced,
            "armatures": len(arms),
            "actions_total": len(actions),
            "actions_audited": audited_action_count,
        },
        "metrics": metrics,
        "per_clip": per_clip,
        "errors": errors,
    }
    if args.receipt:
        report["receipt_path"] = bx.atomic_write_json(args.receipt, report).replace("\\", "/")
    return report


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Strict glTF rig deformation & node-only animation auditor.")
    ap.add_argument("glb", help="Path to sandbox .glb asset")
    ap.add_argument("--max-stretch", type=float, default=1.35, help="Edge stretch threshold L_pose/L_rest (default 1.35)")
    ap.add_argument("--hard-max-stretch", type=float, default=1.65, help="Strict hard ceiling (default 1.65x)")
    ap.add_argument("--max-stretch-pct", type=float, default=1.0, help="Max %% of edges over --max-stretch (default 1.0%%)")
    ap.add_argument("--rigid-max-stretch", type=float, default=1.02, help="Max stretch on rigid parts (default 1.02x)")
    ap.add_argument("--min-edge-len", type=float, default=0.008, help="Ignore rest micro-edges shorter than this (m)")
    ap.add_argument("--max-weapon-angle-deg", type=float, default=15.0, help="Max weapon detachment angle (deg)")
    ap.add_argument("--max-weapon-dist-mm", type=float, default=25.0, help="Max weapon grip drift (mm)")
    ap.add_argument("--min-z-floor", type=float, default=-0.002, help="Min allowed world Z for non-pedestal/weapon (m)")
    ap.add_argument("--max-loop-seam-mm", type=float, default=1.0, help="Max loop first/last vertex seam (mm, default 1.0)")
    ap.add_argument("--max-bvh-overlap-delta", type=int, default=100, help="Max non-weapon BVH overlap delta vs rest")
    ap.add_argument("--samples-per-clip", type=int, default=24, help="Subframe samples per clip (default 24)")
    ap.add_argument("--cloth-leg-zero", action="store_true", help="Explicitly enforce cloth/skirt leg-bone zero leakage (enabled by default)")
    ap.add_argument("--no-cloth-leg-zero", action="store_true", help="Disable cloth/skirt leg-bone zero-leakage gate")
    ap.add_argument("--allow-node-only", action="store_true", help="Allow 0-Armature Node TRS animations (Track A2 / F1)")
    ap.add_argument("--require-pass", action="store_true", help="Exit with code 3 when audit fails")
    ap.add_argument("--receipt", default="", help="Optional atomic JSON receipt path")
    return ap.parse_args(argv)


def main() -> None:
    args = _parse_args()
    report = run_audit(args)
    print("@@JSON@@" + json.dumps(report, ensure_ascii=False))
    if args.require_pass and not report["pass"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
