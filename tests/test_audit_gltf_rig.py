# SPDX-License-Identifier: MIT
"""Pure-Python unit tests for foundry/audit_gltf_rig.py (no bpy required).

Run locally:
  python -m unittest tests/test_audit_gltf_rig.py -v
"""

from __future__ import annotations

import os
import py_compile
import sys
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
FOUNDRY_DIR = os.path.join(os.path.dirname(TESTS_DIR), "foundry")
if FOUNDRY_DIR not in sys.path:
    sys.path.insert(0, FOUNDRY_DIR)

import audit_gltf_rig as rig_audit  # noqa: E402


class TestAuditGltfRig(unittest.TestCase):
    def test_cloth_mesh_and_leg_bone_classification(self) -> None:
        self.assertTrue(rig_audit.is_cloth_mesh("part_cloak"))
        self.assertTrue(rig_audit.is_cloth_mesh("part_coat_skirt"))
        self.assertTrue(rig_audit.is_cloth_mesh("officer_coat_hem"))
        self.assertTrue(rig_audit.is_cloth_mesh("cape_01"))
        self.assertFalse(rig_audit.is_cloth_mesh("part_body"))
        self.assertFalse(rig_audit.is_cloth_mesh("officer_weapon"))

        for leg_bone in (
            "DEF-thigh.L",
            "mixamorig:LeftUpLeg",
            "CC_Base_R_Calf",
            "Shin_L",
            "Foot.R",
            "UpperLeg_R",
            "LowerLeg.L",
            "L_Leg",
        ):
            self.assertTrue(rig_audit.is_leg_bone(leg_bone), f"Expected leg bone: {leg_bone}")

        for safe_bone in (
            "Pedestal_Anchor",
            "Pelvis",
            "Hips",
            "Spine",
            "Chest",
            "Cloak_01",
            "Skirt_F",
            "UpperArm_R",
            "Weapon_Socket",
        ):
            self.assertFalse(rig_audit.is_leg_bone(safe_bone), f"False positive leg bone: {safe_bone}")

    def test_cloth_leg_zero_isolation_gate(self) -> None:
        clean_weights = {
            "part_coat_skirt": [
                {"Pelvis": 0.4, "Skirt_F": 0.6},
                {"Skirt_L": 1.0},
            ],
            "part_cloak": [
                {"Chest": 0.3, "Cloak_01": 0.7},
                {"Cloak_02": 1.0},
            ],
            "part_body": [
                {"DEF-thigh.L": 1.0},
            ],
        }
        clean = rig_audit.audit_cloth_leg_weights_pure(clean_weights)
        self.assertEqual(clean["violating_verts"], 0)
        self.assertEqual(clean["leg_bones_hit"], [])
        self.assertEqual(clean["cloth_meshes_audited"], ["part_cloak", "part_coat_skirt"])

        leaked_weights = {
            "part_coat_skirt": [
                {"Pelvis": 0.7, "DEF-thigh.L": 0.3},
                {"Skirt_R": 0.95, "mixamorig:RightUpLeg": 0.05},
            ],
        }
        leaked = rig_audit.audit_cloth_leg_weights_pure(leaked_weights)
        self.assertEqual(leaked["violating_verts"], 2)
        self.assertAlmostEqual(leaked["max_leg_weight"], 0.3, places=5)
        self.assertEqual(leaked["leg_bones_hit"], ["DEF-thigh.L", "mixamorig:RightUpLeg"])

    def test_strict_165_stretch_ceiling_rejects_excessive_tear(self) -> None:
        thresholds = rig_audit.RigAuditThresholds()
        base_metrics = {
            "animation_mode": "skeletal",
            "actions_audited": 6,
            "edge_stretch": {
                "max_stretch": 1.92,
                "rigid_max_stretch": 1.0,
                "over_threshold_pct": 0.4,
            },
            "weapon_grip": {"audited": True, "max_angle_deg": 2.0, "max_dist_mm": 1.5},
            "grounding": {"min_z_non_pedestal_m": 0.0, "min_z_weapon_m": 0.05},
            "loop_seam": {"max_seam_mm": 0.3, "worst_clip": "Move_Stride"},
            "bvh_penetration": {"weapon_forbidden_max_overlaps": 0, "max_general_delta": 12},
            "cloth_leg_isolation": {"violating_verts": 0},
        }
        passed, errors = rig_audit.evaluate_rig_audit_pass(base_metrics, thresholds)
        self.assertFalse(passed)
        self.assertTrue(any("1.6500x" in e for e in errors))

    def test_loop_seam_1mm_gate_and_clip_state_classifier(self) -> None:
        self.assertEqual(rig_audit.classify_clip_state("Move_Stride"), "move")
        self.assertEqual(rig_audit.classify_clip_state("Idle_Guard"), "idle")
        self.assertEqual(rig_audit.classify_clip_state("Melee_Attack"), "attack")
        self.assertEqual(rig_audit.classify_clip_state("Die_Collapse"), "die")

        thresholds = rig_audit.RigAuditThresholds()
        metrics = {
            "animation_mode": "skeletal",
            "actions_audited": 6,
            "edge_stretch": {"max_stretch": 1.42, "rigid_max_stretch": 1.0, "over_threshold_pct": 0.5},
            "weapon_grip": {"audited": True, "max_angle_deg": 1.0, "max_dist_mm": 0.8},
            "grounding": {"min_z_non_pedestal_m": 0.001, "min_z_weapon_m": 0.02},
            "loop_seam": {"max_seam_mm": 1.45, "worst_clip": "Move_Stride"},
            "bvh_penetration": {"weapon_forbidden_max_overlaps": 0, "max_general_delta": 5},
            "cloth_leg_isolation": {"violating_verts": 0},
        }
        passed, errors = rig_audit.evaluate_rig_audit_pass(metrics, thresholds)
        self.assertFalse(passed)
        self.assertTrue(any("loop seam mismatch" in e for e in errors))

    def test_node_only_mode_requires_explicit_flag_and_enforces_floor(self) -> None:
        node_metrics = {
            "animation_mode": "node_only",
            "actions_audited": 4,
            "edge_stretch": {"max_stretch": 1.0, "rigid_max_stretch": 1.0, "over_threshold_pct": 0.0},
            "weapon_grip": {"audited": False, "max_angle_deg": 0.0, "max_dist_mm": 0.0},
            "grounding": {"min_z_non_pedestal_m": 0.002, "min_z_weapon_m": 0.04},
            "loop_seam": {"max_seam_mm": 0.0, "worst_clip": "Move_Stride"},
            "bvh_penetration": {"weapon_forbidden_max_overlaps": 0, "max_general_delta": 0},
            "cloth_leg_isolation": {"violating_verts": 0},
        }
        passed_default, errs_default = rig_audit.evaluate_rig_audit_pass(
            node_metrics, rig_audit.RigAuditThresholds(allow_node_only=False)
        )
        self.assertFalse(passed_default)
        self.assertTrue(any("--allow-node-only" in e for e in errs_default))

        passed_node, errs_node = rig_audit.evaluate_rig_audit_pass(
            node_metrics, rig_audit.RigAuditThresholds(allow_node_only=True)
        )
        self.assertTrue(passed_node, errs_node)

        clipped = dict(node_metrics)
        clipped["grounding"] = {"min_z_non_pedestal_m": -0.015, "min_z_weapon_m": 0.04}
        passed_clip, errs_clip = rig_audit.evaluate_rig_audit_pass(
            clipped, rig_audit.RigAuditThresholds(allow_node_only=True)
        )
        self.assertFalse(passed_clip)
        self.assertTrue(any("min_z" in e for e in errs_clip))

    def test_audit_script_compiles_cleanly(self) -> None:
        target = os.path.join(FOUNDRY_DIR, "audit_gltf_rig.py")
        py_compile.compile(target, doraise=True)


if __name__ == "__main__":
    unittest.main()
