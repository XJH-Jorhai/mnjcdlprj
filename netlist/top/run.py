"""Check, stage or run the three archived ABC pre-layout cases (Python 3.9+)."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVIDENCE = ROOT / "docs/assets/role_b/gate2"
KIT = ROOT / "netlist/veriloga"
sys.path[:0] = [str(ROOT / "sim"), str(KIT)]
from fft_metrics import compute_fft_metrics

BASE = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def deck(corner):
    case = BASE["cases"][corner]
    text = (HERE / "bench.scs").read_text(encoding="ascii")
    text = re.sub(r"section=tt(?=_fmom|_3v|\s)", "section=" + corner, text)
    text = re.sub(r"nfft=\d+ mfft=\d+ warm=2 tempC=\d+",
                  "nfft={n} mfft={m} warm=2 tempC={temperature_C}".format(**case), text)
    # Ignore full-line comments and whitespace only. Model directories in the
    # archived comparison decks were already replaced by 'models/' at import.
    normalized = "\n".join(" ".join(s.split()) for s in text.splitlines()
                           if s.strip() and not s.lstrip().startswith("//"))
    require(digest(normalized.encode()) == case["bench_normalized_sha256"],
            f"{corner}: bench differs from the archived Spectre input")
    require(case["fin_Hz"] == BASE["fs_Hz"] * case["m"] / case["n"], "tone mismatch")
    return text


def sources():
    result = {}
    for name, item in BASE["files"].items():
        source = (ROOT / item["path"]).read_bytes().replace(b"\r\n", b"\n")
        require(digest(source) == item["sha256"], "changed input: " + name)
        result[name] = source
    # Keep the reusable DUT and the flat, probed historical bench in lockstep.
    wrapper = (HERE / "sar_adc_8b.scs").read_text(encoding="ascii")
    body = wrapper.split("subckt sar_adc_8b ", 1)[1].split("\n", 1)[1].split("ends sar_adc_8b")[0]
    lines = [s.strip() for s in deck("tt").splitlines() if s.startswith(("X", "Vprobe "))]
    require(lines == [s.strip() for s in body.splitlines() if s.strip()] and
            re.findall(r'^include "([^"]+)"', wrapper, re.M) == list(result),
            "DUT does not match the archived instance connections")
    result["sar_adc_8b.scs"] = wrapper.encode()
    return result


def fft(codes, case):
    require(len(codes) == case["n"], "record length changed")
    result = compute_fft_metrics(codes, BASE["fs_Hz"], case["m"], "rect")
    return {k: result[k] for k in ("ENOB", "SNDR_dB", "SFDR_dB")}


def static_check():
    directory = ROOT / "docs/assets/role_c/ac_followup"
    ref = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
    for file, key in (("a.scs", "candidate_sha256"), ("h2b.scs", "h2b_sha256"),
                      ("role_c_export.scs", "source_c_sha256")):
        require(ref[key] == BASE["files"][file]["sha256"], "static test version: " + file)
    ramp = table(directory / "ramp.csv")
    limits = table(directory / "transitions.csv")
    for co in BASE["cases"]:
        rows = [r for r in ramp if r["corner"] == co]
        codes = [int(r["code"]) for r in rows]
        require(len(rows) == 544 and codes == sorted(codes) and set(codes) == set(range(256))
                and all(r["from_sr"] == r["code"] and not int(r["faults"]) for r in rows),
                co + " segmented sweep")
        boundaries = [r for r in limits if r["corner"] == co]
        require([int(r["k"]) for r in boundaries] == list(range(1, 256)), co + " transitions")
        for name in ("DNL", "INL"):
            keys = (name + "_lo", name + "_hi")
            outer = max(abs(float(r[k])) for r in boundaries for k in keys if r[k])
            require(math.isclose(outer, ref["static"][co][name]["worst_bound"], abs_tol=1e-7),
                    co + " " + name)
    print("PASS  ABC source hashes, 3 x 544 static codes and conditional DNL/INL bounds")


def verify():
    sources()
    static_check()
    manifest = json.loads((EVIDENCE / "oa_manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["sha256"].items():
        data = (ROOT / manifest["library"] / name).read_bytes()
        if name.endswith((".tag", ".oalib")):
            data = data.replace(b"\r\n", b"\n")
        require(digest(data) == expected, "changed OA file: " + name)
    archive = json.loads((EVIDENCE / "metrics.json").read_text(encoding="utf-8"))
    require(archive["archive_sha256"] == manifest["archive_sha256"] and
            BASE["name"] == archive["baseline"] and
            manifest["closed_loop_netlist_sha256"] == BASE["files"]["h2b.scs"]["sha256"],
            "inconsistent source record")
    samples, beats = (table(EVIDENCE / f) for f in ("samples.csv", "beats.csv"))
    size = sum(c["n"] for c in BASE["cases"].values())
    require((len(samples), len(beats)) == (size, 8 * size), "unexpected record count")
    for co, case in BASE["cases"].items():
        deck(co)
        ref = archive["cases"][co]
        frames = [r for r in samples if r["corner"] == co]
        rows = [r for r in beats if r["corner"] == co]
        require(len(frames) == case["n"] and len(rows) == 8 * len(frames), co)
        codes = []
        different = {"pre": 0, "eval": 0}
        overlap, held_diff = [], 0
        for i, frame in enumerate(frames):
            label = f"{co} frame {i}"
            word, event = 0, False
            group = rows[8*i:8*i+8]
            for bit, r in zip(range(7, -1, -1), group):
                sr = int(r["sr"])
                require((int(r["frame"]), int(r["bit"])) == (i, bit) and sr in (0, 1), label)
                word |= sr << bit
                slack = (float(r["clk_ns"]) - float(r["eval_ns"])) * 1000
                slack -= float(r["ready_ps"]) + float(r["setup_ps"])
                require(abs(slack - float(r["slack_ps"])) < .001 and slack > 0, label)
                for edge in different:
                    if int(float(r[edge + "_mV"]) >= 0) != sr:
                        different[edge] += 1
                        event |= edge == "eval"
            code = sum(int(float(frame[f"d{j}"]) >= .9) << j for j in range(8))
            held = min(255, max(0, math.floor(128 * (1 + float(group[0]["pre_mV"])/1800))))
            require(int(frame["frame"]) == i and not int(frame["faults"]) and
                    code == int(frame["code"]) == word == int(frame["from_sr"]) and
                    int(frame["from_held"]) == held, label)
            if held != code:
                held_diff += 1
                if event:
                    overlap.append(i)
            codes.append(code)
        measured = fft(codes, case)
        power = sum(ref["power_uW"].values())
        measured.update(total_uW=power, walden_pJ=power*1e6/BASE["fs_Hz"]/2**measured["ENOB"],
                        min_slack_ps=min(float(r["slack_ps"]) for r in rows),
                        D7_min_slack_ps=min(float(r["slack_ps"]) for r in rows[::8]),
                        D0_min_slack_ps=min(float(r["slack_ps"]) for r in rows[7::8]),
                        pre_sign_diff=different["pre"], eval_sign_diff=different["eval"],
                        held_code_diff=held_diff, word_mismatch=0, frames=len(frames), beats=len(rows))
        require(overlap == ref["eval_and_held_frames"], co + " event intersection")
        for k, v in measured.items():
            require(math.isclose(v, ref[k], abs_tol=1e-6), co + " " + k)
        print(f"{co}  {len(codes)} words  {len(rows)} beats  "
              f"{measured['ENOB']:.4f} bit  {power:.3f} uW  min slack {measured['min_slack_ps']/1000:.3f} ns")
    ramp = table(EVIDENCE / "tt_ramp.csv")
    codes = [int(r["code"]) for r in ramp]
    require([int(r["frame"]) for r in ramp] == list(range(512)) and
            codes == sorted(codes) and set(codes) == set(range(256)), "invalid TT ramp")
    print(f"PASS  {len(manifest['sha256'])} OA files, 3 input decks, 256 codes on TT ramp")


def stage(out, co, models):
    text = deck(co)
    files = sources()
    if models:
        root = str(models.expanduser().resolve())
        require(not re.search(r'["\r\n]', root), "invalid models directory")
        for name in re.findall(r'include "models/([^"]+)"', text):
            require((Path(root) / name).is_file(), "missing model: " + name)
        text = text.replace('include "models/', 'include "' + root + '/')
    out.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (out / name).write_bytes(data)
    (out / "bench.scs").write_bytes(text.encode("utf-8"))


def run(out, co):
    import driver_sweep
    import bc_timing
    case = BASE["cases"][co]
    status = dict(case, mode="mixed", test="fft", corner=co, warm=2, vectors=None,
                  fs_Hz=BASE["fs_Hz"], c_sha256=BASE["files"]["role_c_export.scs"]["sha256"],
                  baseline=BASE["name"], maxstep_ps=60, **driver_sweep.simulate(out, threads=1))
    (out / "run.json").write_text(json.dumps(status, indent=2))
    wave, status = bc_timing.read_psf(out)
    receiver = json.loads((KIT / "bc_receiver.json").read_text())[co]
    timing = bc_timing.analyze(wave, status, receiver, out)
    codes = [int(row["code"]) for row in table(out / "samples.csv")]
    result = fft(codes, case)
    saved = [int(r["code"]) for r in table(EVIDENCE / "samples.csv") if r["corner"] == co]
    result.update(total_uW=timing["total_uW"], capture_ok=timing["capture_ok"],
                  changed_words_vs_archive=sum(x != y for x, y in zip(codes, saved)),
                  counts=status["counts"])
    payload = json.dumps(result, indent=2, allow_nan=False)
    (out / "result.json").write_text(payload + "\n")
    print(payload)
    require(timing["capture_ok"] and not status["counts"][1], "review timing.json and spectre.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="offline verification (default)")
    action.add_argument("--emit", type=Path, help="prepare only, using relative models/ if omitted")
    action.add_argument("--run", type=Path, help="new, empty run path outside tracked files")
    parser.add_argument("--models", type=Path, help="local Spectre model directory")
    parser.add_argument("--corner", choices=BASE["cases"], default="tt")
    args = parser.parse_args()
    if args.run and not (args.models and shutil.which("spectre")):
        parser.error("--run requires --models and spectre on PATH")
    if args.emit or args.run:
        stage((args.emit or args.run).resolve(), args.corner, args.models)
        if args.run:
            run(args.run.resolve(), args.corner)
    else:
        verify()
