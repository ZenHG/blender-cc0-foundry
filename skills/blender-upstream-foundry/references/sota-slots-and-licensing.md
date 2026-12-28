# Pluggable 2026 SOTA Slots, 12 GB VRAM Boundaries & Licensing Gate

Reference for `blender-upstream-foundry`. Defines tool-agnostic external acceleration slots so the skill stays durable as AI 3D models evolve, paired with a strict commercial/CC0 licensing red-black list and quantitative A/B admission gates.

> **Verification Discipline**: Never adopt an external repo or paper by GitHub star count. Every candidate must clear (1) license compliance, (2) 12 GB VRAM local runtime test, and (3) identical worst-case QA gates (`gates/glb_probe.py --pbr`, `foundry/audit_gltf_rig.py`) before replacing an active slot. Unverified 12 GB footprints or unreleased codebases are explicitly marked `[verify locally]`.

## 1. Five Pluggable Upstream Acceleration Slots (2026-12 Snapshot)

Bind pipelines to **Slot I/O Contracts**, never permanently hardcode a single model version:

| Slot | I/O Contract & Hard Gate | Active 12 GB Candidates (License) | Secondary / Watchlist (Status) |
| :--- | :--- | :--- | :--- |
| **Slot A · Sparse Native 3D / PBR** | In: concept image(s) -> Out: watertight raw mesh (`open=0, nonman=0`) for **rigid parts / static sculpts only** | **`Pixal3D`** (SIGGRAPH 2026, MIT; Low-VRAM mode verified ~52s on 12 GB)<br>**`TRELLIS.2`** (4B O-Voxel, MIT; community FP8 ~4.1 GB `[verify locally]`) | **`Direct3D-S2`** (MIT; 512 needs `>=10 GB`, 1024 needs `~24 GB`, lower ROI on 12 GB) |
| **Slot B · Native Part-Split & Amodal Completion** | In: image or single-shell mesh -> Out: physically separated, closed-seam sub-manifolds (`water=True` per part, no hollow tears) | **`PartCrafter`** (NeurIPS 2025, MIT; official `>=8 GB VRAM`; cloak/thin-shell seam quality `[verify locally]`) | **`UniPart`** (`arXiv:2512.09435`, license/12 GB `[verify locally]`)<br>**`AmodalMate`** (`arXiv:2612.10420`, rigid mating pairs only, early research) |
| **Slot C · Topology-Aware Art Retopo** | In: high-poly / V2 SDF blockout -> Out: clean quad/low-poly topology (`<=60k` tris; concentric joint loops for hero organics) | **High-value CC0 / hero bases**: **`AidenZhao/QuadLoom`** (2026-12, MIT; Blender Agent Skill, 24 modeling tools + Critic loop, ~0 extra local VRAM)<br>**Static props**: Mid-Poly + `WeightedNormal` + Trim Sheet | **`DeepMesh`** (DPO autoregressive art mesh; 12 GB inference & commercial terms `[verify locally]`; lacks deformation joint loops) |
| **Slot D · AI 2D Garment Pattern & Sewing** | In: garment prompt/image -> Out: planar quad 2D panels + sewing edges -> Blender `Cloth Sewing` -> physically decoupled garment (`cloth-leg-zero`) | **`SwiftTailor`** (CVPR 2026, BSD-3-Clause-Clear; `PatternMaker` 2B VLM + `GarmentSewer`, native `GarmentCode/PyGarment`; Windows Warp deps `[verify locally]`) | **`Garment Particles`** (`arXiv:2605.26391`, representation research, no Blender pipeline yet) |
| **Slot E · Cross-Morphology Auto-Rig & Weight Polish** | In: separated clean mesh -> Out: glTF 2.0 LBS skin (`<=4` influences, `sum_err <= 2e-3`, `hard_max_stretch <= 1.65x`, zero cloth leg leakage) | **`UniRig`** (SIGGRAPH 2025, MIT; official `>=8 GB VRAM`; supports humanoids/quadrupeds/props; run post-audit on coats `[verify locally]`) | **`PIS`** (`arXiv:2612.10443`, 2026-12; optimizes weights only, zero skeleton/LBS runtime changes — watch for code release)<br>**`Puppeteer`** (NeurIPS 2025, Apache-2.0, VRAM `[verify locally]`)<br>**`SkinTokens / TokenRig`** (GRPO RL skinning, early) |

### Boundary on LLM / Code-to-3D & Blender MCP
- **Verified Warning (`TriCoder`, 2026-12)**: End-to-end VLMs writing raw 3D modeling code still struggle to generalize on unseen generators (most outputs memorized training programs).
- **Approved Scope for Code / MCP**:
  - **Use**: deterministic headless Blender Python compilers driven by declarative JSON blueprints (base ID, Shape Keys, Socket mounts, Trim Sheet slots), scene/stage layout scripts (`HoloCode` pattern for F2 environments), and constrained tool-calling loops (`AidenZhao/QuadLoom` 24-tool retopo).
  - **Avoid**: asking an LLM to blind-code complex organic characters via raw `bmesh` coordinates, or giving un-sandboxed live MCP servers (`Blender Lab MCP Server`, GPL-3.0) write access to production asset directories.

## 2. Licensing Red / Black List (Commercial Safety & CC0 Anti-Pollution)

Maintain strict physical separation between **Track 1 (Pure CC0 Open-Sourceable Base Library)** and **Track 2 (Commercial Project AI Pipeline)**.

### Green List — Approved for Commercial & Research Pipelines
- **Pure CC0 (Safe for Track 1 Open-Source Base Library)**:
  - `Blender Studio Human Base Meshes Bundle` (`CC0-1.0`)
  - `MPFB2` (MakeHuman 2) core CC0 base meshes (`CC0-1.0`; verify addon vs. CC0 base-asset license split; if Blender 5.3 plugin API breaks, export CC0 `.blend` via Blender 4.2 LTS and import into 5.3)
  - `Quaternius Universal Animation Library` (`CC0-1.0`)
  - `Mesh2Motion/mesh2motion-assets` (`CC0-1.0`, humanoid + quadruped animations)
  - Authored Geometry Nodes generators, OpenVDB SDF blockouts, 2D sewing templates, and Trim Sheets built from scratch
- **Permissive OSS (Safe for Track 2 Commercial Pipeline; isolate from pure CC0 library unless legal clearance confirmed)**:
  - `Pixal3D` (`MIT`, inspect upstream NOTICE)
  - `TRELLIS.2` (`MIT`)
  - `PartCrafter` (`MIT`)
  - `UniRig` (`MIT`)
  - `AidenZhao/QuadLoom` (`MIT` — distinct from `CloudyTabzy/QuadLoom` **GPL-3.0**)
  - `SwiftTailor` (`BSD-3-Clause-Clear`)
  - `Puppeteer` (`Apache-2.0`, verify root LICENSE before adoption)

### Red List — Banned from Commercial Delivery & CC0 Base Library
| Item | License / Risk | Required Action |
| :--- | :--- | :--- |
| **`MeshCoder`** | `CC-BY-NC-SA 4.0` (non-commercial + viral share-alike; also pinned to `bpy==4.0.0`) | **Hard ban** in both Track 1 & Track 2 |
| **`Hunyuan3D-2.1` / `Hunyuan3D-Part` (`P3-SAM`, `X-Part`)** | Non-OSS Tencent Community License **explicitly excluding EU, UK, and South Korea** | **Hard ban** in global commercial shipping & CC0 libraries |
| **`PartField`** | NVIDIA Non-Commercial license | **Hard ban** in commercial/CC0 pipelines |
| **Adobe Mixamo meshes / animations** | Terms prohibit redistributing raw assets in standalone open-source packs | Never commit raw Mixamo meshes/FBX into Track 1 CC0 repos |
| **`StableGen` non-commercial sub-models** | Plugin is GPL-3.0, but bundled `Qwen Image 2.1` / `Bria FIBO 2.0` sub-models carry NC terms | Audit model card before enabling any sub-backend |

### Blender GPLv3 Clarification
- Blender's GPLv3 covers Blender and distributed `bpy` Python scripts, **NOT** the `.blend` files, meshes, rigs, or textures you create.
- For open-source releases, separate directories and declare dual licensing: `gates/`/`skills/`/`recipes/` under `MIT`, `foundry/` (`import bpy`) under `GPL-3.0`, and generated assets under `CC0-1.0` (verified with `gates/cc0_license_gate.py`).

## 3. Slot A/B Admission Protocol (12 GB Local Gate)

Before upgrading or replacing any slot in production, run a **single worst-case sample** (e.g., knee-length coat + asymmetric cloak + tall hat + held weapon, NEVER a bald tight-suit mannequin) through this 4-step gate:

1. **Isolation Check**: Run experimental weights in an isolated virtual environment; never modify read-only external ComfyUI installations or production asset folders.
2. **VRAM & Throughput Log**: Measure actual peak VRAM (must fit `<= 11.5 GB` with headroom on RTX 5070) and net end-to-end wall time including manual cleanup.
3. **Unified Quantitative Gates**:
   - Uncompressed binary check: `python gates/glb_probe.py <out.glb> --pbr --json --require-pass`
   - Deformation & isolation audit: `blender -b -X -Y --python-exit-code 1 -P foundry/audit_gltf_rig.py -- <out.glb> --cloth-leg-zero --require-pass` (or `--allow-node-only` for Track A2 / F1)
   - Track-1 CC0 purity (when applicable): `python gates/cc0_license_gate.py check-manifest --manifest ./out/license_manifest.json --require-pass`
4. **2-Round Stop-Loss**: If a candidate fails quantitative gates or visual parity across 2 consecutive tuning rounds, stop immediately, log root cause, and reject slot admission.
