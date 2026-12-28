# SPDX-License-Identifier: MIT
"""Pure-Python unit tests for blender-cc0-foundry (no bpy required).

Run locally:
  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import py_compile
import re
import sys
import tempfile
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TESTS_DIR)
FOUNDRY_DIR = os.path.join(REPO_ROOT, "foundry")
GATES_DIR = os.path.join(REPO_ROOT, "gates")

for _p in (FOUNDRY_DIR, GATES_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cc0_license_gate as lic  # noqa: E402
import cloth_sewing_garment as sew  # noqa: E402
import joint_regressor as reg  # noqa: E402
import midpoly_trimsheet_prop as trim  # noqa: E402
import openvdb_sdf_blockout as sdf  # noqa: E402


FORBIDDEN_BLENDER_PATTERNS = (
    re.compile(r"\bShaderNodeSeparateRGB\b"),
    re.compile(r"\bShaderNodeCombineRGB\b"),
    re.compile(r"\bBLENDER_EEVEE_NEXT\b"),
    re.compile(r"\.use_nodes\s*=\s*True\b"),
    re.compile(r"\.use_auto_smooth\s*="),
    re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+|H:\\next_game_seed", re.IGNORECASE),
)
LEG_BONE_RE = re.compile(r"(?:thigh|shin|calf|foot|feet|ankle|knee|upleg|leg)", re.IGNORECASE)


class TestCC0FoundryPipeline(unittest.TestCase):
    def test_all_scripts_compile_and_obey_blender53_hygiene(self) -> None:
        targets = (
            os.path.join(FOUNDRY_DIR, "_bpyx.py"),
            os.path.join(FOUNDRY_DIR, "openvdb_sdf_blockout.py"),
            os.path.join(FOUNDRY_DIR, "cloth_sewing_garment.py"),
            os.path.join(FOUNDRY_DIR, "midpoly_trimsheet_prop.py"),
            os.path.join(FOUNDRY_DIR, "joint_regressor.py"),
            os.path.join(FOUNDRY_DIR, "audit_gltf_rig.py"),
            os.path.join(GATES_DIR, "glb_probe.py"),
            os.path.join(GATES_DIR, "cc0_license_gate.py"),
        )
        for full in targets:
            py_compile.compile(full, doraise=True)
            with open(full, "r", encoding="utf-8") as f:
                src = f.read()
            rel = os.path.relpath(full, REPO_ROOT).replace("\\", "/")
            for pat in FORBIDDEN_BLENDER_PATTERNS:
                self.assertIsNone(pat.search(src), f"{rel} matched forbidden pattern {pat.pattern}")

    def test_midpoly_exporter_enforces_mikktspace_tangents_and_gltf_orm(self) -> None:
        full = os.path.join(FOUNDRY_DIR, "midpoly_trimsheet_prop.py")
        with open(full, "r", encoding="utf-8") as f:
            src = f.read()
        self.assertRegex(src, r"\bexport_tangents\s*=\s*True\b")
        self.assertIn("glTF Material Output", src)
        self.assertIn("Occlusion", src)
        self.assertIn("ShaderNodeSeparateColor", src)
        self.assertIn("WEIGHTED_NORMAL", src)
        self.assertIn("TRIANGULATE", src)

    def test_output_path_guards_block_protected_directories(self) -> None:
        for fn in (
            sdf.guard_output_path,
            sew.guard_output_path,
            trim.guard_output_path,
            reg.guard_output_path,
            lic.guard_output_path,
        ):
            with self.assertRaises(ValueError):
                fn("/tmp/repo/foundry/test.glb")
            with self.assertRaises(ValueError):
                fn("/tmp/repo/gates/test.glb")
            with self.assertRaises(ValueError):
                fn("/tmp/repo/skills/test.json")
            with self.assertRaises(ValueError):
                fn("/tmp/repo/recipes/test.json")
            with self.assertRaises(ValueError):
                fn("/tmp/repo/public/models/units/test.glb", protected_segments=("/public/models/",))
            safe = fn("/tmp/repo/out/cc0_foundry/test.glb")
            self.assertTrue(safe.replace("\\", "/").endswith("out/cc0_foundry/test.glb"))

    def test_trim_band_layout_and_tint_plate_neutrality(self) -> None:
        errs = trim.validate_trim_band_layout(list(trim.TRIM_BANDS.values()), tex_size=1024)
        self.assertEqual(errs, [], f"Trim band layout errors: {errs}")
        self.assertEqual(len(trim.TRIM_BANDS), 4)

        r, g, b = trim.TRIM_BANDS["heraldry_plate"].base_rgb
        cmax = max(r, g, b)
        cmin = min(r, g, b)
        sat = (cmax - cmin) / cmax if cmax > 0 else 0.0
        self.assertLessEqual(sat, 0.25)

    def test_trim_uv_projection_forward_and_mirrored_handedness(self) -> None:
        band = trim.TRIM_BANDS["brass_trim"]
        quad_front = [
            (0.05, -0.05, 0.10),
            (0.25, -0.05, 0.10),
            (0.25, -0.05, 0.50),
            (0.05, -0.05, 0.50),
        ]
        uvs_fwd = trim.project_face_uvs_to_band(quad_front, (0.0, -1.0, 0.0), band)
        su0, su1 = band.safe_u
        sv0, sv1 = band.safe_v
        for u, v in uvs_fwd:
            self.assertGreaterEqual(u, su0 - 1e-6)
            self.assertLessEqual(u, su1 + 1e-6)
            self.assertGreaterEqual(v, sv0 - 1e-6)
            self.assertLessEqual(v, sv1 + 1e-6)

        det_fwd_1 = trim.compute_uv_triangle_det_blender(uvs_fwd[0], uvs_fwd[1], uvs_fwd[2])
        det_fwd_2 = trim.compute_uv_triangle_det_blender(uvs_fwd[0], uvs_fwd[2], uvs_fwd[3])
        self.assertGreater(det_fwd_1, 1e-3)
        self.assertGreater(det_fwd_2, 1e-3)

        uvs_mirrored = list(reversed(uvs_fwd))
        det_mir_1 = trim.compute_uv_triangle_det_blender(uvs_mirrored[0], uvs_mirrored[1], uvs_mirrored[2])
        det_mir_2 = trim.compute_uv_triangle_det_blender(uvs_mirrored[0], uvs_mirrored[2], uvs_mirrored[3])
        self.assertLess(det_mir_1, -1e-3)
        self.assertLess(det_mir_2, -1e-3)

        uvs_uflip = [(1.0 - u, v) for u, v in uvs_fwd]
        det_uflip = trim.compute_uv_triangle_det_blender(uvs_uflip[0], uvs_uflip[1], uvs_uflip[2])
        self.assertLess(det_uflip, -1e-3)

    def test_tangent_normal_heightfield_encoding(self) -> None:
        flat = trim.height_gradients_to_tangent_normal(0.0, 0.0)
        self.assertAlmostEqual(flat[0], 0.5, places=6)
        self.assertAlmostEqual(flat[1], 0.5, places=6)
        self.assertAlmostEqual(flat[2], 1.0, places=6)

        tilted = trim.height_gradients_to_tangent_normal(1.0, 0.0, strength=1.0)
        self.assertLess(tilted[0], 0.5)
        self.assertAlmostEqual(tilted[1], 0.5, places=6)
        nx, ny, nz = (tilted[0] * 2 - 1, tilted[1] * 2 - 1, tilted[2] * 2 - 1)
        self.assertAlmostEqual(nx * nx + ny * ny + nz * nz, 1.0, places=6)

    def test_cloth_sewing_weights_are_normalized_and_leg_free(self) -> None:
        samples = [
            (0.0, -0.22, 0.58),
            (0.20, 0.0, 0.30),
            (-0.20, 0.0, 0.18),
            (0.0, 0.24, 0.22),
        ]
        for x, y, z in samples:
            w = sew.compute_coat_skirt_chain_weights(x, y, z, z_bot=0.16, z_top=0.59)
            self.assertLessEqual(len(w), 4)
            self.assertAlmostEqual(sum(w.values()), 1.0, places=3)
            for bname in w:
                self.assertIsNone(LEG_BONE_RE.search(bname), f"Leg bone leaked into skirt: {bname}")

        for z in (0.90, 0.70, 0.45, 0.24):
            wc = sew.compute_cloak_chain_weights(z, z_bot=0.24, z_top=0.90)
            self.assertLessEqual(len(wc), 4)
            self.assertAlmostEqual(sum(wc.values()), 1.0, places=3)
            for bname in wc:
                self.assertIsNone(LEG_BONE_RE.search(bname), f"Leg bone leaked into cloak: {bname}")

    def test_cc0_manifest_accepts_clean_and_blocks_contaminated_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset_path = os.path.join(tmp, "base_cuirass.glb")
            with open(asset_path, "wb") as f:
                f.write(b"glTF_dummy_cc0_payload")

            manifest = lic.build_cc0_manifest_from_dir(tmp, source_label="blender53_openvdb_native")
            passed, errs = lic.validate_cc0_manifest(manifest, base_dir=tmp, verify_hashes=True)
            self.assertTrue(passed, errs)

            tampered = dict(manifest)
            tampered["assets"] = [dict(manifest["assets"][0], sha256="0" * 64)]
            ok_t, errs_t = lic.validate_cc0_manifest(tampered, base_dir=tmp, verify_hashes=True)
            self.assertFalse(ok_t)
            self.assertTrue(any("sha256 mismatch" in e for e in errs_t))

            bad_cases = [
                {"license": "CC-BY-NC-SA-4.0", "source": "MeshCoder"},
                {"license": "Tencent-Community-License", "source": "Hunyuan3D-2.1"},
                {"license": "NVIDIA-NC", "source": "PartField"},
                {"license": "CC0-1.0", "source": "Mixamo raw export"},
                {"license": "NOASSERTION", "source": "unverified_repo"},
                {"license": "GPL-3.0-only", "source": "copyleft_bundle"},
                {"license": "CC0-1.0", "ai_generated": True},
                {"license": "CC0-1.0", "paid_addons_required": ["QuadRemesher"]},
            ]
            for patch in bad_cases:
                bad_manifest = {
                    "schema_version": 1,
                    "track": "track1_pure_cc0",
                    "assets": [dict(manifest["assets"][0], **patch)],
                }
                ok_b, _ = lic.validate_cc0_manifest(bad_manifest, base_dir=tmp, verify_hashes=False)
                self.assertFalse(ok_b, f"Expected manifest failure for {patch}")

    def test_shape_key_joint_regressor_tracks_bulky_shoulders_and_height(self) -> None:
        basis = [
            (0.18, 0.0, 0.80),
            (0.22, 0.0, 0.80),
            (0.32, 0.0, 0.78),
            (0.36, 0.0, 0.78),
        ]
        deltas = {
            "Shoulder_Width": [
                (0.06, 0.0, 0.0),
                (0.06, 0.0, 0.0),
                (0.10, 0.0, 0.0),
                (0.10, 0.0, 0.0),
            ],
            "Body_Height": [
                (0.0, 0.0, 0.20),
                (0.0, 0.0, 0.20),
                (0.0, 0.0, 0.20),
                (0.0, 0.0, 0.20),
            ],
        }
        deformed = reg.evaluate_shape_key_vertices(basis, deltas, {"Shoulder_Width": 0.5, "Body_Height": 0.5})
        joints = reg.compute_regressed_joints(deformed, {"UpperArm_L": ([0, 1], [2, 3])})
        head, tail = joints["UpperArm_L"]
        self.assertAlmostEqual(head[0], 0.23, places=5)
        self.assertAlmostEqual(head[2], 0.90, places=5)
        self.assertAlmostEqual(tail[0], 0.39, places=5)
        self.assertAlmostEqual(tail[2], 0.88, places=5)

        with self.assertRaises(ValueError):
            reg.compute_regressed_joints(basis, {"BadBone": ([0, 1], [0, 1])})


if __name__ == "__main__":
    unittest.main()
