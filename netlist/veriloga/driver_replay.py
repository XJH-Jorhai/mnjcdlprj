#!/usr/bin/env python3
"""Replay WO-C-10 discordant inputs with fixed previous SAR decisions.

Diagnostic ONLY. This isolates the sign response of H2b + CDAC from trajectory
changes in a full conversion. It cannot count newly discordant conversions.
"""
import argparse
import csv
import json
import os
import shutil
from pathlib import Path

import numpy as np
import driver_sweep as sweep
from driver_sweep import HERE, base, run_bc
from export_samples import points

SOURCE = HERE.parents[1]/"docs"/"assets"/"role_c"/"bc_beats.csv"


def stimuli(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    for key,(corner,m,cu) in sorted(sweep.TESTS.items()):
        case = "fft_%s_m%d_%d" % (corner,m,round(100*cu))
        obs = [r for r in rows if r["case"] == case]
        assert len(obs) == 512
        vectors = []
        for f in range(64):
            previous = {}
            for j,r in enumerate(obs[8*f:8*f+8]):
                assert int(r["frame"]) == f and int(r["bit"]) == 7-j
                if int(r["polarity_diff"]):
                    cm = float(r["pre_cm_V"])
                    half = float(r["pre_mV"])*.0005
                    v = dict(ip=cm+half, inn=cm-half)
                    for s,state in (("p",1),("n",0)):
                        for k in range(6,-1,-1):
                            v["s"+s+str(k)] = 1.8*int(previous.get(k) == state)
                    vectors.append((f,7-j,r,v))
                previous[6-j] = int(r["sr"])
        yield key,corner,cu,vectors


def pwl(node, values):
    knots = [(0,values[0])]
    for i,x in enumerate(values[1:],1):
        if x != knots[-1][1]:
            knots.extend([(20*i+.35,knots[-1][1]),(20*i+.45,x)])
    return "V{0} ({0} 0) vsource type=pwl wave=[{1}]".format(
        node," ".join("%.9gn %.15g"%item for item in knots))


def make(run,corner,cu,vectors,tags,models):
    run.mkdir()
    shutil.copyfile(str(HERE/"sw_ideal.va"),str(run/"sw_ideal.va"))
    (run/"h2b.scs").write_bytes(run_bc.B.read_bytes())
    native = (HERE/"role_c_export.scs").read_text()
    nor = "subckt nor2 "+native.split("subckt nor2 ")[1].split("ends nor2")[0]+"ends nor2"
    includes = base.find_models(models,corner)
    mom = Path(includes[0].split('"')[1]).parent/"cor_fmom.scs"
    lines = ["simulator lang=spectre"] + includes + [
        'include "{}" section={}_fmom'.format(mom,corner),
        'include "h2b.scs"', 'ahdl_include "sw_ideal.va"', nor,
        "Vdd (hi 0) vsource dc=1.8",
        "Vclk (clk 0) vsource type=pulse val0=1.8 val1=0 delay=14.95n rise=100p fall=100p width=4.9n period=20n",
        "Vgate (gate 0) vsource type=pulse val0=1.8 val1=0 delay=13.95n rise=100p fall=100p width=6.1n period=20n",
        "opt options temp=%d tnom=27 reltol=1e-4 vabstol=0.1u iabstol=1p gmin=1e-15 gmindc=1e-15" % base.TEMPERATURE[corner],
        "saveOptions options save=selected"]
    seq = [v for f,bit,r,v in vectors]
    for node in sorted(seq[0]):
        lines.append(pwl(node,[v[node] for v in seq]))
    # Ideal rails, gate waveforms and sampled setpoints are common. Floating
    # plates, driver outputs, NOR2, H2b and SR load are independent for each tag.
    for idx,tag in enumerate(tags):
        cell = "drive%d" % idx
        p = "z%d" % idx
        lines.append(sweep.resize(tag).replace("cdac_drv_7b",cell))
        lines += [line.replace("@",p) for line in (
            "X@eval (0 clk @ev hi 0) nor2",
            "X@b (0 hi @ev @on @op @tn @tp) strong_arm_comp_buf",
            "C@srp (@op 0) capacitor c=44f", "C@srn (@on 0) capacitor c=42f",
            "X@sp (ip @tp gate hi 0) bootstrapped_sw ron=1",
            "X@sn (inn @tn gate hi 0) bootstrapped_sw ron=1",
            "save @tp @tn @op @on @ev X@b.raw_p X@b.raw_n")]
        for side in "pn":
            signals = " ".join("s"+side+str(k) for k in range(6,-1,-1))
            bottom = " ".join(p+"b"+side+str(k) for k in range(6,-1,-1))
            lines.append("X%sd%s (%s %s hi 0) %s" % (p,side,signals,bottom,cell))
            for k in range(7):
                lines.append("C{0}{1}{2} ({0}t{1} {0}b{1}{2}) capacitor c={3}f".format(p,side,k,cu*(2**k)))
            lines.append("C{0}{1}term ({0}t{1} hi) capacitor c={2}f".format(p,side,cu))
    lines.append("tran tran stop=%dn maxstep=150p method=gear2only errpreset=moderate" % (20*len(seq)))
    (run/"bench.scs").write_text("\n".join(lines)+"\n")


def measure(data,idx,tag,case,vectors):
    fields = "time tp tn op on ev Xb.raw_p Xb.raw_n".split()
    p = "z%d" % idx
    keys = ["time"]+[p+k for k in fields[1:6]]+["X"+p+"b.raw_"+side for side in "pn"]
    a = np.array([[s[k] for k in keys] for s in data])
    t = a[:,0]*1e9
    result = []
    for i,(frame,bit,r,v) in enumerate(vectors):
        f = 20*i
        def at(k,u):
            return float(np.interp(f+u,t,a[:,fields.index(k)]))
        pre = (at("tp",14.7)-at("tn",14.7))*1e3
        cm = (at("tp",14.7)+at("tn",14.7))*500
        err = pre-float(r["pre_mV"])
        cmerr = cm-1e3*float(r["pre_cm_V"])
        sel = (t >= f+14.7) & (t <= f+19.95)
        delta = (a[sel,1]-a[sel,2])*1e3-pre
        op,on = at("op",19.95),at("on",19.95)
        rawp,rawn = at("Xb.raw_p",19.95),at("Xb.raw_n",19.95)
        ok = (max(abs(err),abs(cmerr)) < .02 and at("ev",14.7)<.18 and at("ev",19.95)>1.62
              and max(at("Xb.raw_p",14.7),at("Xb.raw_n",14.7))<.18
              and min(op,on)<.18 and max(op,on)>1.62 and (rawp>rawn)==(op>on)
              and (pre>=0)==(float(r["pre_mV"])>=0))
        result.append(dict(tag=tag,case=case,frame=frame,bit=bit,pre_mV=pre,
                           original_pre_mV=float(r["pre_mV"]),delta_pre_mV=err,delta_cm_mV=cmerr,
                           peak_mV=delta[np.argmax(abs(delta))],op=int(op>on),
                           old_sr=int(r["sr"]),diff=int((op>on)!=(float(r["pre_mV"])>=0)),valid=int(ok)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--sizes",nargs="+",choices=sorted(sweep.SIZES),default=sorted(sweep.SIZES))
    parser.add_argument("--models",default=os.environ.get("SAR_MODELS"))
    parser.add_argument("--source",type=Path,default=SOURCE)
    parser.add_argument("--threads",type=int,default=1)
    args = parser.parse_args()
    os.umask(0o077)
    base.require(sweep.hashlib.sha256(run_bc.B.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                 ==run_bc.B_HASH,"Unexpected H2b netlist")
    root = args.output.resolve()
    root.mkdir(exist_ok=True,parents=True)
    for case,corner,cu,vec in stimuli(args.source):
        run = root/case
        make(run,corner,cu,vec,args.sizes,args.models)
        info = sweep.simulate(run,args.threads)
        info["sizes"] = args.sizes
        (run/"run.json").write_text(json.dumps(info))
        data = list(points(run/"psf"/"tran.tran.tran"))
        rows = []
        for idx,tag in enumerate(args.sizes):
            part = measure(data,idx,tag,case,vec)
            rows.extend(part)
            print(case,tag,len(part),sum(r["diff"] for r in part),sum(1-r["valid"] for r in part),flush=True)
        with (run/"review.csv").open("w",newline="") as f:
            w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
