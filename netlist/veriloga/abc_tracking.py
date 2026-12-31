#!/usr/bin/env python3
"""Time equivalent of 64 coherent samples at uniform offsets from the nominal frame."""
from pathlib import Path
from argparse import ArgumentParser
import numpy as np
import bc_timing as bc


def trajectory(run):
    w, meta = bc.read_psf(run)
    assert (meta['n'],meta['m'],meta['kind']) == (64,29,'fft')
    t = w['time']*1e9
    starts = (meta['warm']+np.arange(64))*100.
    ph = 2*np.pi*np.arange(64)*29/64
    ref = np.column_stack((np.ones(64),np.sin(ph),np.cos(ph)))
    offsets = np.arange(14500,19701,25)/1000.
    times = starts[None,:]+offsets[:,None]
    def read(k):
        return np.interp(times.ravel(),t,w[k]).reshape(times.shape)
    p,n = read('vtop_p'),read('vtop_n')
    vp,vn = read('vip'),read('vin')
    g = read('Xswp.VG')-p
    read_smp,read_pre=read("smp"),read("pre")
    rows=[]
    for j,u in enumerate(offsets):
        y = p[j]-n[j]
        coef = np.linalg.lstsq(ref,y,rcond=-1)[0]
        error = y-ref.dot(coef)
        spec = abs(np.fft.rfft(y-y.mean()))
        spec[-1] *= np.sqrt(2)
        pk=spec[29]
        spec[0]=spec[29]=0
        rows.append(dict(phase_ns=u,smp_V=np.mean(read_smp[j]),pre_V=np.mean(read_pre[j]),
                         vgs_p_min_V=np.min(g[j]),vgs_p_median_V=np.median(g[j]),vgs_p_max_V=np.max(g[j]),
                         peak_V=np.hypot(*coef[1:]),residual_rms_mV=1e3*np.std(error),
                         residual_peak_mV=1e3*max(abs(error)),residual_frame=np.argmax(abs(error)),
                         error_to_in_rms_mV=1e3*np.sqrt(np.mean((y-vp[j]+vn[j])**2)),
                         SFDR_dB=20*np.log10(pk/spec.max()),spur_bin=np.argmax(spec),
                         H3_dBc=20*np.log10(spec[23]/pk),H5_dBc=20*np.log10(spec[17]/pk)))
    bc.write_csv(run/'track.csv',rows)
    # Choose the side closest to the lower rail in each frame. Report voltages,
    # not a model-independent MOS conduction threshold.
    windows=[]
    for frame,start in enumerate(starts):
        side='p' if p[-1,frame]<n[-1,frame] else 'n'
        a,b=t.searchsorted([start+14,start+94.9])
        tx=t[a:b]-start
        val=lambda k,at:float(np.interp(at,tx,w[k][a:b]))
        gate='Xsw'+side+'.VG'
        top='vtop_'+side
        vg=w[gate][a:b]
        hits=bc.edges(tx,vg,.9,False)
        before=val(top,19.7)
        capture=val(top,24.95)
        ip=val('vi'+side,19.7)
        ic=val('vi'+side,24.95)
        windows.append(dict(frame=frame,side=side,vg_off_ns=float(hits[0]) if len(hits) else None,
            vg_D7_V=val(gate,19.7),vtop_D7_V=before,vin_D7_V=ip,
            vg_capture_V=val(gate,24.95),vtop_capture_V=capture,vin_capture_V=ic,
            dtop_mV=(capture-before)*1000,din_mV=(ic-ip)*1000,
            vg_D6_V=val(gate,29.7),vg_D0_V=val(gate,89.7)))
    bc.write_csv(run/'gate.csv',windows)
    print(run, rows[-1]['SFDR_dB'],flush=True)


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('runs',type=Path,nargs='+')
    for folder in parser.parse_args().runs:
        trajectory(folder)
