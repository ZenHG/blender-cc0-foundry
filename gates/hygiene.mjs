#!/usr/bin/env node
// SPDX-License-Identifier: MIT
// Open-source hygiene gate (Node 22+ stdlib only). Usage: npm run hygiene
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";

const root = execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim();
process.chdir(root);
const files = execFileSync("git", ["ls-files", "-z"], { encoding: "utf8" }).split("\0").filter(Boolean);
const errors = [];

// Single root MIT license; GPL-3.0 verbatim text isolated under foundry/
const rootLicenses = files.filter((f) => /^LICENSE(\.|$)/i.test(f) && !f.includes("/"));
if (rootLicenses.length !== 1 || rootLicenses[0] !== "LICENSE") {
  errors.push(`root license: expected exactly "LICENSE", found ${rootLicenses.join(", ") || "none"}`);
}
if (existsSync("LICENSE") && !/MIT License/.test(readFileSync("LICENSE", "utf8"))) {
  errors.push("LICENSE: missing verbatim MIT text");
}
const gpl = "foundry/LICENSE-GPL-3.0";
if (!existsSync(gpl) || !/GNU GENERAL PUBLIC LICENSE[\s\S]*Version 3, 29 June 2007/.test(readFileSync(gpl, "utf8"))) {
  errors.push(`${gpl}: missing verbatim GNU GPL-3.0 text`);
}

// Bilingual README contract
for (const readme of ["README.md", "README.en.md"]) {
  if (!files.includes(readme)) {
    errors.push(`${readme}: missing`);
    continue;
  }
  const text = readFileSync(readme, "utf8");
  if (!text.includes("[简体中文](README.md)") || !text.includes("[English](README.en.md)")) {
    errors.push(`${readme}: missing bilingual language switch`);
  }
  if (!text.includes("actions/workflows/ci.yml/badge.svg") || !text.includes("License-MIT-blue.svg)](LICENSE)")) {
    errors.push(`${readme}: missing CI or MIT license badge`);
  }
  if (text.includes("LICENSE-MIT") || text.includes("LICENSE.md")) {
    errors.push(`${readme}: references removed duplicate MIT license`);
  }
}

// Forbidden artifacts + SPDX headers by license track
const forbiddenPath = [
  /(^|\/)(\.workbuddy|\.workbuddy-ai|\.shots|\.env|\.hygiene-deny\.local|node_modules|dist|out|raw|__pycache__)(\/|$)/i,
  /(^|\/)(MEMORY|密钥记录)(\.|$)/,
  /\.log$/i,
  /\.local\.md$/i,
  /\.pyc$/i,
];
for (const f of files) {
  if (forbiddenPath.some((re) => re.test(f))) errors.push(`${f}: local/private artifact must not be tracked`);
  const expected = f.startsWith("foundry/") && f.endsWith(".py")
    ? "GPL-3.0-only"
    : (/^(gates|tests)\//.test(f) && /\.(py|mjs)$/.test(f) ? "MIT" : null);
  if (!expected) continue;
  const head = readFileSync(f, "utf8").split(/\r?\n/).slice(0, 5).join("\n");
  if (!head.includes(`SPDX-License-Identifier: ${expected}`)) {
    errors.push(`${f}: missing SPDX-License-Identifier: ${expected}`);
  }
}

// Leak patterns over tracked text files (skip this gate's own regex literals)
const rules = [
  { name: "personal email", re: /[A-Za-z0-9._%+-]+@(?:gmail|qq|163|126|outlook|hotmail|icloud|yahoo)\.[A-Za-z.]+/i },
  { name: "local machine path", re: /[A-Za-z]:\\Users\\[A-Za-z0-9._-]+|\/Users\/[A-Za-z0-9._-]+\/|\/home\/[A-Za-z0-9._-]+\// },
  { name: "GitHub token", re: /gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}/ },
  { name: "private key", re: /-----BEGIN [A-Z ]*PRIVATE KEY-----/ },
];
const localDeny = existsSync(".hygiene-deny.local")
  ? readFileSync(".hygiene-deny.local", "utf8").split(/\r?\n/).map((s) => s.trim()).filter((s) => s && !s.startsWith("#"))
  : [];
const isText = (f) => !/\.(png|jpe?g|webp|gif|ico|woff2?|blend|glb|bin|opus)$/i.test(f);
for (const f of files.filter(isText)) {
  if (f === "gates/hygiene.mjs") continue;
  readFileSync(f, "utf8").split(/\r?\n/).forEach((line, i) => {
    const at = `${f}:${i + 1}`;
    for (const r of rules) if (r.re.test(line)) errors.push(`${at}: ${r.name}`);
    for (const term of localDeny) {
      if (line.toLowerCase().includes(term.toLowerCase())) errors.push(`${at}: private identifier (${term[0]}***)`);
    }
  });
}

// .gitignore coverage & noreply commit authors
const ignore = readFileSync(".gitignore", "utf8");
for (const need of [".workbuddy/", ".workbuddy-ai/", ".hygiene-deny.local", "out/", "node_modules/", "__pycache__/"]) {
  if (!ignore.includes(need)) errors.push(`.gitignore: missing "${need}"`);
}
const authors = execFileSync("git", ["log", "--all", "--format=%ae%n%ce"], { encoding: "utf8" }).split(/\r?\n/).filter(Boolean);
for (const e of new Set(authors)) {
  if (/@(gmail|qq|163|126|outlook|hotmail|icloud|yahoo)\./i.test(e)) errors.push(`git history: personal commit email (${e})`);
}

if (errors.length) {
  console.error(errors.join("\n"));
  console.error(`\nHygiene failed: ${errors.length} issue(s).`);
  process.exit(1);
}
console.log(`hygiene: PASS (${files.length} files, ${localDeny.length} local deny term(s))`);
