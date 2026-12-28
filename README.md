# blender-cc0-foundry

[简体中文](README.md) · [English](README.en.md)

[![CI](https://github.com/ZenHG/blender-cc0-foundry/actions/workflows/ci.yml/badge.svg)](https://github.com/ZenHG/blender-cc0-foundry/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/ZenHG/blender-cc0-foundry)](https://github.com/ZenHG/blender-cc0-foundry/releases)

跨引擎复用的 **Blender 5.3+ 上游建模编译器**、**零 `bpy` 的 glTF 2.0 / MikkTSpace / CC0 许可门禁**，以及可安装的 **Agent Skill**（`skills/blender-upstream-foundry`），面向 Three.js、Godot、Unity、Unreal 与纯 `CC0-1.0` 基础网格库。

> **状态**：`v0.1.2` 已发布；Blender 5.3.1 真机闭环与 GitHub Actions CI 全绿。

## 为什么做这个

公开的 Blender AI / Skill 包通常落入两种失败模式：

- 只有提示词、没有可执行几何、形变或 glTF 二进制门禁。
- 把 `GPL-3.0` 插件、`NOASSERTION` 脚本或非商用模型输出混进资产包，许可互相污染。

`blender-cc0-foundry` 通过**三轨严格隔离**解决该问题：

| 目录 | 许可 | 运行环境 | 职责 |
| :--- | :--- | :--- | :--- |
| `foundry/` | **GPL-3.0-only**（`import bpy`；逐字文本见 `foundry/LICENSE-GPL-3.0`） | Blender 5.3 无头 | OpenVDB SDF 水密粗模、Mid-Poly + `WeightedNormal` + 1K 4 段 Trim Sheet、原生 2D 纸样布料缝合、Shape-Key 关节回归器、绑定/纯节点 GLB 形变审计 |
| `gates/` | **MIT**（零 `bpy`） | Python (`numpy`/`scipy`) / Node 22+ | GLB 二进制水密与 MikkTSpace `TANGENT.w = -1` 探针、12 fps `STEP` 动画后处理、Track-1 `CC0-1.0` SHA-256 清单门禁、Skill/API 与开源卫生检查 |
| `skills/` & `recipes/` | **MIT**（纯 Markdown） | 编码 Agent | 可复用 `blender-upstream-foundry` Agent Skill（`SKILL.md <= 120L` + 4 篇深度参考）与上游预构建工具的桥接配方（`linger-skydive`、`DeskDive`、`matforge-mcp`） |

`foundry/` 生成的产物（`.blend`、`.glb`、纹理）**不被 GPL 传染**：按 Blender 官方 FAQ，使用 Blender 创建的文件不是 Blender 的衍生作品；Track-1 自制产物由 `gates/cc0_license_gate.py` 校验 `CC0-1.0` 清单。

## 目录结构

```text
blender-cc0-foundry/
├── foundry/                         # [GPL-3.0-only] Blender 5.3 无头 bpy 脚本
│   ├── _bpyx.py                     # 最小上下文守卫与原子 JSON 写入
│   ├── openvdb_sdf_blockout.py      # 原生 OpenVDB 体积网格 SDF 水密粗模
│   ├── midpoly_trimsheet_prop.py    # Mid-Poly + WeightedNormal + 1K 4 段 Trim Sheet
│   ├── cloth_sewing_garment.py      # 原生 2D 纸样布料缝合（零腿部骨骼权重）
│   ├── joint_regressor.py           # Shape-Key V(beta) -> EditBone 枢轴 J(beta) 回归器
│   ├── audit_gltf_rig.py            # 严格 1.65x 拉伸、布料-腿零权重与纯节点审计
│   └── LICENSE-GPL-3.0              # foundry/ 专用 GNU GPL-3.0 逐字文本
├── gates/                           # [MIT] 零 bpy CLI 门禁与校验器
│   ├── glb_probe.py                 # 二进制水密、MikkTSpace w=-1、ORM 与可选绑定检查
│   ├── enforce_stepped_gltf.mjs     # 12 fps STEP 动画重采样（@gltf-transform）
│   ├── cc0_license_gate.py          # Track-1 纯 CC0 SHA-256 防污染门禁
│   ├── skill_guard.mjs              # SKILL.md 预算、链接与 Blender 5.3 API 卫生检查
│   └── hygiene.mjs                  # 开源卫生门禁（单一许可、泄漏、SPDX、双语 README）
├── skills/
│   └── blender-upstream-foundry/    # 可安装 Agent Skill（SKILL.md + 4 篇参考）
├── recipes/                         # 外部集成配方（零上游源码/二进制 vendoring）
│   ├── ds41-skydive-delegation.md   # DeepSeek-V4.1-Flash API + 预构建 Skydive 路由
│   └── matforge-trimsheet-bridge.md # Material Maker 无头 Trim Sheet 导出桥接
├── tests/                           # 纯 Python 单测与夹具
├── .github/workflows/ci.yml         # GitHub Actions CI（门禁、卫生与单测）
├── .githooks/pre-commit             # 本地提交前门禁（npm run hooks 启用）
├── .gitattributes                   # 统一 LF，保证逐字许可文本一致
├── .gitignore                       # 本地私有目录与产物忽略规则
├── LICENSE                          # 根目录 MIT 全文（GitHub 识别为主许可）
├── LICENSING.md                     # 三轨隔离与再分发边界
├── SECURITY.md                      # 安全策略与漏洞报告
├── README.md                        # 简体中文
├── README.en.md                     # English
├── package.json
└── package-lock.json
```

## 快速开始

前置条件：Node >= 22、Python 3.10+（含 `numpy`/`scipy`）、Blender 5.3+。

```bash
# 1. 安装零 bpy JS 依赖
npm install

# 2. 零 Blender 门禁：开源卫生、Skill/API 守卫与单测（可选启用本地 pre-commit）
npm run hooks
npm run hygiene
npm run skill:guard
python -m unittest discover -s tests -v

# 3. Blender 5.3 无头 CC0 编译器（产物严格写入 ./out）
blender -b -X -Y --python-exit-code 1 -P foundry/openvdb_sdf_blockout.py -- \
  --preset cuirass --out-dir ./out/sdf --probe-python python --save-blend --require-pass

blender -b -X -Y --python-exit-code 1 -P foundry/midpoly_trimsheet_prop.py -- \
  --preset artillery_carriage --out-dir ./out/trimsheet --probe-python python --save-blend --require-pass

blender -b -X -Y --python-exit-code 1 -P foundry/cloth_sewing_garment.py -- \
  --garment coat_skirt --out-dir ./out/sewing --save-blend --require-pass

# 4. 生成并审计纯 CC0 清单
python gates/cc0_license_gate.py init-manifest --lib-dir ./out --out ./out/license_manifest.json
python gates/cc0_license_gate.py check-manifest --manifest ./out/license_manifest.json --require-pass
```

## 安装 Agent Skill

```bash
npx skills add ZenHG/blender-cc0-foundry --skill blender-upstream-foundry
```

再分发脚本或资产包前，请先阅读 `LICENSING.md` 中的三轨许可边界。
