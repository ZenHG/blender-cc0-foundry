---
name: blender-upstream-foundry
description: >-
  Cross-project upstream Blender 5.3+ modeling architecture: F1-F5 archetype
  taxonomy, OpenVDB SDF blockouts, Mid-Poly + WeightedNormal + Trim Sheet
  hard-surface, 2D Cloth Sewing garments, pluggable 12GB SOTA slots (Pixal3D,
  TRELLIS.2, PartCrafter, QuadLoom, SwiftTailor, UniRig), tool-to-AI MCP/skill
  & 4-group DS4.1/Skydive routing, and CC0 base-library gates. Use when
  designing new 3D models, reusable/open-source base meshes, or evaluating 3D
  AI modeling tools. Don't use for downstream PBR baking/look-dev tweaks or
  ComfyUI workflow execution.
---

# Upstream Blender 5.3+ Modeling & Asset Foundry

> **Scope Split**: This skill governs **upstream modeling, topology, reusable CC0 base libraries, and pluggable 3D AI acceleration** across projects (Three.js, Godot, Unity, Unreal). Downstream PBR baking, engine-specific tinting, and runtime rendering remain in downstream project skills.

## 1. L0 First-Principles Routing (Classify Before Modeling)

Never force one modeling or rigging method across incompatible silhouettes. Assign every asset at concept gate:

| Family | Examples | Authoring Route | Skin? |
| :--- | :--- | :--- | :--- |
| **F1 Rigid Mechanical / Chitin** | Artillery, vehicles, mechs, armored beasts | Mid-Poly + `WeightedNormal` + Trim Sheet, or part-level AI rigid pieces on pivot nodes | **0 skin** |
| **F2 Architecture & Props** | Forts, tiles, barricades, desk props | Blender 5.3 Geometry Nodes generator + reusable Trim Sheet (`<= 1K` ORM + Normal) | **0 skin** |
| **F3 Humanoids (Dual-Track)** | Infantry, officers, robed units | **Track A1** (CC0 base + rigid sockets + decoupled cloth) OR **Track A2** (rigid puppet + 12 fps `STEP`). Lock one per project via A/B | A1: Controlled<br>A2: **0 skin** |
| **F4 Quadrupeds / Beasts** | Horses, hounds, unarmored beasts | Dedicated clean quadruped base + rigid saddle/armor sockets (never hacked from humanoid rig) | Minimal |
| **F5 Soft / Flags / Spectral** | Banners, tentacles, ghosts | Static mesh + 1-channel Vertex Color sway mask in Vertex Shader | **0 skin** |

Deep taxonomy, 4 stacking mechanisms, voxel verdicts, and CC0 library spec: `references/modeling-taxonomy-and-voxel.md`.

## 2. Four Core Upstream Leverage Workflows (Blender 5.3 Native)

1. **V2 OpenVDB SDF Blockout (Pure CC0 Digital Clay)**: Build coarse silhouettes with primitives/curves -> Geometry Nodes `MeshToSDFGrid` / `SDFGridBoolean` / `SDFGridFillet` / `GridToMesh` -> watertight (`water=True`) filleted blockout with zero polygon-boolean shards (`foundry/openvdb_sdf_blockout.py`). Retire legacy dense multi-view SDF scripts.
2. **Mid-Poly + Weighted Normals + Trim Sheet (Hard-Surface 5-10x)**: 1-2 segment bevels (`Bevel Weight`) + `Triangulate` (index 0) + `WeightedNormal` + shared 1K Trim Sheets (procedural NumPy default in `foundry/midpoly_trimsheet_prop.py`, or Material Maker bridge). Skips high-poly sculpt and per-asset baking; enforce MikkTSpace `TANGENT.w = -1` on mirrored UVs.
3. **2D Pattern Cloth Sewing (Decoupled Garments)**: Author or generate (`SwiftTailor`) uniform-quad 2D panels (`1.5-2.5 cm` spacing) -> Blender `Cloth -> Shape -> Sewing` over collision base -> freeze into an independent all-quad, planar-UV garment mesh physically separated from limbs (`foundry/cloth_sewing_garment.py`).
4. **Parametric CC0 Base Mesh Library**: Anchor reusable/open-source characters on `Blender Studio Human Base Meshes` or `MPFB2` CC0 bases (plus `Mesh2Motion/mesh2motion-assets` CC0 humanoid/quadruped motions) with standardized Shape Keys (`Body_Height`, `Body_Bulk`, `Shoulder_Width`, `Head_Scale`) + joint-regressor pivot recomputation (`foundry/joint_regressor.py`). Zero paid add-ons.

## 3. Pluggable 12 GB SOTA Slots, 4-Group Routing & Licensing Firewall

Treat external AI 3D models as replaceable I/O slots behind identical QA gates (`references/sota-slots-and-licensing.md`), and pair every installed tool with an AI-operable CLI/MCP/Skill or explicit 4-group delegation (`references/tool-ai-operability.md`):

- **Slot A (Sparse Native 3D / PBR — rigid parts & sculpts only)**: `Pixal3D` (MIT, 12 GB verified) / `TRELLIS.2` O-Voxel FP8 (MIT, verify 12 GB locally).
- **Slot B (Native Part-Split & Seal)**: `PartCrafter` (MIT, `>= 8 GB`, verify cloak seams locally).
- **Slot C (Topology-Aware Retopo)**: `AidenZhao/QuadLoom` (MIT Blender Agent Skill; do not confuse with `CloudyTabzy/QuadLoom` GPL-3.0); Trim Sheet Mid-Poly for static props.
- **Slot D (AI 2D Garment Patterns)**: `SwiftTailor` (BSD-3-Clause-Clear) -> Blender Cloth Sewing.
- **Slot E (Cross-Morphology Auto-Rig)**: `UniRig` (MIT, `>= 8 GB`; MCP refs `Octonove/octorig-studio`, `MacWulf/3dmodelingstack`), watching `PIS` (LBS-compatible weight polish).
- **Minimal AI-Ready Bridge Stack (Group A · Tier A1)**: Headless `blender` scripts (optional live typed MCP: `HoldMyBeer-gg/blenderwright`, MIT, raw Python off by default), Material Maker headless MCP (`Poogni/matforge-mcp` or `dcc-mcp/dcc-mcp-material-maker`, both MIT), and CC0 asset finder (`Rare-Works/game-assets`, MIT). Keep GUI-first add-ons (`Node Wrangler`, `Mio3 UV`, `EdgeFlow`, `Bool Tool`, `ND`) for human polish; avoid asking LLMs to blind-code complex organic `bmesh` coordinates.
- **Explicit `DeepSeek-V4.1-Flash` API + Skydive Split (Group B · Cloud BYOK, 0 GB Local VRAM)**: Route **only** explicitly declared tasks via `[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` (non-API desktop tools like `AccuRIG` or authenticated portals like Mixamo, isolated via prebuilt `simplexai-labs/linger-skydive` MIT standalone [Win/macOS, 4K ROI + background Playwright SSRF guard + `norm1000`], `DeskDive` [Win/Linux/macOS], `divemakeup` [read-only Tutor], or `FlashCUA` + `App Sandbox`, writing solely to `./out/`), `[DELEGATE -> DS4.1 + Skydive · Guide/Tutor Read-Only]` (Tier A3 UI pointers), and `[DELEGATE -> DS4.1 API · Vision Critic]` (multi-view render pre-screening). **Never** use GUI agents to model/sculpt/skin in Blender, never adopt the non-MIT `linger` desktop host license, and never run 552B DS 4.1 via local SSD streaming on 12 GB VRAM + 32 GB RAM.

### Strict Legal & Red-Line Isolation
- **Track 1 (Pure CC0 Open-Source Library)** vs **Track 2 (Commercial AI Pipeline)**: Keep physically separate with per-asset `license_manifest.json` audited via `gates/cc0_license_gate.py`. Blender outputs (`.blend`/meshes/textures) are not GPL-infected; isolate `bpy` scripts (`foundry/`) from MIT tools (`gates/`) and CC0 asset bundles. Treat GitHub `NOASSERTION` licenses as unverified until raw `LICENSE` inspection.
- **Hard Ban (Commercial & CC0)**: `MeshCoder` (`CC-BY-NC-SA 4.0`), `Hunyuan3D-2.1` / `Hunyuan3D-Part` (regional-exclusion community license: excludes EU/UK/KR), `PartField` (NVIDIA NC), raw Adobe Mixamo redistribution in open-source packs, and copying GPL-3.0 code (`ComfyUI-Code2Video`, `sculta`, `CloudyTabzy/QuadLoom`) into MIT/commercial or CC0 libraries.

## 4. Non-Negotiable Anti-Patterns & Admission Gates

- **4 Hard Bans**: (1) `Data Transfer` onto fused single-shell AI coats; (2) any leg-bone weight on skirts/cloaks (`--cloth-leg-zero`); (3) driving bulky silhouettes with skinny mannequin pivots; (4) exporting Blender-only modifiers (`Preserve Volume` DQS, `MeshDeform`, live `Cloth`, or stacked live `Surface Deform` after `Armature`) expecting glTF 2.0 LBS parity.
- **Coordinate, Collection & Pivot Contract**: Blender `+Z` up / **`-Y` forward** (`export_yup=True` -> glTF/Three.js `(X, Z, -Y)`), feet/base at `Z = 0`, unit scale `(1, 1, 1)`. Exclude `REF`/`HIGH`/`RIG_CTRL` from export, ban `.001` shipped suffixes, and on articulated rigid sub-parts apply **Rotation & Scale ONLY** (never `Apply Location`).
- **World-Registered Silhouette & Game-Asset QA (Group D · Deterministic)**: Pair binary/rig gates (`gates/glb_probe.py --pbr --require-pass`, `foundry/audit_gltf_rig.py --require-pass` with `hard_max_stretch <= 1.65x`, `loop_seam <= 1.0 mm`, `cloth-leg-zero` or `--allow-node-only`, `gates/enforce_stepped_gltf.mjs`) with world-registered silhouette IoU, gameplay-pixel-height strips, texel-density `min/max/spread`, 3-mode LODs, and zero-sample fail checks (`references/qa-gates-and-ecosystem.md`). Apply **2-round stop-loss** on persistent failures.
- **Headless Safety**: Always run Blender with `-b -X -Y --python-exit-code 1` and stage outputs strictly under gitignored `./out/` (never mutate production asset directories or read-only external tool installs).
