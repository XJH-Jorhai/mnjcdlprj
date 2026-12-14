#!/usr/bin/env python3
"""Recheck the frozen role C stream and eight auCdl references on the course Linux host.

    python3 run_calibre.py --check-only
    python3 run_calibre.py

The work directory contains the OA library, the Virtuoso stream and eight native
CDL files. Use --work and --rules if the directories have been relocated.
No license settings are touched. Each run gets a new private report directory.
Nonzero exits indicate a failed input check, tool failure or results requiring review.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

GDS_SHA256 = "e3131531861e234a1aea009739832851d2d71ec92e94604af03c63b953298c60"
CDL_SHA256 = {
    "inv": "09fcbae8c2a352f780e91f84e56df98e573608a426fa2dbbe7e62b27043d436c",
    "nand2": "027d94b8fba6b1c06973e162be13bc2c7cdbbf4ca447154c03ba32bf939476fa",
    "nor2": "ba33160f9d3af5a481366faf6c04ece263f564f31726897bc92d6353ad17c1eb",
    "tg": "c678dfbafd9c88b9a508dae9f9a9b9063cd56adbb1dae496aa6a1f55c6a3fc95",
    "dff_rst": "a76f7078522bb8fa52bde552e1d0b940b95650cc2d50f60db2e97599d15382b7",
    "dff_en": "c1ed0b52e7515e891fd43e2c780191927d78b8ae8f6047bbe8b6a5fc84960d28",
    "sar_logic_8b_sync": "198516e437d0f822dcdda7559102d3da67ee6893a189b63719433f0265b75784",
    "cdac_drv_7b": "0ef7fec6954575e13e03714e9c711440dee993770445ad72c1fef5a3ae417f4e"
}
RULE_SHA256 = {
    "drc/calibre.drc": "0323d3c2127ee48cca5c499fcb671712c64b090e5a8f817494537f69427197bb",
    "drc/ant.drc": "b2e22866df418436e2b613a00ff76fd0fab82701e8e10a7ab4cd62bea25b9a0e",
    "lvs/calibre.lvs": "9236ebd49bca2fc302b168f2f98688cfb329f8c71382f24f97c2abf159d99306",
    "rcx/calibre.rcx": "ee6b65d2340daca3ae406eca527f0a53fed4ce89f52fc1a06fd80d20b1d66e05",
    "rcx/rules": "a9d3049aa691bd067254ce913cd4e4a306ba2230bbd3d2cd5a69049623e4c215"
}
OA_MANIFEST_SHA256 = {
    "frozen.sha": "17ad680cca52385b953e52e48b02637e579186309d9da9ae3a39d852d7162a5f",
    "top.sha": "88e8bbaf6219aec5ca78d1047ee88d28b8faee7dd14310c32afd60714f814686"
}
CELLS = ("inv", "nand2", "nor2", "tg", "dff_rst", "dff_en", "sar_logic_8b_sync", "cdac_drv_7b")
DECKS = {"drc": "drc/calibre.drc", "ant": "drc/ant.drc",
         "lvs": "lvs/calibre.lvs", "xrc": "rcx/calibre.rcx"}
STEPS = (
    ("drc", "drc", ["-drc", "-hier"]),
    ("ant", "ant", ["-drc", "-hier"]),
    ("lvs", "lvs", ["-lvs", "-hier", "-spice", "extracted.spi"]),
    ("phdb", "xrc", ["-xrc", "-phdb"]),
    ("pdb", "xrc", ["-xrc", "-pdb", "-rcc"]),
    ("fmt", "xrc", ["-xrc", "-fmt", "-rcc"]),
)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def attest(path, expected):
    data = path.read_bytes()
    require(data and hashlib.sha256(data).hexdigest() == expected, "SHA-256 mismatch: " + str(path))
    return data


def quoted(path):
    s = str(path)
    require(not any(c in s for c in '"\r\n'), "Invalid SVRF path")
    return '"' + s + '"'


def generate(cell, mode, gds, source, rules, template):
    # Work entirely in memory for --check-only. The vendor originals stay unchanged.
    text = template.decode("latin1")
    power, ground = ("VREF", "VSS_DAC") if cell == "cdac_drv_7b" else ("DVDD", "DGND")
    targets = {"LAYOUT PRIMARY": quoted(cell), "LAYOUT PATH": quoted(gds)}
    compare = mode in ("lvs", "xrc")
    if compare:
        targets.update({"SOURCE PRIMARY": quoted(cell), "SOURCE PATH": quoted(source)})
    for key, value in targets.items():
        text, count = re.subn(r"(?im)^" + key + r"[ \t]+[^\n]*", lambda _: key+" "+value, text)
        require(count == 1, "Unexpected directive: "+key)
    for label, name in (("POWER_NAME", power), ("GROUND_NAME", ground),
                        ("VDD_TEXT", power), ("VSS_TEXT", ground)):
        def supply(match):
            line = match.group()
            if quoted(name) in line.upper():
                return line
            return match.group(1) + quoted(name) + " " + match.group(2)
        text = re.sub(r"(?im)^(VARIABLE[ \t]+"+label+r"[ \t]+)([^\n]*)", supply, text)
    if compare:
        for keyword in ("LVS CHECK PORT NAMES", "LVS IGNORE PORTS"):
            value = "YES" if keyword.endswith("NAMES") else "NO"
            require(re.search("(?im)^"+keyword+r"\s+"+value+r"\b", text), "Port checks changed")
        for key, rail in (("POWER_NAME", power), ("GROUND_NAME", ground)):
            require(re.search("(?im)^VARIABLE[ \t]+" + key + r"[ \t]+.*" + quoted(rail), text),
                    "Missing supply " + rail)
        rc_mode = bool(re.search(r"(?im)^#define\s+RC_DECK\b", text))
        require(rc_mode == (mode == "xrc"), "Unexpected RC_DECK setting")
        text, n = re.subn(r'(?im)^[ \t]*include[ \t]+[^\n]*\brules"?[ \t]*\r?$',
                          lambda _: "INCLUDE " + quoted(rules / "rcx/rules"), text)
        require(n == 1, "Unexpected process model include")
        text = re.sub(r"(?im)^(PEX NETLIST[^\n]*?\bGROUND\s+)VSS\b",
                      lambda m: m.group(1)+ground, text)
        if rc_mode:
            require(re.search(r'(?im)^PEX NETLIST DISTRIBUTED\s+"net.dist".*\bGROUND\s+'+ground,
                              text), "Distributed xRC output missing")
    return text.encode("latin1")


def preflight(root, rules):
    for manifest, expected in OA_MANIFEST_SHA256.items():
        rows = attest(root / manifest, expected).decode().splitlines()
        require(len(rows) == (85 if manifest == "frozen.sha" else 6), "Incomplete OA manifest")
        for line in rows:
            sig, path = line.split("  ", 1)
            attest(root / path, sig)
    gds = root / "export/role_c.gds"
    data = attest(gds, GDS_SHA256)
    decks = {name: attest(rules/name, h) for name, h in RULE_SHA256.items()}
    rendered = {}
    for cell in CELLS:
        source = root / "cdl" / cell / "native.cdl"
        cdl = attest(source, CDL_SHA256[cell])
        require(re.search(rb"(?im)^\.SUBCKT\s+" + cell.encode() + rb"\s", cdl), "Missing primary "+cell)
        raw = cell.encode() + b"\x00"*(len(cell)%2)
        require(b"\x06\x06"+raw in data, "Missing GDS structure " + cell)
        rendered[cell] = {mode: generate(cell, mode, gds, source, rules, decks[deck])
                          for mode, deck in DECKS.items()}
    return rendered


def evaluate(folder, step, rc):
    record = {"exit_code": rc}
    def read(name):
        p = folder / name
        return p.read_text(encoding="latin1") if p.is_file() else ""
    if rc != 0:
        record["result"] = "TOOL_ERROR"
    elif step in ("drc", "ant"):
        report = read("DRC.rep")
        total = re.findall(r"(?im)TOTAL\s+(?:DRC\s+)?RESULTS\s+GENERATED\s*[:=]\s*([0-9,]+)", report)
        record["results"] = int(total[-1].replace(",", "")) if total else None
        record["result"] = "PASS" if record["results"] == 0 else "REVIEW"
    elif step == "lvs":
        report = read("lvs.rep")
        flat = re.sub(r"\s+", "", report.upper())
        matched = (re.search(r"(?im)^\s*(?:LVS\s+)?(?:OVERALL\s+)?(?:COMPARISON\s+)?(?:RESULTS?\s*[:=]?\s*)?CORRECT[.\s]*$", report)
                   or re.search(r"(?im)^\s*C\s+O\s+R\s+R\s+E\s+C\s+T\s*[. ]*$", report))
        reject = any(w in flat for w in ("INCORRECT", "NOTCOMPARED", "NOTMATCHED", "NOTIDENTICAL", "NOTCORRECT"))
        record["result"] = "PASS" if (matched and not reject and read("extracted.spi").strip()) else "REVIEW"
    elif step == "fmt":
        net = folder/"net.dist"
        record["netlist_bytes"] = net.stat().st_size if net.is_file() else 0
        record["result"] = "EXPORTED" if record["netlist_bytes"] else "MISSING_NETLIST"
    else:
        record["result"] = "COMPLETED"
    return record


def run(rendered, output, binary):
    output.mkdir(parents=True, exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix="role_c_", dir=str(output)))
    print("Calibre run directory:", results, flush=True)
    summary = {"gds_sha256": GDS_SHA256, "cdl_sha256": CDL_SHA256, "cells": {}}
    passed = True
    for cell in CELLS:
        logs = summary["cells"][cell] = {}
        for mode, text in rendered[cell].items():
            d = results / cell / mode
            d.mkdir(parents=True)
            (d/"run.rule").write_bytes(text)
        for step, mode, args in STEPS:
            d = results / cell / mode
            cmd = [binary] + args + ["run.rule"]
            if step in ("pdb", "fmt") and logs["phdb" if step == "pdb" else "pdb"]["result"] != "COMPLETED":
                rec = {"result": "SKIPPED_DEPENDENCY", "exit_code": None}
            else:
                with (d/(step+".log")).open("wb") as log:
                    rc = subprocess.call(cmd, cwd=str(d), stdout=log, stderr=subprocess.STDOUT)
                rec = evaluate(d, step, rc)
            rec["command"] = cmd
            logs[step] = rec
            passed = passed and rec["result"] in ("PASS", "EXPORTED", "COMPLETED")
            print(cell, step, rec["result"], rec["exit_code"], flush=True)
            (results/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    print("Review DRC, antenna, LVS and extracted netlists. No density waivers were applied.")
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path("/home/IC/wo_c04"))
    parser.add_argument("--rules", type=Path, default=Path("/home/IC/Tech/tsmc180_course/rf/Calibre"))
    parser.add_argument("--output", type=Path, default=Path.home() / "calibre_runs")
    parser.add_argument("--check-only", action="store_true", help="Verify hashes and render all decks in memory")
    opt = parser.parse_args()
    os.umask(0o077)
    rendered = preflight(opt.work.resolve(), opt.rules.resolve())
    print("INPUT_OK: 91 OA files, 1 GDS (8 cells), 8 native CDLs, 5 rule files, 32 deck configurations")
    print("GDS SHA-256:", GDS_SHA256)
    if opt.check_only:
        print("CHECK_ONLY: no Calibre job started")
        return 0
    binary = shutil.which("calibre")
    require(binary, "Calibre not found in PATH")
    return run(rendered, opt.output.resolve(), binary)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as e:
        print("Preflight or I/O error: " + str(e), file=sys.stderr)
        sys.exit(2)

