# Upstream Modeling Taxonomy, Voxel Architecture & CC0 Base-Library Contract

Reference for `blender-upstream-foundry`. Covers first-principles archetype separation, Blender 5.3 native modeling leverage (OpenVDB SDF, LoopTools, Trim Sheet, 2D Cloth Sewing), voxel branch verdicts, and reusable/open-sourceable base-mesh contracts.

## 1. L0 Archetype & Deformation Taxonomy (Split by Physics, Never One-Size-Fits-All)

Assign every new asset to one of 5 orthogonal families at concept gate BEFORE sculpting or prompting:

| Family | Target Silhouettes | Mathematical Deformation | Minimal Sufficient Pipeline | Skinned? |
| :--- | :--- | :--- | :--- | :--- |
| **F1 Rigid Mechanical / Chitin** | Artillery, vehicles, steam mechs, clockwork golems, armored arachnids/beetles | Pure Node TRS hierarchy (zero Skin, zero matrix blending) | Mid-Poly + `WeightedNormal` + Trim Sheet or part-level AI rigid pieces -> pivot-aligned child nodes -> procedural spring/recoil or Node TRS clips | **No (0 skin)** |
| **F2 Architecture & Props** | Forts, plinths, barricades, stone tiles, desk props, destructibles | Static mesh + pre-fractured rigid chunks + lightweight Vertex Shader | Geometry Nodes procedural generator + Trim Sheet (1 sheet feeds 20-30 props); zero per-asset high-to-low bake | **No (0 skin)** |
| **F3 Humanoids (Dual-Track)** | Infantry, officers, knights, robed mages, bulky/slim variants | **Track A1**: Controlled CC0 base LBS + rigid sockets + physically decoupled cloth layer.<br>**Track A2**: Living miniature / rigid segmented puppet + 12 fps `STEP` cadence + VFX smear | Lock ONE track per project via worst-case A/B (`foundry/audit_gltf_rig.py`). Avoid mixing A1 and A2 aesthetics in the same unit roster | **A1: Controlled**<br>**A2: No (0 skin)** |
| **F4 Organic Quadrupeds / Beasts** | Warhorses, hounds, wolves, unarmored beasts | Dedicated quadruped skeleton (spine + 4-limb gait), never hacked from humanoid rig | 1-2 clean CC0/authored quadruped bases + rigid saddle/armor sockets; proportions tuned via Shape Keys / Wrap | **Dedicated minimal** |
| **F5 Soft / Flags / Ghosts / Fluids** | Banners, tentacles, spectral units, magical barriers | Vertex Shader displacement masked by 1 Vertex Color channel (`0`=anchor, `1`=max sway) | Static mesh + painted Vertex Color mask; zero bones | **No (0 skin)** |

### Shared vs. Strictly Unshared Infrastructure
- **Share across all F1-F5**: metric scale (`1 BU = 1 m`), origin locked at floor `Z = 0`, Blender forward **`-Y`** (glTF `export_yup=True` maps Blender `(X, Y, Z)` to glTF `(X, Z, -Y)`), standard socket naming (`Pedestal_Anchor`, `Weapon_Socket`, `sock_head`, `sock_cloak_root`), unified PBR/ORM material slots, runtime juice (hitstop, flash, ribbon trails), and automated glTF QA gates.
- **Never share**: cross-family skeleton topologies or cross-family weight-transfer scripts.

## 2. Four Stacking Mechanisms & Four Anti-Pattern Red Lines

When layering silhouettes onto a base mesh, separate the 4 mathematically distinct mechanisms:

1. **Mechanism I — Rigid Socket Parenting**: helmets, tall hats, pauldrons, cuirass plates, backpacks, weapons, shields. Single-bone rigid transform (`v' = M_bone * v`); triangle-soup topology is unaffected by joint deformation artifacts.
2. **Mechanism II — Fitted Surface Layer**: tight undershirts, trousers, boots, gloves whose thickness is much smaller than joint radius and locally one-to-one with the base mesh. Safe for barycentric weight projection (`Data Transfer`).
3. **Mechanism III — Decoupled Loose Garment Layer**: knee-length coats, capes, cloaks, robes, tabards. Must be a **physically separate manifold** from the legs/arms, driven only by dedicated skirt/cloak chain bones or Vertex Color shader.
4. **Mechanism IV — Parametric Shape + Joint Regressor**: height/bulk/shoulder variations authored via Shape Keys (`V(beta) = V0 + sum(beta_i * S_i)`) paired with joint pivot recomputation (`J(beta)`) and fresh Inverse Bind Matrices (`foundry/joint_regressor.py`). Non-uniform bone scaling alone embeds arm pivots inside thick torsos.

### Four Hard Anti-Pattern Red Lines
- **Red Line 1**: Never run `Data Transfer` weight copying onto a single-shell fused AI clothed sculpt; geodesic/Euclidean leakage welds coat hems to opposite legs.
- **Red Line 2**: Never permit knee-length coats, skirts, or cloaks to carry ANY non-zero weight on leg bones (`thigh/shin/calf/foot/upleg`). Enforce programmatically via `foundry/audit_gltf_rig.py --cloth-leg-zero`.
- **Red Line 3**: Never drive bulky heavy-armor silhouettes with an unadjusted skinny mannequin rig.
- **Red Line 4**: Never author deformations relying on Blender-only modifiers (`Preserve Volume` DQS, `MeshDeform` cage, live `Cloth` sim, or live `Surface Deform` stacked after `Armature`) expecting standard glTF 2.0 LBS runtimes to reproduce them; exporters either drop them or fall back to raw LBS collapse.

## 3. Voxel Methods: 5-Branch Technical Verdict

Voxel representations split into 5 distinct families with opposite engineering ROI:

| Branch | Representative Stack | Verdict | Role in This Architecture |
| :--- | :--- | :--- | :--- |
| **V1 · Sparse Native Voxel AI** | `TRELLIS.2` (O-Voxel, MIT), `Pixal3D` (MIT), `SparseFlex` | **Adopt (Primary AI Mesh Source)** | Sparse surface-band voxels bypass dense `N^3` memory blowup; O-Voxel represents open thin shells (capes/sheets), sharp bevels, and co-located PBR. Use for rigid props & static sculpts; always pass `gates/glb_probe.py` for stray pinholes. |
| **V2 · OpenVDB / Blender 5.3 Native SDF Blockout** | Blender 5.3 Geometry Nodes (`MeshToSDFGrid` -> `SDFGridBoolean` -> `SDFGridFillet` -> `GridToMesh`) + OpenVDB Volume Remesh | **Adopt (Primary CC0 Blockout Relay)** | Zero-topology digital clay: fuse primitives/curves into watertight (`water=True`), smoothly filleted blockouts without polygon-boolean debris (`foundry/openvdb_sdf_blockout.py`). Pure native CC0. Downstream feeds `QuadLoom`/retopo (organics) or `MANIFOLD` split + decimate (rigids). |
| **V3 · Discrete Voxel Blocks** | `MagicaVoxel`, `Goxel`, `Vengi`, GN + Greedy Meshing | **Project-Specific Only** | Keep for dedicated voxel-art games (typically 70-85% coplanar face reduction via greedy meshing, 1D palette LUTs); orthogonal to stylized miniature/engraving aesthetics. |
| **V4 · Dense Multi-View Differentiable SDF** | Legacy dense `256^3` + raw QEF Dual Contouring | **Frozen / Retired** | Fails on real assets (heavy face blowup, thousands of non-manifold edges/floating shards, and 6-view occlusion hull fusion). Do not revive for production. |
| **V5 · Geodesic Voxel Binding** | Commercial/plugin voxel-heat auto-skinners | **Superseded** | Cannot separate fused single-shell coats from legs; surpassed on cross-morphology rigging by learning-based `UniRig` (MIT) + physical part isolation. |

## 4. Blender 5.3 Native Modeling Leverage (Zero Paid Add-Ons)

Exploit Blender 5.3+ core capabilities before installing third-party plugins:
- **Core LoopTools**: `Relax edge loops`, `Curve edge loops`, and `Fit edge loops to annotation` are built into core Blender 5.3 for fast organic edge-flow cleanup.
- **Core OpenVDB / GN Grid Booleans**: `MeshToSDFGrid`, `SDFGridBoolean`, `SDFGridFillet`, and `GridToMesh` replace destructive polygon boolean stacks for watertight organic/armored blockouts.
- **Mid-Poly + Weighted Normals + Trim Sheet (Hard-Surface 5-10x Multiplier)**:
  1. Model clean mid-poly forms with 1-2 segment bevels (`Bevel Weight`) + `Triangulate` (index 0) + `WeightedNormal` modifier.
  2. Map UVs onto 1-2 reusable **Trim Sheets** (metal bands, rivets, wood grain, carved stone, neutral tintable plates) sized `<= 1024^2` (`ORM` + Tangent Normal).
  3. Skips per-asset high-poly sculpting and Cycles baking; mandatory MikkTSpace `TANGENT.w = -1` check via `gates/glb_probe.py --pbr` on mirrored UV islands.
- **2D Pattern Sewing (`Cloth -> Shape -> Sewing`) for Garments**:
  1. Author (or generate via `SwiftTailor`) flat uniform-quad 2D panels (`1.5-2.5 cm` quad spacing) connected by loose sewing edges around a collision-enabled base mesh (`foundry/cloth_sewing_garment.py`).
  2. Run 30-50 frames of native Blender Cloth Sewing simulation and apply/freeze into an independent garment mesh.
  3. Yields clean all-quad topology, distortion-free planar UVs, and topological separation from limbs.
- **Cycles & EEVEE 5.3 Upgrades**: improved slender/tiny triangle baking stability (helpful for decimated AI meshes), NVIDIA DLSS viewport denoising on RTX GPUs, core `Convert Rotation Modes` + World-Space Animation copy/paste, and EEVEE `Light Info` / `Light Evaluation` / `Shadow Raycast` nodes for stylized NPR look-dev.

## 5. Cross-Project & Open-Sourceable CC0 Base-Library Contract

Keep reusable base libraries cleanly decoupled from any single game repository:
1. **Zero Paid-Addon Lock-In**: Every `.blend` in the base library opens and drives sliders in vanilla Blender 5.3 using only native Geometry Nodes, Shape Keys, and Asset Browser tags.
2. **Engine-Neutral Geometry & Rig Hygiene**:
   - Scale `(1, 1, 1)`, rotation `(0, 0, 0)`, feet/base seated at `Z = 0`, facing **`-Y`**.
   - Clean symmetric quad loops at shoulders, elbows, hips, knees, and neck; single `0..1` UV quadrant with intentional hidden seams; optional Vertex Color mask channels (`R=skin/core`, `G=cloth_anchor`, `B=metal_trim`).
   - Body archetypes stored as Basis + standardized Shape Keys (`Body_Height`, `Body_Bulk`, `Shoulder_Width`, `Head_Scale`) accompanied by `foundry/joint_regressor.py` to relocate bone pivots on export.
   - Rigid articulated sub-parts apply **Rotation & Scale ONLY** — never `Apply Location` (preserves local joint pivots).
3. **Dual-Track Legal Isolation**: Store pure `CC0-1.0` base meshes (`Blender Studio Human Base Meshes`, verified `MPFB2` CC0 bases, `Mesh2Motion/mesh2motion-assets`, native GN generators, authored Trim Sheets) in an isolated library with a per-asset `license_manifest.json` (`gates/cc0_license_gate.py`). Keep AI-generated project assets and non-CC0 motion sources strictly outside the CC0 library.
