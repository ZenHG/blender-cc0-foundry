#!/usr/bin/env node
// SPDX-License-Identifier: MIT
/**
 * Zero-dependency Skill & Blender 5.3 Hygiene Guard (gates/skill_guard.mjs).
 * MIT License (Node 22+ stdlib only).
 *
 * Enforces:
 *   1. Every skills/<name>/SKILL.md has matching YAML frontmatter `name`,
 *      `description` in [20, 650] chars, line count <= 120, and valid intra-skill links.
 *   2. Python scripts under foundry/ and gates/ contain zero removed/deprecated
 *      Blender 4.x APIs (.use_auto_smooth =, .use_nodes = True, ShaderNodeSeparateRGB,
 *      ShaderNodeCombineRGB, BLENDER_EEVEE_NEXT) and zero hardcoded personal paths.
 */

import fs from "node:fs";
import path from "node:path";

const ROOT = process.cwd();
const errors = [];

const FORBIDDEN_PY_PATTERNS = [
  { name: "Blender 4.x removed ShaderNodeSeparateRGB", re: /\bShaderNodeSeparateRGB\b/ },
  { name: "Blender 4.x removed ShaderNodeCombineRGB", re: /\bShaderNodeCombineRGB\b/ },
  { name: "Blender 4.x removed BLENDER_EEVEE_NEXT", re: /\bBLENDER_EEVEE_NEXT\b/ },
  { name: "Blender 5.x deprecated .use_nodes = True", re: /\.use_nodes\s*=\s*True\b/ },
  { name: "Blender 4.1+/5.x removed .use_auto_smooth", re: /\.use_auto_smooth\s*=/ },
];

const FORBIDDEN_PATH_PATTERNS = [
  { name: "Hardcoded Windows user path", re: /[A-Za-z]:\\Users\\[A-Za-z0-9._-]+/i },
  { name: "Hardcoded personal repo path", re: /H:\\next_game_seed/i },
];

function checkSkills() {
  const skillsDir = path.join(ROOT, "skills");
  if (!fs.existsSync(skillsDir)) {
    errors.push("Missing skills/ directory");
    return;
  }
  const entries = fs.readdirSync(skillsDir, { withFileTypes: true }).filter((e) => e.isDirectory());
  if (entries.length === 0) {
    errors.push("No skill directories found under skills/");
    return;
  }
  for (const entry of entries) {
    const dir = path.join(skillsDir, entry.name);
    const skillMd = path.join(dir, "SKILL.md");
    if (!fs.existsSync(skillMd)) {
      errors.push(`skills/${entry.name}: missing SKILL.md`);
      continue;
    }
    const text = fs.readFileSync(skillMd, "utf8");
    const lines = text.split(/\r?\n/);
    if (lines.length > 120) {
      errors.push(`skills/${entry.name}/SKILL.md: ${lines.length} lines > 120 line budget`);
    }
    const fm = /^---\r?\n([\s\S]*?)\r?\n---/.exec(text);
    if (!fm) {
      errors.push(`skills/${entry.name}/SKILL.md: missing YAML frontmatter`);
      continue;
    }
    const nameMatch = /^name:\s*(.+)$/m.exec(fm[1]);
    const skillName = nameMatch ? nameMatch[1].trim() : "";
    if (skillName !== entry.name) {
      errors.push(`skills/${entry.name}/SKILL.md: frontmatter name '${skillName}' != dir '${entry.name}'`);
    }
    // Extract single-line or folded YAML description block
    const descMatch = /^description:\s*(?:>-?\s*\r?\n((?:[ \t]+.+\r?\n?)+)|(.+))/m.exec(fm[1]);
    const desc = descMatch
      ? (descMatch[1] ?? descMatch[2] ?? "").replace(/\s+/g, " ").trim()
      : "";
    if (desc.length < 20 || desc.length > 650) {
      errors.push(`skills/${entry.name}/SKILL.md: description length ${desc.length} outside [20, 650]`);
    }
    // Verify referenced files under references/*.md exist
    for (const refMatch of text.matchAll(/`?(references\/[A-Za-z0-9._-]+\.md)`?/g)) {
      const rel = refMatch[1];
      if (!fs.existsSync(path.join(dir, rel))) {
        errors.push(`skills/${entry.name}/SKILL.md: broken reference link '${rel}'`);
      }
    }
    for (const pat of FORBIDDEN_PATH_PATTERNS) {
      if (pat.re.test(text)) {
        errors.push(`skills/${entry.name}/SKILL.md: ${pat.name}`);
      }
    }
  }
}

function walkFiles(dir, ext) {
  if (!fs.existsSync(dir)) return [];
  const out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...walkFiles(full, ext));
    else if (e.name.endsWith(ext)) out.push(full);
  }
  return out;
}

function checkPythonFiles() {
  const pyFiles = [
    ...walkFiles(path.join(ROOT, "foundry"), ".py"),
    ...walkFiles(path.join(ROOT, "gates"), ".py"),
  ];
  for (const file of pyFiles) {
    const rel = path.relative(ROOT, file).replaceAll("\\", "/");
    const text = fs.readFileSync(file, "utf8");
    for (const pat of FORBIDDEN_PY_PATTERNS) {
      if (pat.re.test(text)) {
        errors.push(`${rel}: forbidden pattern -> ${pat.name}`);
      }
    }
    for (const pat of FORBIDDEN_PATH_PATTERNS) {
      if (pat.re.test(text)) {
        errors.push(`${rel}: forbidden pattern -> ${pat.name}`);
      }
    }
  }
}

checkSkills();
checkPythonFiles();

if (errors.length > 0) {
  for (const err of errors) {
    console.error(`FAIL: ${err}`);
  }
  process.exit(1);
}
console.log("skill_guard: PASS");
