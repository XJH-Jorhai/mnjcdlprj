#!/usr/bin/env python3
"""校验 site/data/project_status.json：语法、状态词、引用路径是否存在。

用法（仓库根目录）：
    python3 site/check_status.py

有错误时退出码为 1（GitHub Pages 工作流会因此拒绝部署），警告只提示不阻断。
仅使用 Python 标准库。
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data" / "project_status.json"

STAGE_STATUS = {"done", "running", "pending"}
MODULE_STATUS = {"pending", "presim", "integrated", "presim_pass", "lvs_pass", "pex_signoff", "blocked"}
SPEC_STATUS = {"pending", "running", "pass", "fail"}
GATE_STATUS = {"pending", "active", "done", "signed"}
RESOURCE_KINDS = {"pdf", "md", "netlist", "data", "code", "paper", "link"}

errors, warnings = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def is_url(p):
    return isinstance(p, str) and (p.startswith("http://") or p.startswith("https://") or p.startswith("//"))


def git_ignored(p):
    """路径是否会被 .gitignore 忽略（如文件名含 pdk / tsmc18）。没有 git 时视为否。"""
    try:
        r = subprocess.run(["git", "check-ignore", "-q", "--no-index", p], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode == 0
    except OSError:
        return False


def check_path(p, where, required=True):
    if not p or is_url(p):
        return
    if not (ROOT / p).exists():
        (err if required else warn)(f"{where}: 文件不存在 → {p}")
    elif git_ignored(p):
        err(f"{where}: {p} 会被 .gitignore 忽略，推送后网页上会缺失（文件名避开 pdk、tsmc18 等字样）")


def number_or_none(v):
    if v is None or isinstance(v, (int, float)):
        return True
    return isinstance(v, dict) and isinstance(v.get("value"), (int, float))


def main():
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"✗ JSON 语法错误：{DATA.relative_to(ROOT)} 第 {e.lineno} 行第 {e.colno} 列：{e.msg}")
        return 1

    project = data.get("project", {})
    for key in ("name", "currentWeek", "repoUrl"):
        if key not in project:
            err(f"project.{key} 缺失")
    if project.get("metricsSummary"):
        check_path(project["metricsSummary"], "project.metricsSummary", required=False)

    metric_keys = [m.get("key") for m in data.get("metrics", [])]
    for s in data.get("stages", []):
        sid = s.get("id", "?")
        if s.get("status") not in STAGE_STATUS:
            err(f"stages[{sid}].status = {s.get('status')!r}，应为 {sorted(STAGE_STATUS)}")
        for k in metric_keys:
            if k in s and not number_or_none(s[k]):
                err(f"stages[{sid}].{k} 应为数字、null 或 {{\"value\": 数字, \"pm\": 数字}}")

    module_ids = set()
    for m in data.get("modules", []):
        mid = m.get("id", "?")
        module_ids.add(mid)
        if m.get("status") not in MODULE_STATUS:
            err(f"modules[{mid}].status = {m.get('status')!r}，应为 {sorted(MODULE_STATUS)}")
        for i, sp in enumerate(m.get("specs", [])):
            if sp.get("status") not in SPEC_STATUS:
                err(f"modules[{mid}].specs[{i}].status = {sp.get('status')!r}，应为 {sorted(SPEC_STATUS)}")
        check_path(m.get("lib"), f"modules[{mid}].lib", required=False)
        check_path(m.get("assetsDir"), f"modules[{mid}].assetsDir", required=False)

    weeks = set()
    for g in data.get("gates", []):
        gid = g.get("id", "?")
        if g.get("status") not in GATE_STATUS:
            err(f"gates[{gid}].status = {g.get('status')!r}，应为 {sorted(GATE_STATUS)}")
        if not isinstance(g.get("week"), int):
            err(f"gates[{gid}].week 应为整数")
        weeks.add(g.get("week"))
        for rid, tasks in (g.get("tasks") or {}).items():
            if rid not in module_ids:
                err(f"gates[{gid}].tasks 的角色 {rid!r} 不在 modules 中")
            for t in tasks:
                if not isinstance(t.get("done"), bool):
                    err(f"gates[{gid}].tasks.{rid}: “{t.get('text', '')[:20]}…” 的 done 应为 true / false")
    if project.get("currentWeek") not in weeks and weeks:
        warn(f"project.currentWeek = {project.get('currentWeek')} 不对应任何 Gate 的 week")

    seen = set()
    for d in data.get("decisions", []):
        did = d.get("id", "?")
        if did in seen:
            err(f"decisions 中 id 重复：{did}")
        seen.add(did)
        for r in d.get("roles", []):
            if r not in module_ids:
                err(f"decisions[{did}].roles 含未知角色 {r!r}")
        for ref in d.get("refs", []):
            check_path(ref.get("path"), f"decisions[{did}].refs", required=False)

    tab_ids = {t.get("id") for t in data.get("galleryTabs", [])}
    for i, g in enumerate(data.get("gallery", [])):
        where = f"gallery[{i}]（{g.get('title', '')}）"
        if g.get("tab") not in tab_ids:
            err(f"{where}.tab = {g.get('tab')!r} 不在 galleryTabs 中")
        if g.get("role") and g["role"] not in module_ids and g["role"] != "behavioral":
            warn(f"{where}.role = {g['role']!r} 不在 modules 中")
        if g.get("image"):
            check_path(g["image"], where)

    netlist = project.get("netlist")
    if netlist:
        check_path(netlist, "project.netlist")
        if (ROOT / netlist).exists():
            ports = {}
            sources = [(ROOT / netlist).read_text(encoding="utf-8")]
            manifest = project.get("netlistManifest")
            if manifest:
                check_path(manifest, "project.netlistManifest")
                if (ROOT / manifest).is_file():
                    files = json.loads((ROOT / manifest).read_text(encoding="utf-8"))["files"]
                    if re.findall(r'^include "([^"]+)"', sources[0], re.M) != list(files):
                        err("顶层子电路引用与前仿清单不一致")
                    for name, source in files.items():
                        check_path(source["path"], name)
                        path = ROOT / source["path"]
                        if path.is_file():
                            raw = path.read_bytes().replace(b"\r\n", b"\n")
                            if hashlib.sha256(raw).hexdigest() != source["sha256"]:
                                err(f"{name} 与前仿清单 SHA-256 不一致")
                            sources.append(raw.decode("utf-8"))
            for text in sources:
                for line in text.splitlines():
                    m = re.match(r"\s*subckt\s+(\w+)\s+\(?([^)]*)\)?", line.split("//")[0])
                    if m:
                        if m.group(1) in ports:
                            err(f"子电路重复定义 {m.group(1)}")
                        ports[m.group(1)] = m.group(2).split()
            for m in data.get("modules", []):
                for entry in m.get("subckts", []):
                    for part in entry.split("·"):
                        k = re.match(r"\s*(\w+)\s*\(([^)]*)\)", part)
                        if not k or ".." in k.group(2):
                            continue
                        name, got = k.group(1), k.group(2).split()
                        if name not in ports:
                            warn(f"modules[{m.get('id')}].subckts: 网表中没有子电路 {name}")
                        elif got != ports[name]:
                            err(f"modules[{m.get('id')}].subckts: {name} 端口顺序与网表不一致 → 网表为 ({' '.join(ports[name])})")

    doc_ids = set()
    for d in data.get("documents", []):
        did = d.get("id", "?")
        if did in doc_ids:
            err(f"documents 中 id 重复：{did}")
        doc_ids.add(did)
        if not str(d.get("path", "")).lower().endswith(".md"):
            err(f"documents[{did}].path 应为 Markdown 文件")
        check_path(d.get("path"), f"documents[{did}]")
    if project.get("reportPdf"):
        check_path(project["reportPdf"], "project.reportPdf")

    for r in data.get("resources", []):
        where = f"resources（{r.get('title', '')}）"
        if r.get("kind") not in RESOURCE_KINDS:
            warn(f"{where}.kind = {r.get('kind')!r}，可选 {sorted(RESOURCE_KINDS)}")
        if not r.get("url"):
            check_path(r.get("path"), where)

    for w in warnings:
        print(f"⚠ {w}")
    for e in errors:
        print(f"✗ {e}")
    if errors:
        print(f"\n{len(errors)} 个错误，{len(warnings)} 个警告。")
        return 1
    print(f"✓ project_status.json 校验通过（{len(warnings)} 个警告）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
