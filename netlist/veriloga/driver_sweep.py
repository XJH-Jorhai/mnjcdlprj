#!/usr/bin/env python3
"""WO-C-11: private, geometry-consistent driver variants and unloaded Zout measurements."""
from pathlib import Path
from types import SimpleNamespace
import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time

import run_closedloop as base
import run_bc

HERE = Path(__file__).resolve().parent
# 64 unit branch widths (um). Other bits follow the same binary taper.
SIZES = {
    "stock": (8.,16.), "P20": (8.,20.), "P24": (8.,24.), "P28": (8.,28.),
    "P32": (8.,32.), "N65": (6.5,16.), "N55": (5.5,16.), "N50": (5.,16.),
    "N45": (4.5,16.), "M18": (6.,18.), "M20": (6.,20.), "M22": (6.,22.),
    "M24": (6.,24.), "P36": (8.,36.), "N40": (4.,16.),
    "B18": (5.,18.), "B19": (5.,19.), "B20": (5.,20.),
}
TESTS = {"tt29":("tt",29,35.6), "ss29":("ss",29,35.6), "ff29":("ff",29,35.6),
         "tt19":("tt",19,35.6), "sshi":("ss",29,40.87)}
# First four recorded frames use both extreme codes, with same/opposite previous polarity.
# Other setpoints replay representative held voltages, not the original sine histories.
FULL = 1.8-1.8/256
STEPS = [FULL,FULL,FULL,-FULL,-FULL,FULL, -1.7386745813,1.7769422250,-.475932803,
         1.2899962322,-1.4571950846,1.6921066969,1.1633084979,-1.1633084979]


def widths(tag):
    n,p = SIZES[tag]
    def grid(x):
        return math.floor(x*200+.5)/200.
    mn = [grid(max(.60,n*2.**(k-6))) for k in range(7)]
    floor = 2.35 if tag.startswith("B") else 1.5
    mp = [grid(max(floor,p*2.**(k-6))) for k in range(7)]
    return {"N":mn, "P":mp}


def resize(tag):
    """Return only a private replacement driver. Same terminals, L, diffusion length and multiplicity."""
    frozen = (HERE/"role_c_export.scs").read_bytes().replace(b"\r\n",b"\n")
    base.require(hashlib.sha256(frozen).hexdigest()==base.EXPECTED, "Unexpected C input")
    driver = frozen.decode("ascii").split("subckt cdac_drv_7b ")[1].split("ends cdac_drv_7b")[0]
    lines = driver.strip().splitlines()
    base.require(len(lines)==15, "Expected 14 MOS")
    w = widths(tag)
    for idx in range(1,len(lines)):
        line = lines[idx]
        m = re.match(r"^M([NP])([0-6]) .+ l=180n w=([0-9.eE+-]+)([nu]) ",line)
        base.require(m is not None, "Port or channel length changed")
        pol,k=m.group(1),int(m.group(2))
        old=float(m.group(3))*(.001 if m.group(4)=="n" else 1.)
        base.require(abs(old-widths("stock")[pol][k])<1e-10,"Baseline transistor width changed")
        x=w[pol][k]
        if x==old:
            continue
        params={"w":x*1e-6, "ad":x*.48e-12,"as":x*.48e-12,
                "pd":(2*x+.96)*1e-6,"ps":(2*x+.96)*1e-6,"nrd":.27/x,"nrs":.27/x}
        for key,val in params.items():
            line,count=re.subn(r"\b"+key+r"=\S+",key+"={:.13g}".format(val),line)
            base.require(count==1, "Unexpected diffusion parameter")
        lines[idx]=line
    return "subckt cdac_drv_7b "+"\n".join(lines)+"\nends cdac_drv_7b\n"


def include_driver(run,tag):
    # base.prepare checks and creates an exact LF-normalised local copy.
    # The original file in the repository is never opened for writing.
    target=run/"role_c_export.scs"
    text=target.read_text()
    prefix,body=text.split("subckt cdac_drv_7b ")
    base.require(body.strip().endswith("ends cdac_drv_7b"),"Unexpected trailing subckt")
    if tag!="stock":
        target.write_text(prefix+resize(tag))
    return hashlib.sha256(target.read_bytes()).hexdigest()


def simulate(run, threads=2, aps=True):
    cmd=[shutil.which("spectre"),"-64","bench.scs","-format","psfascii","-raw","psf","+log","spectre.log"]
    if aps:
        cmd+=["+aps","+mt="+str(threads)]
    start=time.monotonic()
    with (run/"console.txt").open("wb") as f:
        rc=subprocess.call(cmd,cwd=str(run),stdout=f,stderr=subprocess.STDOUT)
    log=run/"spectre.log"
    txt=(log if log.exists() else run/"console.txt").read_text(errors="replace")
    m=re.search(r"(?i)spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?",txt)
    mos=re.search(r"(?im)^\s*bsim4\s+(\d+)",txt)
    info=dict(counts=list(map(int,m.groups())) if m else None, exit_code=rc,
              bsim4=int(mos.group(1)) if mos else None,elapsed_s=round(time.monotonic()-start,2))
    print(run.name,info,flush=True)
    base.require(not rc and m and int(m.group(1))==0,"See "+str(log))
    return info


def zout(root,corner,tags,models):
    """Small-signal complex Z at the high and low rails. Zero external load, gate and body AC grounded."""
    folder=root/("z_"+corner)
    folder.mkdir()
    lines=["simulator lang=spectre"]+base.find_models(models,corner)
    lines+=["VH (hi 0) vsource dc=1.8","opt options temp=%d tnom=27 reltol=1e-5 vabstol=1n iabstol=1p"%base.TEMPERATURE[corner]]
    probes={}
    for i,tag in enumerate(tags):
        cell="drive%d"%i
        lines.append(resize(tag).replace("cdac_drv_7b",cell))
        for state,drive in (("N","hi"),("P","0")):
            pins=[]
            for k in range(6,-1,-1):
                pin="z%d%s%d"%(i,state,k)
                pins.append(pin)
                # A 1 A AC source linearised at DC=0 gives the impedance directly.
                lines.append("I%s (0 %s) isource dc=0 mag=1"%(pin,pin))
                probes[pin]=(tag,state,k)
            lines.append("X%s%d (%s %s hi 0) %s"%(state,i," ".join([drive]*7)," ".join(pins),cell))
    lines+=["saveOptions options save=selected", "save "+" ".join(sorted(probes)),
            "zac ac values=[1 100M 1G 3G 5G]"]
    (folder/"bench.scs").write_text("\n".join(lines)+"\n")
    info=simulate(folder,aps=False)
    (folder/"run.json").write_text(json.dumps(info))
    raw=next((folder/"psf").glob("zac.*"))
    rows=[]
    for line in raw.read_text().split("\nVALUE\n",1)[1].splitlines():
        pieces=line.replace("("," ").replace(")"," ").replace(","," ").replace('"','').split()
        if not pieces:
            continue
        if pieces[0] in ("freq","frequency"):
            hz=float(pieces[1])
        if pieces[0] in probes:
            tag,state,k=probes[pieces[0]]
            z=complex(float(pieces[1]),float(pieces[2]))
            rows.append(dict(tag=tag,corner=corner,state=state,bit=k,width_um=widths(tag)[state][k],
                             freq_Hz=hz,real_ohm=z.real,imag_ohm=z.imag,mag_ohm=abs(z)))
    base.require(len(rows)==5*len(probes) and all(row["real_ohm"]>0 for row in rows),"Check AC PSF")
    with (folder/"z.csv").open("w",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        out.writeheader()
        out.writerows(rows)

def stimulus(values):
    lines=[]
    for node,sgn in (("vip",1),("vin",-1)):
        wave=[(0,.9+sgn*values[0]/2)]
        for i,d in enumerate(values[1:]):
            wave.extend([(i*100+95.5,wave[-1][1]),(i*100+96.5,.9+sgn*d/2)])
        data=" ".join("%.1fn %.14g"%pair for pair in wave)
        lines.append("%s (%s agnd) vsource type=pwl wave=[%s]"%(node.upper(),node,data))
    return "\n".join(lines)


def transient(root,tag,test,models,threads):
    # Screen and stress do not contribute to FFT or average power comparisons.
    mode,_,case=test.partition("_")
    corner,m,cu=TESTS[case]
    prefix={"screen":STEPS, "stress":STEPS[:6]}.get(mode)
    n=len(prefix)-base.WARM if prefix else (6 if mode=="probe" else 64)
    run=root/(tag+"_"+test)
    run.mkdir()
    step={"screen":40,"stress":10,"fft":80,"fine":10,"probe":10}[mode]
    args=SimpleNamespace(corner=corner,mom=corner,test="fft",models=models,
                         b_netlist=run_bc.B,b_sha256=run_bc.B_HASH,fs=1e7,step_ps=step,
                         cu=cu*1e-15,n=n,m=m,fine=(step==10),isolate=False,
                         stiff_bp=False,prefix_frames=n if mode=="probe" else None,tone_n=64)
    bsha=run_bc.prepare(args,run)
    actual=include_driver(run,tag)
    if prefix:
        path=run/"bench.scs"
        path.write_text(base.replace_block(path.read_text(),"STIMULUS",stimulus(prefix)))
    status=dict(mode="mixed",test="fft",driver_tag=tag,condition=test,corner=corner,mom=corner,
                temperature_C=base.TEMPERATURE[corner],fs_Hz=args.fs,f_clk_Hz=1e8,n=n,
                m=m if not prefix else 0,fin_Hz=1e7*m/64 if not prefix else 0.,
                warm=base.WARM, cu_F=args.cu,maxstep_ps=step,reltol=1e-4 if step==10 else 5e-4,
                b_sha256=bsha,c_sha256=base.EXPECTED,variant_sha256=actual,
                engine="Spectre APS",vectors=None,widths_um=widths(tag),stimulus_V=prefix)
    status.update(simulate(run,threads))
    base.require(status["bsim4"]==1191,"Unexpected transistor count")
    (run/"run.json").write_text(json.dumps(status,indent=2)+"\n")
    return run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["z","tran"])
    p.add_argument("--models",default=os.environ.get("SAR_MODELS"))
    p.add_argument("--output",type=Path,required=True,help="New or empty experiment directory")
    p.add_argument("--sizes",nargs="+",choices=sorted(SIZES),default=sorted(SIZES))
    p.add_argument("--corners",nargs="+",choices=["tt","ss","ff"],default=["tt","ss","ff"])
    p.add_argument("--tests",nargs="+",default=["screen_tt29"],
                   help="{screen,stress,fft,probe,fine}_{tt29,tt19,ss29,ff29,sshi}")
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--simulate-only",action="store_true")
    args=p.parse_args()
    os.umask(0o077)
    out=args.output.expanduser().resolve()
    out.mkdir(exist_ok=True,parents=True)
    if args.action=="z":
        for corner in args.corners:
            zout(out,corner,args.sizes,args.models)
    else:
        for test in args.tests:
            for tag in args.sizes:
                run=transient(out,tag,test,args.models,args.threads)
                if not args.simulate_only:
                    from driver_metrics import analyze
                    analyze(run)


if __name__=="__main__":
    main()
