"""Endpoint linearity bounds for a stepped transfer curve with nonuniform input levels."""
import numpy as np
from ac_ladder import KEY


def bracket(inputs,codes):
    """T[k] is the first input producing code >=k. No histogram interpolation."""
    x,y=np.asarray(inputs,float),np.asarray(codes,int)
    assert len(x)==len(y) and np.all(np.isfinite(x)) and np.all(np.diff(x)>0)
    assert np.all((y>=0)&(y<256))
    if np.any(np.diff(y)<0):
        raise ValueError('Non-monotone observed conversion. Do not combine into a static transfer.')
    if y[0]!=0 or y[-1]!=255:
        raise ValueError('Insufficient rail coverage')
    idx=np.searchsorted(y,np.arange(1,256))
    return x[idx-1],x[idx]


def transitions(samples):
    # Endpoint fit spans the first to last observed code transition. Bounds
    # deliberately combine worst allowed edge positions, ignoring correlations
    # in the fitted gain. This can overestimate the interval, never shrink it.
    x=[float(r['x_lsb']) for r in samples]
    words=[int(r['code']) for r in samples]
    faults=sum(int(r['faults']) for r in samples)
    assert all(abs((u-128)*1.8/128-float(s['input_V']))<1e-9 for u,s in zip(x,samples))
    missing=sorted(set(range(256))-set(words))
    inversions=[j for j in range(1,len(words)) if words[j]<words[j-1]]
    result=dict(points=len(samples),missing=missing,nonmonotone=inversions,strobe_faults=faults)
    if inversions or words[0]!=0 or words[-1]!=255:
        result['screen']='fail'
        return result,[]
    l,h=bracket(x,words)
    mid=(l+h)/2
    qlo,qhi=(l[-1]-h[0])/254,(h[-1]-l[0])/254
    qmid=(qlo+qhi)/2
    assert qlo>0
    result.update(lsb_V_nominal=3.6/256,fit_lsb_V=[float(q*3.6/256) for q in [qlo,qhi]],
                  gain_error_pct=[float(100*(1/q-1)) for q in [qhi,qlo]],
                  midswitch_offset_lsb=[float(l[127]-128),float(h[127]-128)],
                  largest_bracket_lsb=float(max(h-l)))
    rows=[]
    for j in range(255):
        a=j/254.
        low=l[j]-(1-a)*h[0]-a*h[-1]
        high=h[j]-(1-a)*l[0]-a*l[-1]
        il,ih=min(low/qlo,low/qhi),max(high/qlo,high/qhi)
        im=(mid[j]-mid[0])/qmid-j
        if j in (0,254):il=im=ih=0.
        # Internal code k spans T[k] ... T[k+1]. Rail codes are clipped.
        if j<254:
            wl=max(0,l[j+1]-h[j])/qhi
            wh=(h[j+1]-l[j])/qlo
            dl,dh=wl-1,wh-1
            dm=(mid[j+1]-mid[j])/qmid-1
        else:
            wl=wh=dl=dh=dm=None
        rows.append(dict(k=j+1,T_lo=l[j],T_hi=h[j],INL_lo=il,INL_mid=im,INL_hi=ih,
                         width_lo=wl,width_hi=wh,DNL_lo=dl,DNL_mid=dm,DNL_hi=dh))
    result.update(key_widths={str(k):[rows[k-1]['width_lo'],rows[k-1]['width_hi']]
                              for k in KEY if 1<=k<=254},
                  rail_widths_nominal_lsb={'0':[l[0],h[0]],'255':[256-h[-1],256-l[-1]]})
    failure=bool(missing or faults)
    uncertain=False
    for label,limit in [('DNL',.5),('INL',1.)]:
        edges=[r for r in rows if r[label+'_lo'] is not None]
        def worst(r):
            return max(abs(r[label+'_lo']),abs(r[label+'_hi']))
        upper=max(edges,key=worst)
        lo=max(max(r[label+'_lo'],-r[label+'_hi'],0.) for r in edges)
        result[label]=dict(worst_bound=worst(upper),k=upper['k'],lower_bound=lo,
                           max_abs_mid=max(abs(r[label+'_mid']) for r in edges),limit=limit)
        if worst(upper)>=limit:uncertain=True
        if lo>=limit:failure=True
    result['screen']='fail' if failure else 'inconclusive' if uncertain else 'pass'
    return result,rows


def refine_edges(rows):
    """Targets for optional reruns. Select both transitions of an uncertain width."""
    todo=set()
    for r in rows:
        k=r['k']
        if max(r['INL_hi'],-r['INL_lo'])>=1:todo.add(k)
        if k<255 and max(r['DNL_hi'],-r['DNL_lo'])>=.5:todo.update((k,k+1))
    return sorted(set(float((rows[k-1]['T_lo']+rows[k-1]['T_hi'])/2) for k in todo))
