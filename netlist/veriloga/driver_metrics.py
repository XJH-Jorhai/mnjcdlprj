#!/usr/bin/env python3
"""Settling and timing measurements on H2b+C transients, in ps/mV."""
from pathlib import Path
import argparse
import csv
import json
import sys

import numpy as np
import bc_timing as bc

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"sim"))
from fft_metrics import compute_fft_metrics


def entry(t, residual, limit):
    # Last entry; threshold must hold through the end of this observation window.
    outside,=np.where(np.abs(residual)>=limit)
    if not outside.size:
        return 0.
    i=outside[-1]
    if i == len(t)-1:
        return None
    target=limit*np.sign(residual[i])
    u=(target-residual[i])/(residual[i+1]-residual[i])
    return float(t[i]-t[0]+u*(t[i+1]-t[i]))


def window(t,w,a,b,key):
    i,j=t.searchsorted([a,b],side="right")
    vals=w[key]
    y=np.r_[np.interp(a,t,vals),vals[i:j],np.interp(b,t,vals)]
    return np.r_[a,t[i:j],b],y


def settle(w,t,status):
    result=[]
    for i in range(status["n"]):
        zero=(status["warm"]+i)*1e5
        a,b=t.searchsorted([zero+3300,zero+33500])
        x,z=t[a:b]-zero,w[a:b]
        def one(name,up,lo,hi):
            mask=(x>=lo)&(x<=hi)
            return bc.only(x[mask],z[name][mask],.9,up)
        def val(key,at):
            return float(np.interp(at,x,z[key]))
        q1=one("clk",True,4000,6000)
        end=one("smp",False,14000,16000)
        ck=one("clk",True,24000,26000)
        # Compare at a quiet point before the next clk fall, outside the H2b kick.
        stop=29700.
        bank="p" if val("outp",ck-100)>.9 else "n"
        side="p" if val("bpp6",q1-250)<.9 else "n"
        keys=["bp"+s+str(k) for s in "pn" for k in range(7)]
        initial=[val(key,q1-250) for key in keys]
        valid=all((v<.007 if key[2]==side else v>1.793) for key,v in zip(keys,initial))
        r,q=window(x,z,q1,end,"vtop_p")
        trace=lambda k:window(x,z,q1,end,k)[1]
        err=(q-trace("vtop_n")-trace("vip")+trace("vin"))*1e3
        reset=1e3*(1.8-np.min([trace(k) for k in keys],axis=0))
        d,v=window(x,z,ck,stop,"vtop_p")
        diff=1e3*(v-window(x,z,ck,stop,"vtop_n")[1])
        # H2b loading and clock feedthrough can cause static errors, report them separately.
        target=1e3*(val("vtop_p",ck-300)-val("vtop_n",ck-300))+(-900 if bank=="p" else 900)
        ref=float(diff[-1])
        bp=window(x,z,ck,stop,"bp"+bank+"6")[1]*1e3
        result.append(dict(frame=i,active=bank,reset_bank=side,full_reset=int(valid),
            clk_q1_to_smp_ps=end-q1,clk_d7_to_pre_ps=stop-ck,
            reset_all7_ps=entry(r,reset,7.),q1_track1_ps=entry(r,err,1.),
            q1_end_mV=abs(float(err[-1])),top_peak_V=float(max(q.max(),trace("vtop_n").max())),
            bp6_7_ps=entry(d,bp,7.),bp6_1_ps=entry(d,bp,1.),
            top7_ps=entry(d,diff-ref,7.),top1_ps=entry(d,diff-ref,1.),
            ideal_step7_ps=entry(d,diff-target,7.),ideal_step1_ps=entry(d,diff-target,1.),
            step_error_mV=ref-target,tail_pp_mV=float(np.ptp(diff[d>=stop-300]))))
    return result


def analyze(run):
    wave,meta=bc.read_psf(run)
    return measured(wave,meta,run)


def measured(wave,meta,run):
    refs=json.loads((HERE/"bc_receiver.json").read_text())
    info=bc.analyze(wave,meta,refs[meta["corner"]],run)
    t=wave["time"]*1e12
    values=settle(wave,t,meta)
    bc.write_csv(run/"settling.csv",values)
    data=list(csv.DictReader((run/"samples.csv").open()))
    codes=[int(row["code"]) for row in data]
    post=[r for r in values if r["full_reset"]]
    settling={}
    for key in values[0]:
        if not key.endswith(("_ps","_mV","_V")):continue
        rows=post if key.startswith(("q1_","reset_")) and meta["stimulus_V"] else values
        passed=[abs(row[key]) for row in rows if row[key] is not None]
        settling[key]=dict(n=len(rows),miss=len(rows)-len(passed),worst=max(passed) if passed else None)
    derived=dict(full_reset_frames=[r["frame"] for r in post],settling=settling,
                 peak_code_error=max(abs(int(row["code"])-int(row["from_held"])) for row in data))
    if meta["m"] and meta["n"]==64:
        fft=compute_fft_metrics(codes,meta["fs_Hz"],meta["m"],"rect")
        derived["fft"]={k:float(fft[k]) for k in ("ENOB","SNDR_dB","SFDR_dB")}
    info.update(derived)
    (run/"summary.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n")
    print(run.name,"sign",info["all"]["polarity_diffs"],"capture",info["capture_ok"],
          "power_uW",round(info["total_uW"],3),"bp6",settling["bp6_7_ps"],flush=True)
    return info


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run",type=Path)
    args=ap.parse_args()
    analyze(args.run.resolve())
