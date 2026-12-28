# Licensing Architecture & Three-Track Isolation

This repository cleanly separates **three distinct license domains** so commercial games, MIT tooling, and pure-`CC0-1.0` asset libraries do not cross-contaminate.

## 1. Track Allocation

| Scope | License | Notes |
| :--- | :--- | :--- |
| `gates/**`, `skills/**`, `recipes/**`, `tests/**`, `package.json`, `README.md`, `LICENSING.md` | **MIT** (`LICENSE-MIT`) | Zero `import bpy` dependencies. Safe to embed in MIT or commercial toolchains. |
| `foundry/**` (`_bpyx.py`, `openvdb_sdf_blockout.py`, `midpoly_trimsheet_prop.py`, `cloth_sewing_garment.py`, `joint_regressor.py`, `audit_gltf_rig.py`) | **GNU GPL-3.0-only** | Scripts invoke Blender's `bpy` Python API directly. **Before switching this repository from private to public**, add the verbatim GNU GPL-3.0 license text as `LICENSE-GPL-3.0` from `https://www.gnu.org/licenses/gpl-3.0.txt`. |
| Generated asset outputs (`.blend`, `.glb`, `.png`, `.webp`) | **CC0-1.0** (author-owned) | Per Blender's official FAQ, files created with Blender are **not** derivative works of Blender and are **not** covered by GPLv3. Verify Track-1 bundles with `gates/cc0_license_gate.py`. |

## 2. Hard Exclusions (Commercial & Pure-CC0 Libraries)

Do **not** commit assets, weights, or copied code from:

- `MeshCoder` (`CC-BY-NC-SA 4.0` — non-commercial + viral share-alike)
- `Hunyuan3D-2.1` / `Hunyuan3D-Part` (community license excluding EU, UK, and South Korea)
- `PartField` (NVIDIA Non-Commercial license)
- Raw Adobe Mixamo meshes/FBX (terms prohibit standalone open-source redistribution)
- `GPL-3.0` external repositories copied into `gates/**` or `skills/**` (e.g., `ComfyUI-Code2Video`, `CloudyTabzy/QuadLoom`, `wrong-nebula/sculta`)
- Any GitHub repository reporting `NOASSERTION` until its raw `LICENSE` file has been read and approved in full

## 3. External Prebuilt Tools

Guides under `recipes/` reference upstream projects (such as `simplexai-labs/linger-skydive` MIT standalone releases, `lymvista/DeskDive`, `Poogni/matforge-mcp`, and `Mesh2Motion/mesh2motion-assets`) by link and configuration contract only — **zero upstream binaries or source files are vendored in this repository**.
