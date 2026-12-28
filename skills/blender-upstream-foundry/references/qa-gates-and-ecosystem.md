# Visual Silhouette Gates, Game-Asset QA & External Ecosystem Audit

Reference for `blender-upstream-foundry`. Distills verified high-leverage engineering mechanisms from external Blender 5.x game-asset ecosystems (audited at source level, zero bulk prompt bloat, strict GPL/license isolation).

## 1. World-Registered Silhouette & Gameplay-Size Visual Gates

Do not rely solely on bounding-box-normalized image overlays or subjective eyeballing during blockout and form review:

- **World-Registered Silhouette Gate (No BBox Re-Centering)**: Render with an orthographic camera locked to the exact world-space window of the reference matte (never re-center or re-scale the render). A model that is 3 cm too short or shifted 2 cm off-axis immediately loses IoU instead of being hidden by normalization.
  - Measure pixel-for-pixel **IoU**, `ref_only_pct`, `render_only_pct`, and **10 horizontal band-width deltas** (top-to-bottom as a fraction of subject height).
  - Target phase tolerances: **Blockout** `IoU >= 0.85`, band-width delta `<= 0.05`, proportions `<= 5%`; **Forms** `IoU >= 0.90`, band-width delta `<= 0.03`, proportions `<= 2%`.
- **Gameplay-Size Strip & Value Readability**: Include a true gameplay-pixel-height crop (e.g., `64-128 px` subject height) and greyscale render under a moving key light in every review sheet before committing to micro-detail sculpting or baking.
- **Zero-Sample False-Pass Guard**: In automated ray/clearance or penetration checks (e.g., garment-to-body or weapon-to-head), a test that evaluates `0` covered vertices must be treated as **inconclusive / FAIL**, never a silent `0 overlaps` pass.

## 2. Master `.blend` Collection Contract, LODs & Cross-Engine Preflight

Keep source-of-truth `.blend` files strictly separated from delivery exports:

- **Collection Firewall**: Partition working assets into explicit collections (`REF`, `HIGH`, `LOW`, `RIG_CTRL`, `RIG_DEF`, `COLLISION`, `SOCKETS`, `EXPORT`). `REF`, `HIGH`, and `RIG_CTRL` are strictly excluded from export.
- **No `.001` Ship Suffixes & Strict Scope Export**: Reject Blender auto-duplicate `.001` suffixes on shipped meshes, bones, and materials (prevents silent bypass of shader/tint slot matchers). In automated exporters, refuse `use_selection=False` overrides whenever an explicit object/collection scope is requested, and use explicit `resolve_object(name, expected_type)` helpers so missing or wrong-type targets fail with named remedies instead of raw `KeyError`/`AttributeError`.
- **Three-Mode LOD Generation**:
  - **Organic / scans**: `Decimate (COLLAPSE)` with geometric ratios (`1.0 / 0.5 / 0.25 / 0.125`), preserving UV seams and silhouettes.
  - **Hard-surface / CAD / Boolean**: `Decimate (PLANAR)` dissolving coplanar faces by angle (`5 / 10 / 20 deg`) while preserving seams, sharp edges, material boundaries, and UV borders.
  - **Subdivided grid meshes**: `Decimate (UNSUBDIV)` undoing subdivision levels cleanly.
- **Texel Density & Dual-UV Hygiene**:
  - Compute texel density as `tex_res * sqrt(uv_area / phys_area_m2)` and inspect **`island_min`, `island_max`, and `spread`** (a healthy mean can conceal collapsed micro-islands).
  - Keep `UVMap` (allowing intentional mirrored/stacked trim shells) separate from a unique non-overlapping `UVMap_Lightmap` when targeting baked-lighting engines.
  - **Blender 5.x UV Gotcha**: UV selection state is shared across UV maps in Blender 5.x — explicitly verify the active UV layer and face selection before invoking Edit Mode UV operators.
- **Cross-Engine Collision & Multires Caveats**:
  - **Collision Preflight**: Verify `COL_` / `UCX_` naming, evaluated geometry, closedness, outward winding, convexity, and primitive limits before shipping to Godot / Unreal / Unity.
  - **Multires Cage Baking**: Force Multires viewport/export level to `0` before baking maps to the low cage, keep level `0` through export, then restore temporary scene settings.
  - **Clothing Morph Double-Deform Trap**: When transferring body Shape Keys to clothing via `Surface Deform` at rest, bake/transfer into clothing Shape Keys and remove or disable the live modifier — leaving a live `Surface Deform` stacked after `Armature` causes double deformation. When using an inverted `Mask` modifier (`Hidden_` group) to hide covered inner skin, keep one boundary ring at cuffs/collars and verify engine export behavior first.
  - **Legacy Specular/Glossiness Inputs**: When ingesting third-party assets with Specular/Glossiness textures, convert to glTF Metallic/Roughness (`G=Roughness, B=Metallic` + `R=AO` ORM) offline before PBR wiring.

## 3. Deterministic Pre-Render Gate Loop & External Repo Audit Ledger (2026-12)

Follow a strict **static check -> quantitative collision/motion audit -> keyframe visual sample -> final render** loop before committing GPU render time (and in live MCP sessions, always address Blender objects by stable `bpy.data` names because Python locals reset between calls).

| External Repo (Audited) | License | Verdict | Absorbed Mechanisms / Rejection Rationale |
| :--- | :--- | :--- | :--- |
| `majidmanzarpour/blender-game-skills` (`blender-image-to-3d`) | MIT | **Selective Absorb (Docs/QA)** | World-registered silhouette IoU + 10-band width gate, gameplay-px review strip, strict Master `.blend` collection firewall, `.001` ship ban, clean roundtrip manifest contract. |
| `EL4CTEO/blender-skills` (v2.1.3) | MIT | **Selective Absorb (Docs/QA)** | `foundry/_bpyx.py` adopts core context guards; added `resolve_object` fail-fast, `use_selection=False` guard, Blender 5.x shared UV selection gotcha, texel-density `min/max/spread`, 3-mode LODs, zero-sample fail guard, and `Surface Deform` double-deform trap. Rejected bulk import of 28 skills to protect context budget. |
| `RobLe3/cc-blender-skill` (v1.4.0) | MIT | **Micro-Absorb Only** | Multires Level-0 cage export, static collision preflight checklist, and live-MCP `bpy.data` stable-name rule. Rejected `wireframe_analyzer.py` (author-noted limit to simple line-art) and 30 live-MCP prompt skills. |
| `arjun988/blender-skills` (v2.2.0) | MIT | **Reject Bulk Import** | 95 prompt-centric live-MCP style/mood skills with no executable Blender geometry/QA scripts; high context bloat and overlap with headless foundry gates. |
| `jtydhr88/ComfyUI-Code2Video` (v1.0.1) | **GPL-3.0-only** | **Clean-Room Architecture Ref Only (Zero Code Copy)** | ComfyUI motion-graphics + 3D film pack (`pygfx` / headless Chrome / Blender Cycles path tracing + `3D Passes` depth/normal/ID/AO/shadow). Useful in a separate isolated sandbox for local promo trailers or 3D-pass-conditioned video generation; **never copy GPL-3.0 code** into MIT/commercial runtimes or pure-CC0 asset bundles, and never install into read-only external ComfyUI directories. |
