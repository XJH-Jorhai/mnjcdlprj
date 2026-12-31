#!/usr/bin/env python3
"""Draw WO-C-12 review figures from the published tables."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from abc_report import col, read

BLUE='#1262a3'
RED='#b64718'
TEAL='#00816e'
INK='#152c42'
MUTED='#496177'
C={'stock':BLUE,'M20':RED}
L={'stock':'原版 8/16 µm','M20':'M20 6/20 µm'}
plt.rcParams.update({'font.family':'sans-serif',
    'font.sans-serif':['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','SimHei','DejaVu Sans'],
    'axes.unicode_minus':False,'font.size':11,'text.color':INK,'axes.labelcolor':INK,
    'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#9fb1c2',
    'xtick.color':MUTED,'ytick.color':MUTED,'axes.axisbelow':True,'legend.frameon':False,
    'lines.linewidth':2.3,'axes.titleweight':'bold','axes.titlesize':13})


def figure(title,subtitle):
    fig=plt.figure(figsize=(14,9),facecolor='white')
    fig.text(.073,.934,title,fontsize=21,fontweight='bold')
    fig.text(.073,.889,subtitle,fontsize=12,color=MUTED)
    fig.text(.94,.94,'WO-C-12',ha='right',color=TEAL,fontweight='bold',fontsize=14)
    return fig


def axis(f,box,title,x,y):
    a=f.add_axes(box)
    a.set_title(title,loc='left',pad=10)
    a.grid(axis='y',color='#dfE6ee',lw=.8)
    a.set_xlabel(x,labelpad=5)
    a.set_ylabel(y,labelpad=5)
    return a


def flush(fig,folder,name,note):
    fig.text(.073,.023,note,color=MUTED,fontsize=10)
    fig.savefig(folder/name,dpi=175,facecolor='white')
    plt.close(fig)


def reset(folder):
    rows=read(folder/'abc_reset_trace.csv')
    q=read(folder/'abc_reset.csv')
    f=figure('满码连续采样时的七路集中复位','SS 85 °C   /   高容角 ss_mim   /   1.8 V   /   原时序   /   正侧连续满码 F0')
    a=axis(f,[.082,.575,.855,.227],'A   顶板过冲与恢复','相对 q1 时钟上升沿 (ns)','正侧顶板 (V)')
    b=axis(f,[.082,.145,.378,.26],'B   七路中恢复最慢的底板','相对 q1 时钟上升沿 (ns)','最低底板电压 (V)')
    c=axis(f,[.567,.145,.37,.26],'C   顶板差分跟踪误差','相对 q1 时钟上升沿 (ns)','绝对值 (mV)')
    for k,color in C.items():
        r=[x for x in rows if x['case']=='sshi' and x['driver']==k]
        ref=next(x for x in q if x['case']=='sshi' and x['driver']==k and x['frame']=='0' and x['delay_ps']=='0')
        t=col(r,'q1_ns')
        y=col(r,'vtop_p')
        end=float(ref['q1_window_ps'])/1000
        style='-' if k=='stock' else (0,(4,2))
        a.plot(t,y,ls=style,color=color,label='{}    {:.3f} V'.format(L[k],float(ref['peak_V'])))
        b.plot(t,np.min([col(r,'bp%d'%j) for j in range(7)],axis=0),ls=style,color=color)
        err=abs((y-col(r,'vtop_n'))-(col(r,'vip')-col(r,'vin')))*1000
        c.plot(t,err,ls=style,color=color)
        for ax,target in [(b,float(ref['min_bp_smp_V_20ps'])),(c,abs(float(ref['track_end_mV'])))]:
            ax.scatter([end],[target],s=45,color=color,edgecolors='white',zorder=4)
    a.set(xlim=(-.4,14.5),ylim=(1.6,3.68))
    a.axhline(1.8,lw=1,color=TEAL,ls=':')
    a.legend(loc='upper center',bbox_to_anchor=(.485,1.0),ncol=2,fontsize=11)
    b.set(xlim=(8.5,12.2),ylim=(1.772,1.801))
    b.axhline(1.793,ls=':',color=TEAL,lw=1.5)
    b.text(8.6,1.7938,'1.793 V',color=TEAL)
    c.set(xlim=(8.5,14.7),ylim=(0,60))
    c.axhline(7.03125,ls=':',color=TEAL,lw=1.5)
    c.text(8.58,3.,'半 LSB',color=TEAL,fontsize=10)
    for ax in (a,b,c):
        ax.axvline(end,color=MUTED,lw=1,ls='--')
        ax.text(end-.08,.74 if ax==a else .90,'SMP ↓',transform=ax.get_xaxis_transform(),
                ha='right',color=MUTED,fontsize=10)
    for ax in (a,c):
        ax.axvspan(12,12.5,color='#e5eef5',zorder=-1)
        ax.text(12.25,.66 if ax==a else .90,'PRE ↑',transform=ax.get_xaxis_transform(),ha='center',fontsize=10)
    flush(f,folder,'abc_reset.png','实线为原版，虚线为 M20。曲线以 20 ps 间隔重采样，峰值与 SMP 时限判定使用原始仿真步点。图示为 F0，跨帧最坏值见表。')


def distortion(folder):
    rows=read(folder/'abc_tracking.csv')
    gates=read(folder/'abc_gate.csv')
    runs=json.loads((folder/'abc_metrics.json').read_text())['runs']
    f=figure('从采样跟踪到 D7 判决前的差分失真','SS 85 °C   /   典型 MIM   /   10 MS/s   /   4.53125 MHz   /   64 帧   /   原时序')
    a=axis(f,[.082,.575,.855,.227],'A   每个帧内时刻分别对 64 帧顶板差分做 FFT','相对帧起点 (ns)','差分 SFDR (dB)')
    b=axis(f,[.082,.145,.378,.26],'B   D7 前的主要谐波  ·  原版','谐波次数','相对基波 (dBc)')
    c=axis(f,[.567,.145,.37,.26],'C   低输入侧在 D7 窗口内的变化  ·  原版','外部输入变化 (mV)','顶板变化 (mV)')
    for k in C:
        r=[x for x in rows if x['case']=='ss' and x['driver']==k]
        a.plot(col(r,'phase_ns'),col(r,'SFDR_dB'),color=C[k],label=L[k],ls='-' if k=='stock' else (0,(4,2)))
    a.set(xlim=(14.5,19.8),ylim=(39,110))
    a.set_xticks(np.arange(14.5,20,.5))
    a.axvspan(17,17.5,color='#e5eef5',zorder=-1)
    a.text(17.25,94,'PRE ↑',color=MUTED,ha='center')
    a.axvline(15.207,ls='--',color=MUTED,lw=1)
    a.text(15.16,45,'SMP ↓',ha='right',color=MUTED)
    a.axvline(19.7,ls='--',color=MUTED,lw=1)
    a.text(19.65,63,'D7 前',ha='right',color=MUTED)
    a.legend(loc='upper right',bbox_to_anchor=(.94,1))
    ref=next(v for v in runs if v['case']=='ss' and v['kind']=='fft' and v['driver']=='stock' and v['delay_ps']==0)
    x=np.arange(3)
    for j,(k,label,color) in enumerate([('hold_p_V','正侧单端',BLUE),('hold_diff_V','差分',TEAL)]):
        vals=np.array([ref['analog'][k]['H%d_dBc'%n] for n in [2,3,5]])
        centres=x+(j-.5)*.37
        b.bar(centres,vals+140,bottom=-140,width=.33,color=color,label=label)
        for cx,val in zip(centres,vals):
            b.text(cx,val+1.8,'%.1f'%val,ha='center',fontsize=9.5,color=color)
    b.set(ylim=(-140,0),xticks=x)
    b.set_xticklabels(['H2','H3','H5'])
    b.legend(ncol=2,loc='upper center',fontsize=10)
    g=[x for x in gates if x['case']=='ss' and x['driver']=='stock']
    high=(col(g,'vg_D7_V')-col(g,'vtop_D7_V'))>.9
    for mask,colr,label in [(~high,BLUE,'其余'),(high,RED,'VG - VTOP > 0.9 V')]:
        c.scatter(col(g,'din_mV')[mask],col(g,'dtop_mV')[mask],s=39,c=colr,
                  label='{}  ({})'.format(label,int(mask.sum())),alpha=.86,edgecolors='white',lw=.6)
    c.axhline(0,color=MUTED,ls=':',lw=1)
    c.set_ylim(-36,43)
    c.legend(loc='upper center',fontsize=9.5,ncol=2)
    flush(f,folder,'abc_distortion.png','C 图取 19.70 至 24.95 ns。用 19.70 ns 的栅压与顶板之差分组，0.9 V 仅作诊断标记。频谱均来自未校正数据。')


def gate(folder):
    rows=read(folder/'abc_probe_trace.csv')
    f=figure('低输入侧采样管的关断时间','SS 85 °C   /   典型 MIM   /   原版驱动与原时序   /   步长上限 10 ps   /   帧编号从 0 开始')
    a=axis(f,[.082,.575,.855,.227],'A   主采样管的栅极电压','相对帧起点 (ns)','VG (V)')
    b=axis(f,[.082,.145,.378,.26],'B   F6 输入与顶板  ·  正侧','相对帧起点 (ns)','电压 (mV)')
    c=axis(f,[.567,.145,.37,.26],'C   输入源向前端提供的电流','相对帧起点 (ns)','端口电流 (µA)')
    def data(idx):
        return [r for r in rows if r['frame']==str(idx)]
    for idx,color in [(0,TEAL),(5,BLUE),(6,RED)]:
        r=data(idx)
        ns=col(r,'t_ns')
        a.plot(ns,col(r,'gate_V'),color=color,label='F%d'%idx,ls='--' if idx==5 else '-')
        region=(ns>=22)&(ns<=24.8)
        c.plot(ns[region],col(r,'port_uA')[region],color=color,label='F%d'%idx)
    a.set_xlim(15,40)
    a.set_ylim(-.2,3.35)
    a.axhline(.9,lw=1,color=MUTED,ls=':')
    for left,label in [(20,'D7'),(30,'D6')]:
        a.axvspan(left,left+5,color='#e5eef5',zorder=-1)
        a.text(left+2.5,2.78,label+' 判决窗',ha='center',color=MUTED)
    a.axvspan(17,17.5,color='#f8e6d1',zorder=-1)
    a.text(17.25,2.78,'PRE ↑',ha='center',color=RED)
    a.legend(loc='upper right')
    b.plot(ns,col(data(6),'in_V')*1000,label='外部输入',color=BLUE)
    b.plot(ns,col(data(6),'top_V')*1000,label='顶板',color=RED)
    b.set_xlim(19.65,24.98)
    b.set_ylim(0,60)
    b.legend(ncol=2,loc='upper right',fontsize=10)
    c.set_xlim(22,24.8)
    c.axhline(0,lw=1,color=MUTED,ls=':')
    c.margins(y=.28)
    c.legend(loc='upper right',ncol=3,fontsize=10)
    flush(f,folder,'abc_gate.png','各帧按 D7 前电压选低侧。B 图覆盖 D7 前至捕获前，C 图选取远离时钟沿的 22.0–24.8 ns。曲线显示信号源总电流。')


def comparison(folder):
    metrics=json.loads((folder/'abc_metrics.json').read_text(encoding='utf-8'))
    fft={(v['case'],v['driver'],v['delay_ps']):v for v in metrics['runs'] if v['kind']=='fft'}
    if len(fft)!=8:
        return
    rows=read(folder/'abc_samples.csv')
    f=figure('驱动尺寸和判决时刻对整机精度的影响',
             '10 MS/s   /   输入 4.53125 MHz   /   99% 满幅   /   64 帧   /   典型 MIM')
    a=axis(f,[.082,.589,.855,.222],'A   输出码实测 ENOB','','ENOB (bit)')
    modes=[('stock',0),('stock',250),('M20',0),('M20',250)]
    a.set_ylim(5.05,7.97)
    a.set_xlim(-.52,3.52)
    a.axhline(7.6,ls='--',color=MUTED,lw=1.25)
    a.text(3.46,7.69,'前仿目标 7.6 bit',ha='right',color=MUTED,fontsize=10)
    a.set_xticks(np.arange(4))
    a.set_xticklabels(['原版   /   原时序','原版   /   +250 ps','M20   /   原时序','M20   /   +250 ps'])
    for k,label,color,offset in [('tt','TT 27 °C',BLUE,-.085),('ss','SS 85 °C',TEAL,.085)]:
        vals=[fft[(k,driver,delay)]['adc']['ENOB'] for driver,delay in modes]
        xs=np.arange(4)+offset
        a.scatter(xs,vals,color=color,s=70,label=label,zorder=5)
        for x,y in zip(xs,vals):
            a.text(x,y+.16,f'{y:.3f}',ha='center',color=color,fontweight='bold')
    a.legend(loc='lower left',ncol=2,bbox_to_anchor=(.54,1.02),borderaxespad=0,fontsize=10)
    for i,(k,label) in enumerate([('tt','B   TT 27 °C'),('ss','C   SS 85 °C')]):
        b=axis(f,[.082+.485*i,.147,.37,.262],label+'   /   原版，原时序','帧编号','码差 (LSB)')
        s=[x for x in rows if (x['kind'],x['case'],x['driver'],x['delay_ps'])==('fft',k,'stock','0')]
        x=col(s,'frame')
        err=col(s,'code_minus_D7_ideal')
        flag=col(s,'high_gate')>.5
        b.axhline(0,color=MUTED,lw=.85)
        b.set_xlim(-1.5,64.5)
        b.set_ylim(-5.95,7.8)
        b.set_yticks([-5,-3,-1,0,1,3,5])
        for mask,color,txt in [(~flag,BLUE,'其余'),(flag,RED,'高栅压')]:
            b.scatter(x[mask],err[mask],s=32,color=color,edgecolor='white',lw=.55,zorder=4,
                      label=f'{txt} ({mask.sum()})')
        b.legend(loc='upper center',ncol=2,fontsize=10,columnspacing=1.25,handletextpad=.3)
    flush(f,folder,'abc_comparison.png',
          '码差为实际输出减去 19.7 ns 顶板差分的理想量化码。高栅压标记表示当时至少一侧 VG − VTOP > 0.9 V。')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    options=p.parse_args()
    comparison(options.folder)
    reset(options.folder)
    distortion(options.folder)
    if (options.folder/'abc_probe_trace.csv').is_file():
        gate(options.folder)
