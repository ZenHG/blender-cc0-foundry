# Tool x AI-Operability Pairing Matrix, 4-Group Routing & Verified MCP / Skill Stack

Reference for `blender-upstream-foundry`. Solves the **"tool installed, AI still cannot operate it"** gap by pairing every screened Blender 5.3+ / procedural-material / rigging tool with its verified MCP server, headless CLI, Agent Skill, or Skydive-class desktop runner, and defines an explicit **4-Group Execution Routing** split for DeepSeek-V4.1-Flash API + 12 GB VRAM workstations (audited at GitHub metadata, license, structure, and commit level as of 2026-12-28).

> **Verification Discipline**: Repo `stars` never substitute for license inspection or local testing. Items marked `[verify locally]` have not been executed on Windows + Blender 5.3 + RTX 5070 (12 GB VRAM). Repos whose GitHub SPDX field returned `NOASSERTION` require opening their raw `LICENSE` file before commercial or open-source adoption.

## 1. Three AI-Operability Tiers

- **Tier A1 (AI-Native · Headless CLI / Typed MCP / Structured Skill)**: Expose directly to coding agents with deterministic validation and low token overhead.
- **Tier A2 (Scriptable Python API · Wrapper Required)**: No mature standalone MCP/Skill yet; wrap key actions in a small headless `bpy` script or invoke through a typed MCP.
- **Tier A3 (GUI-First · Human Polish or Skydive Complement)**: Keep enabled for human LookDev/topology tweaking; give coding agents an orthogonal headless substitute, and route non-API external GUIs or read-only UI pointers to a Skydive-class agent backed by cloud vision API.

## 2. Recommended Minimal AI-Ready Stack (Avoid Tool Bloat)

Start with at most **one** bridge per role, and keep final export/baking/QA on deterministic headless scripts:

1. **Blender Live Control (Optional, Typed & Safe)** -> `HoldMyBeer-gg/blenderwright` (`MIT`, v3.1.1+, 2026-11-23): signed local socket, **raw Python OFF by default**, hundreds of typed tools `[verify locally on Blender 5.3]`.
2. **Material Maker Trim Sheet / PBR Engine (Headless)** -> `Poogni/matforge-mcp` (`MIT`, 2026-12-21) OR `dcc-mcp/dcc-mcp-material-maker` (`MIT`, 2026-12-26).
3. **CC0 Asset & Quadruped/Humanoid Motion Finder** -> `Rare-Works/game-assets` (`MIT`, v0.86.0, 2026-12-28), paired directly with `Mesh2Motion/mesh2motion-assets` (`CC0-1.0`, 2026-11-30).
4. **Hero Organic Quad Retopology Skill** -> `AidenZhao/QuadLoom` (`MIT`, v0.1.0, `arXiv:2612.09587`, 2026-12-08). **Naming collision warning**: do NOT install `CloudyTabzy/QuadLoom` (`GPL-3.0`, Rust remesher) by mistake.
5. **Auto-Rig / Cross-Morphology Pipeline References** -> `Octonove/octorig-studio` (`MIT`, 2026-12-27) and `MacWulf/3dmodelingstack` (`MIT`, Stack3D 0.11.0 beta, 2026-12-26) `[verify locally]`.

## 3. Tool x AI-Skill / MCP / CLI Pairing Matrix

| Upstream Tool | Tier | AI Control Surface (Skill / MCP / CLI) | License & Audit Status | Operational Verdict & Caveats |
| :--- | :---: | :--- | :--- | :--- |
| **Material Maker** (Trim Sheet / procedural PBR) | **A1** | **`Poogni/matforge-mcp`** (no-UI bridge: `build_graph`, `harvest_templates`, `render_showcase` seam check, `render_node` flat-output warning)<br>**`dcc-mcp/dcc-mcp-material-maker`** (`.ptex` validation + native CLI export)<br>Secondary: `Tigertycoon/material-maker-mcp` | All three **MIT** (2026-12 active)<br>Caution: `SS-360/materialpilot` is **`NOASSERTION`** | **Top Pick for Trim Sheets**: export PNG/ORM sets to Blender (`.ptex` is source graph, not Blender-importable) `[verify locally]`. |
| **Blender 5.3 Core** (glTF / GN / OpenVDB / Cycles) | **A1** | Headless `blender -b -X -Y --python-exit-code 1 -P <script>` + `foundry/*`; optional live **`HoldMyBeer-gg/blenderwright`** | `blenderwright`: **MIT**<br>`ahujasid/mcp-for-blender`: **GPL-3.0**<br>`mifsopo1/MifBlender`: **`NOASSERTION`** | **Primary Execution Backbone**: use headless scripts for repeatable builds/QA; prefer `blenderwright` if live viewport assist is needed `[verify locally on 5.3]`. |
| **CC0 Models & Animations** | **A1** | **`Rare-Works/game-assets`** MCP + **`Mesh2Motion/mesh2motion-assets`** | `game-assets`: **MIT**<br>`mesh2motion-assets`: **CC0-1.0** (`mesh2motion-app`: `NOASSERTION`) | Adds verified CC0 humanoid & quadruped animations without Adobe Mixamo redistribution restrictions. |
| **QuadLoom** (Hero organic quad retopo) | **A1** | **`AidenZhao/QuadLoom`** Agent Skill (`skills/quadloom/{SKILL.md, roles/, scripts/}`) | **MIT** (distinct from `CloudyTabzy/QuadLoom` **GPL-3.0**) | Reserve for high-value CC0 / hero bases; too slow for disposable static props. |
| **UniRig + TRELLIS.2** (Auto-rig & AI rigid parts) | **A1/A2** | **`Octonove/octorig-studio`** (`octorig rig` MCP, seam-crack fix)<br>**`MacWulf/3dmodelingstack`** (local MCP: TRELLIS.2 -> Blender -> UniRig -> Godot)<br>Watch: `drjzlyan/blender-skill` | All three **MIT** | Compare against target runtime clip/bone contract and strict `1.65x` stretch + `cloth-leg-zero` gates `[verify Windows & 12 GB VRAM locally]`. |
| **Rigify** (Custom CC0 / quadruped rig) | **A2** | Built-in `bpy` metarig scripts + watch **`choisam4u-creator/bonewright`** (0-token deterministic Rigify rig, CI `ruff`/`CodeQL`/pytest, v0.3.1) | `bonewright`: **`NOASSERTION`** (inspect raw `LICENSE` first) | Audit raw `LICENSE` and Blender 5.3 compatibility before adopting `[verify locally]`. |
| **MPFB2** (Parametric CC0 humanoid) | **A2** | Python-scriptable addon API; workflow ref: **`0xAkashic/zack-d-films-skill`** (`MIT`); head-fit MCP `VGCLUB/facefit-mpfb` (**GPL-3.0**, isolate) | `makehumancommunity/mpfb2`: GitHub **`NOASSERTION`** (check addon vs CC0 base split) | Core Track-1 base source; fallback is exporting CC0 `.blend` from Blender 4.2 LTS into 5.3 `[verify locally]`. |
| **Bool Tool** (Quick GUI booleans) | **A3** | **AI substitute**: headless `BOOLEAN solver='MANIFOLD'` or GN `Grid Topology Boolean` (OpenVDB SDF) | Extensions market (free) | Human blocking only; AI uses headless `MANIFOLD` or SDF nodes. |
| **LoopTools / EdgeFlow** (Edge-loop cleanup) | **A3** | **AI substitute**: Blender 5.3 core `Relax / Curve / Fit Edge Loops` or `AidenZhao/QuadLoom` | `EdgeFlow`: **GPL-3.0** (last push 2025-05-11) | Verify `EdgeFlow` against Blender 5.3 `PropertyGroup.name` read-only change `[verify locally]`. |
| **ND / Hard-Surface Toolkit** | **A3** | **AI substitute**: parametric GN primitives (`Dangry98/ND-Primitives`) & headless `Bevel + WeightedNormal` | `hugemenace/nd`: **`NOASSERTION`** | Do not bake third-party addon custom properties into Track-1 CC0 `.blend` files. |
| **Node Wrangler / Mio3 UV / fSpy** | **A3** | **AI substitute**: downstream PBR/ORM shader builders, procedural Trim UV projection (`foundry/midpoly_trimsheet_prop.py`), scripted ortho cameras | Free / GPL (GUI-focused) | Human productivity tools; use read-only Tutor annotation only. |

## 4. High-Leverage 4-Group Execution Routing (Explicit `DeepSeek-V4.1-Flash` API + Skydive Split)

Use benchmark evidence (`https://realtimeagents.org/skydive-index/` & `RealtimeAgents/awesome-skydive-agents`, `CC0-1.0`) instead of star counts:
- On `Realtime-Bench 1.5`, `Pranjal2041/FlashCUA` + `DeepSeek-V4.1-Flash-1214` scored `46.7% Pass@1` at `0.94 s/step` (vs `11.1%` for 45.7k-star `Freefall`).
- On `simplexai-labs/linger-skydive`'s 4-suite 691-item harness (`pnpm bench`, identical `Qwen4-35B-A3B` `UD-Q4_K_XL` endpoint), `Linger Skydive v0.3.1` scored **66.5% (`OSWorld-G Full-564`, Refusal 75.9%) / 32.0% (`ScreenSpot-Pro 4K`) / 88.2% (`SkydiveCapBench v0.1`) / 259.2 (`Skydive-Arena 13`)** vs `Freefall`'s **16.5% / 1.0% / 23.5% / 0.0** (author-run benchmark; independent Windows verification `[verify locally]`).

### Hardware Invariant for `DeepSeek-V4.1-Flash`
- `DeepSeek-V4.1-Flash` (`MIT`, native vision, 1M context) totals `552B` MoE + `196B` Engram (`~510 GB` original weights; `122-140 GB` RAM even at 1-bit GGUF).
- **Never** run it via NVMe SSD streaming on a `12 GB VRAM + 32 GB RAM` workstation. **Always invoke via cloud BYOK API (0 GB local VRAM)**; reserve local `7B-9B` VLMs strictly for offline/private fallback run **serially** with 3D GPU jobs.

### Verified Skydive Runner Selection & Five Absorbed Engineering Patterns

| Runner (License) | OS Coverage | Best Role in Group B | Caveat / Isolation Rule |
| :--- | :--- | :--- | :--- |
| **`simplexai-labs/linger-skydive`** (`MIT` standalone; consume **prebuilt releases + `SHA256SUMS.txt`**; host desktop app `linger` is non-MIT) | **Windows** (Rust `skydive-helper` + Named Pipes + `WDA_EXCLUDEFROMCAPTURE` HUD) & **macOS** (Swift); no Linux native helper | **Windows High-Precision Grounding & Background Browser Runner** (`mcp` + `norm1000` BYOK) | Do not adopt non-MIT `linger` desktop host license; custom 3D viewports still break GUI clickers `[verify locally]`. |
| **`lymvista/DeskDive`** (`Apache-2.0`) | **Win / Linux / macOS** (Rust `~15-19 MiB`) | **Cross-OS Daily Runner & Coding-Agent MCP** (`run`/`plan`/`guide`, `blocked_apps`/`only_apps`) | Prefer on Linux or for zero-compile single-binary footprint `[verify locally]`. |
| **`web-casa/divemakeup`** (`Apache-2.0`) | **Win / Linux / macOS** (Go `~30 MB`) | **Read-Only Tutor Annotations & Audit Logs** (MCP 2.0) | Strong default for B3 screen pointers with replayable audit trail `[verify locally]`. |
| **`Pranjal2041/FlashCUA`** (`Apache-2.0`) | Linux-first (Windows `[verify locally]`) | **Latency Benchmark Reference** (`deepseek/` profile, `0.94 s/step`) | Validate Windows actuation parity before replacing `DeskDive` / `linger-skydive`. |
| **`jamesstringer90/appsandbox`** (`MIT`) | Win 11 Home / macOS (GPU-PV DX12/Vulkan/DLSS) | **Write-Task VM Isolation** | Encloses B1/B2 write actions away from host cursor and read-only dirs. |

**Five Engineering Patterns Absorbed (`linger-skydive` Source Audit)**:
1. **Gated 2-Stage 4K ROI Grounding**: Fire Stage-2 1:1 crop refinement ONLY when downscale ratio `> 1.15x` (or edge `> 2560 px`), no high-confidence AX/UIA hit exists, non-motion turn, AND single-target click goal with no prior task actions or active plan.
2. **Background Playwright Pool + Strict SSRF / DNS Rebinding Guard**: Keep web portals in headless isolated contexts blocking private/loopback IPv4/IPv6 (`localhost.`, `::ffff:`, `64:ff9b:`, `2002:`, `169.254.169.254`) and post-DNS private rebinding.
3. **Progress-Aware Stall & Near-Point Jitter Guard**: Track post-action frame luma delta (`< 0.001` = no visual progress); trigger reflection after 3 consecutive no-progress clicks within `<= 12` `norm1000` radius or 4 zero-progress GUI steps.
4. **Unified `norm1000` BYOK Coordinates + 3-Sample Sanity Gate**: Normalize cloud VLM coordinates to `[0..1000]` with 1-shot calibration and run a 3-sample pixel check after any prompt/coordinate change.
5. **Self-Excluding Capture & Protected-App Hard Blocklist**: Require `WDA_EXCLUDEFROMCAPTURE` (Windows) so HUD ink never pollutes VLM vision, separate read-only `ax.verified` hints from native actuation, and hard-block OS Settings, Control Panel, password managers, and shells.

### 4-Group Division of Labor

| Group | Operator / Engine | Owned Scope | Hard Boundary (Never Do) |
| :--- | :--- | :--- | :--- |
| **Group A · Primary Architect & Headless Compiler** | Primary coding agent + Repo MCP + Tier A1 MCPs (`blenderwright`, `matforge-mcp`, `game-assets`) | Architecture, headless Blender 5.3 Python compilers (`foundry/*`), engine/glTF contracts, Git PRs | Do not click non-API GUIs manually or spend top-tier reasoning tokens on bulk visual pre-screening |
| **Group B · `DeepSeek-V4.1-Flash` API + Skydive & Vision Critic** | Cloud BYOK DS 4.1 API (0 GB VRAM) driving prebuilt `linger-skydive` / `DeskDive` / `divemakeup` / `FlashCUA`, isolated in `App Sandbox` for write tasks | **Explicitly declared B1-B4 tasks only**; outputs land strictly inside `./out/` | **Never** model/sculpt/skin inside Blender viewports; never touch protected project/runtime dirs or password managers |
| **Group C · Local 12 GB GPU Foundry** | Local GPU running ComfyUI (`Pixal3D`, `TRELLIS.2` FP8), Cycles OptiX baking, `PartCrafter`/`SwiftTailor`/`UniRig`, hardware E2E | Heavy 3D generation, OptiX baking, local rigging inference (safe concurrently with cloud DS 4.1 API) | Never run concurrent local 7B-9B vision CUA + ComfyUI/Cycles on 12 GB VRAM |
| **Group D · Deterministic QA & License Gatekeepers** | `gates/glb_probe.py`, `foundry/audit_gltf_rig.py`, `gates/enforce_stepped_gltf.mjs`, `gates/cc0_license_gate.py`, `gates/skill_guard.mjs` | Watertightness, MikkTSpace `w=-1`, `<=1.65x` stretch, `cloth-leg-zero`, `CC0-1.0` SHA-256 anti-pollution, CI exit codes | Never override a failing exit code with subjective LLM sign-off |

### Explicit Task Delegation Tags
- **`[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` (B1 · Non-API Desktop Tools)**: GUI-only third-party apps (e.g., `ActorCore AccuRIG` export), isolated in `App Sandbox` or `only_apps`/`blocked_apps`, writing solely to `./out/`.
- **`[DELEGATE -> DS4.1 + Skydive · Run/Sandbox]` (B2 · Authenticated Web Portals)**: Login-gated portals (e.g., Mixamo `FBX Binary / Without Skin / 30fps / Keyframe Reduction=none`), keeping non-CC0 assets outside Track-1 CC0 libraries.
- **`[DELEGATE -> DS4.1 + Skydive · Guide/Tutor Read-Only]` (B3 · Tier A3 UI Pointers)**: Read-only click-through annotations highlighting buttons in `Node Wrangler`, `Mio3 UV`, `EdgeFlow`, `ND`, or `Cloth Sewing`.
- **`[DELEGATE -> DS4.1 API · Vision Critic (No Skydive)]` (B4 · Multi-View QA Screening)**: Direct cloud vision pre-screening of 4-view turntables, contact sheets, and gameplay-px strips (respecting 2-round stop-loss).

## 5. Watchlist & Admission Rule
- **Watchlist**: `wrong-nebula/sculta` (`GPL-3.0`, pure-Rust B-rep + CLI/MCP, not a drop-in UV/rig/PBR replacement); `korpus91/tool-manuals` (inspect license before indexing).
- **`NOASSERTION` Rule**: Treat GitHub `NOASSERTION` as **unverified** until reading the raw `LICENSE` text.
- **4-Step Admission**: (1) License check (`MIT`/`Apache-2.0`/`BSD-3-Clause-Clear`/`CC0-1.0`), (2) Operability check (typed CLI/MCP or explicit Group B boundary), (3) Blender 5.3 + `<= 11.5 GB` VRAM smoke test, (4) Worst-case sample passing `gates/glb_probe.py --pbr` + `foundry/audit_gltf_rig.py`.
