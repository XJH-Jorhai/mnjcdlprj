#!/usr/bin/env python3
"""Plot verified full-loop runs with the frozen WO-C-12 reference."""
from argparse import ArgumentParser
import numpy as np
from plot_abc import axis, flush, plt, TEAL, BLUE, RED, INK, MUTED
from opt_a_report import BASE, read, load, col, Path


def plot(folder):
    data=load(folder/'a_metrics.json')
    lookup={(x['case'],x['tag']):x for x in data['reference_fft']+data['runs'] if x['kind']=='fft'}
    f=plt.figure(figsize=(14,9),facecolor='white')
    f.text(.078,.93,'A 采样开关尺寸优化与整机复验',fontsize=22,fontweight='bold')
    f.text(.078,.885,'1.8 V    /    10 MS/s    /    4.53125 MHz    /    64 帧    /    原版 B、C 和 eval 时序',fontsize=12,color=MUTED)
    f.text(.94,.936,'A + B + C',ha='right',fontsize=14,color=TEAL,fontweight='bold')
    a=axis(f,[.083,.578,.38,.216],'A   输出码 ENOB','','ENOB (bit)')
    b=axis(f,[.57,.578,.37,.216],'B   三路平均功耗','','功耗 (µW)')
    a.set_ylim(4.8,8.95)
    a.axhline(7.6,color=MUTED,zorder=1,lw=1.1,ls='--')
    a.text(.49,7.44,'目标 7.6',va='top',ha='center',transform=a.get_yaxis_transform(),fontsize=10,color=MUTED)
    b.set_ylim(0,640)
    for tag,label,clr,dx in [('base','原版',BLUE,-.29),('R06P4','R06P4',TEAL,0),('R06P4W12','R06P4W12',RED,.29)]:
        vr=[lookup[(k,tag)] for k in ('tt','ss')]
        for panel,y,fmt in [(a,[v['adc']['ENOB'] for v in vr],'.3f'),(b,[v['total_uW'] for v in vr],'.1f')]:
            x=np.arange(2)+dx
            panel.set_xlim(-.53,1.53)
            if panel is a:
                panel.scatter(x,y,s=80,color=clr,label=label,zorder=4)
            else:
                panel.bar(x,y,width=.25,color=clr,label=label,zorder=3)
            panel.set_xticks([0,1])
            panel.set_xticklabels(['TT 27 °C','SS 85 °C'])
            for xx,yy in zip(x,y):
                panel.text(xx,yy+(.19 if panel is a else 13),format(yy,fmt),ha='center',color=clr,fontweight='bold',fontsize=10)
    a.legend(loc='lower right',bbox_to_anchor=(1.025,1.02),ncol=3,fontsize=9,borderaxespad=0,columnspacing=1,handletextpad=.3)
    c=axis(f,[.083,.142,.38,.247],'C   SS 第 6 帧低输入侧栅压','相对帧起点 (ns)','VG (V)')
    c.axhspan(.896,.904,color='#a1afc0')
    c.axvspan(20,25,color='#e6eef5')
    c.axvspan(30,35,color='#e6eef5')
    for x,txt in [(22.5,'D7'),(32.5,'D6')]:
        c.text(x,.66,txt,color=MUTED,ha='center')
    for name,clr,style,src in [('原版',BLUE,'-',BASE/'abc_probe_trace.csv'),('R06P4',TEAL,'--',folder/'a_probe_trace.csv'),('R06P4W12',RED,':',folder/'a_probe_trace.csv')]:
        rr=[r for r in read(src) if r['frame']=='6' and r.get('tag',name)==name]
        c.plot(col(rr,'t_ns'),col(rr,'gate_V'),color=clr,ls=style,label=name)
    c.set_xlim(15,40)
    c.set_ylim(-.1,2.45)
    d=axis(f,[.57,.142,.37,.247],'D   高容角连续正满码复位','相对 q1 上升沿 (ns)','正侧顶板 (V)')
    d.axhline(1.8,color=MUTED,lw=1.1,ls=':')
    baseline=[x for x in read(BASE/'abc_reset_trace.csv') if x['case']=='sshi' and x['driver']=='stock' and x['frame']=='0']
    reset=read(folder/'a_reset_trace.csv')
    for tag,label,clr,sty in [('base','原版',BLUE,'-'),('R06P4','R06P4',TEAL,'--'),('R06P4W12','R06P4W12',RED,'-.')]:
        rr=baseline if tag=='base' else [v for v in reset if v['tag']==tag and v['case']=='sshi']
        d.plot(col(rr,'q1_ns'),col(rr,'vtop_p'),color=clr,ls=sty,label=label)
    d.set_xlim(-.5,11.5)
    d.set_ylim(1.65,3.6)
    d.legend(loc='upper right',fontsize=9.5)
    flush(f,folder,'a_switch_results.png','R06P4 将 M_PROT_N 缩至 0.6 µm，M_DRV_P 加宽至 4 µm。W12 进一步将主采样管加宽至 12 µm。D 图原版与 R06P4 曲线接近重合。')


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    plot(p.parse_args().folder)
