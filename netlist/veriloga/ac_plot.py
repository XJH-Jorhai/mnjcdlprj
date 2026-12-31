#!/usr/bin/env python3
"""Render review plots using only the published measurements."""
from argparse import ArgumentParser
from pathlib import Path
import json
import numpy as np
from ac_report import read, vals
from plot_abc import plt, axis, flush, INK, BLUE, RED, TEAL, MUTED
from driver_metrics import compute_fft_metrics

CASES=[('tt','TT 27°C',BLUE),('ss','SS 85°C',RED),('ff','FF 27°C',TEAL)]
VARIANTS=[('orig_reset_stock_r0','原 A + 原驱动','#808c9a'),
          ('hi_reset_stock_r0','优化 A + 原驱动',BLUE),('hi_reset_M20_r0','优化 A + M20',RED)]
BOXES=[[.08,.58,.39,.242],[.572,.58,.39,.242],[.08,.147,.39,.245],[.572,.147,.39,.245]]


def figure(title,subtitle):
    f=plt.figure(figsize=(14.6,9.4),facecolor='white')
    f.text(.073,.933,title,fontsize=20,fontweight='bold',color=INK)
    f.text(.073,.886,subtitle,fontsize=11.5,color=MUTED)
    f.text(.959,.935,'A + B + C    /    10 MS/s',ha='right',fontsize=13,fontweight='bold',color=TEAL)
    return f


def reset(folder,m):
    q=read(folder/'windows.csv')
    w=read(folder/'opening.csv')
    data=read(folder/'reset.csv')
    f=figure('主开关开启与七路复位出现在两个不同的时刻',
        'SS 85°C   /   1.8 V   /   高容 MIM   /   连续正满码波形   /   优化 A 为 R06P4W12')
    a=axis(f,BOXES[0],'A   主开关开启时的栅源电压','相对帧起点 (ns)','MAIN_NMOS  VGS (V)')
    b=axis(f,BOXES[1],'B   七路集中复位时的顶板过冲','相对 q1 时钟上升沿 (ns)','正侧顶板 (V)')
    c=axis(f,BOXES[2],'C   七路底板持续高于 1.793 V 的时刻','底板权重','最慢恢复时间 (ns)')
    d=axis(f,BOXES[3],'D   参考源内阻引起的瞬时压降','串联电阻 (Ω)','最大压降 (mV)')
    a.axhline(1.8,ls=':',color=MUTED,lw=1)
    b.axhline(1.8,ls=':',color=MUTED,lw=1)
    for j,(name,legend,col) in enumerate(VARIANTS):
        part=[z for z in w if z['run']==name]
        t=np.array(vals(part,'t_ps'))/1e3
        gs=np.array(vals(part,'vg_V'))-vals(part,'vs_V')
        ls='--' if not j else '-'
        a.plot(t,gs,ls,color=col,label=legend,lw=1.9)
        z=[z for z in q if z['run']==name and z['frame']=='0' and float(z['t_ps'])<18000]
        b.plot(np.array(vals(z,'t_ps'))/1e3-5,vals(z,'vtop_p'),ls,lw=2,color=col)
        if j==0:continue
        z=[z for z in data if z['run']==name]
        y=[max(vals(z,'bp%d_ps'%k))/1000 for k in range(6,-1,-1)]
        c.plot(range(7),y,marker='o' if j==1 else 's',ms=6,color=col,label=legend)
        c.annotate('%.3f'%max(y),(3,max(y)),(0,7 if j==1 else -18),textcoords='offset points',
                   ha='center',color=col,weight='bold')
        zz=[0,1,5,10,25]
        dy=[m[name[:-1]+str(r)]['reset']['sag_mV'] for r in zz]
        d.plot(zz,dy,color=col,marker='o' if j==1 else 's',ms=6)
        d.annotate('%.1f'%dy[-1],(25,dy[-1]),(-4,-17 if j==1 else 8),
                   textcoords='offset points',ha='right',color=col,weight='bold')
    a.set(xlim=(-5.12,-3.28),ylim=(-.14,3.32))
    a.legend(fontsize=9.5,loc='lower right',frameon=True,facecolor='white')
    b.set(xlim=(-.45,10.7),ylim=(1.62,3.6))
    b.text(9.9,1.86,'1.8 V',ha='right',color=MUTED,fontsize=10)
    c.set_xticks(range(7),['64C','32C','16C','8C','4C','2C','1C'])
    c.set_ylim(4.3,7.35)
    c.legend(loc='lower left',fontsize=9.5)
    d.set(xticks=[0,1,5,10,15,20,25],xlim=(-1,26.5),ylim=(-4,136))
    flush(f,folder,'reset.png','A、B 取连续满码首个测量帧，C、D 取四帧最坏值。参考源仅模拟串联电阻。电源线用于定位波形，未作器件耐压判定。')


def dynamic(folder,m):
    f=figure('两版驱动的动态表现与末位判决',
             '实际输出码   /   4.53125 MHz   /   99% 满幅   /   64 点相干采样   /   典型 MIM')
    a=axis(f,BOXES[0],'A   SS 85°C 输出频谱','频率 (MHz)','每频点功率 (dBFS)')
    b=axis(f,BOXES[1],'B   D0 扣除接收建立时间后的最小余量','工艺角','接收余量 (ns)')
    c=axis(f,BOXES[2],'C   各角的输出 SNDR','工艺角','SNDR (dB)')
    d=axis(f,BOXES[3],'D   输出与 D7 前顶板理想量化的码差','输出码减去参考码 (LSB)','帧数（三角合计）')
    words=read(folder/'words.csv')
    x=np.arange(3)
    for k,(driver,color,legend) in enumerate([('stock',BLUE,'原驱动'),('M20',RED,'M20')]):
        runs=[co+'_fft_'+driver+'_r0' for co,_,_ in CASES]
        info=[m[t] for t in runs]
        co=compute_fft_metrics(info[1]['codes'],1e7,29,'rect')
        p=co['psd_dB'][1:]
        z=co['freqs'][1:]/1e6+(k-.5)*.052
        keep=(p>-92)
        a.vlines(z[keep],-92,p[keep],colors=color,lw=1.8)
        a.scatter(z[keep],p[keep],color=color,s=11,label=legend)
        for ax,h,offset in [(b,[j['D0']['min_slack_ps']/1000 for j in info],.038),
                            (c,[j['fft']['SNDR_dB'] for j in info],.12)]:
            bars=ax.bar(x+(k-.5)*.35,h,.33,color=color)
            for bar,value in zip(bars,h):
                ax.text(bar.get_x()+bar.get_width()/2,value+offset,'%.2f'%value,ha='center',
                        color=color,weight='bold',fontsize=10)
        diffs=[int(v['code'])-int(v['held_code']) for v in words if v['run'] in runs]
        assert len(diffs)==192 and max(map(abs,diffs))<=2
        u=np.arange(-2,3)
        d.bar(u+(k-.5)*.35,[diffs.count(i) for i in u],.33,color=color,label=legend)
    a.set(xlim=(0,5.13),ylim=(-92,4))
    a.legend(loc='upper left')
    for ax in [b,c]:ax.set_xticks(x,[label for _,label,_ in CASES])
    b.set_ylim(0,4.7)
    c.set_ylim(46,52.5)
    c.axhline(47.5,color=MUTED,ls='--',lw=1.3)
    d.set_xticks(np.arange(-2,3))
    d.legend(loc='upper right')
    flush(f,folder,'dynamic.png','D 的参考值使用 D7 时钟下降沿前 300 ps 的顶板差分。模拟码差与数字捕获错误分开统计。短记录不能证明有效分辨率超过 8 位。')


def linear(folder,stats):
    rows=read(folder/'transitions.csv')
    f=figure('原驱动的静态转换边界与非线性区间',
             'R06P4W12   /   逐码电压阶梯   /   阴影为采样点允许的上下界，实线为区间中点推算，虚线为验收限值')
    for j,(co,legend,col) in enumerate(CASES):
        z=[r for r in rows if r['corner']==co]
        for k,(key,limit) in enumerate([('DNL',.5),('INL',1.)]):
            a=f.add_axes([.084+.471*k,.631-.251*j,.393,.177])
            if j==0:a.set_title(key+'   /   '+['内部码宽','跳变点端点拟合'][k],loc='left',pad=9)
            if j==2:a.set_xlabel(['输出码','转换边界 k'][k])
            else:a.tick_params(axis='x',labelbottom=False)
            a.set_ylabel((legend+'\n' if not k else '')+key+' (LSB)')
            a.axhline(limit,color=MUTED,ls='--',lw=1)
            a.axhline(-limit,color=MUTED,ls='--',lw=1)
            u=z if k else z[:-1]
            x=vals(u,'k')
            a.fill_between(x,vals(u,key+'_lo'),vals(u,key+'_hi'),color=col,alpha=.23)
            a.plot(x,vals(u,key+'_mid'),color=col,lw=1.3)
            ymax=max(1.42*limit,1.23*stats[co][key]['worst_bound'])
            a.set(xticks=[1,32,64,96,128,160,192,224,255],xlim=(0,256),ylim=(-ymax,ymax))
            bound=np.ceil(1000*stats[co][key]['worst_bound'])/1000
            a.text(.985,.92,'|%s| ≤ %.3f'%(key,bound),
                   ha='right',va='top',color=col,fontsize=10,transform=a.transAxes,
                   bbox=dict(facecolor='white',edgecolor='none',pad=1))
    flush(f,folder,'linearity.png','按首末跳变点拟合增益和偏置。内部码 1–254 计算 DNL，饱和码另报。边界区间假设静态响应单调，未计入失配、噪声和版图寄生。')


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    args=p.parse_args()
    bundle=json.loads((args.folder/'metrics.json').read_text())
    dynamic(args.folder,bundle['closed_loop'])
    if (args.folder/'opening.csv').is_file():reset(args.folder,bundle['closed_loop'])
    if len(bundle['static'])==3:linear(args.folder,bundle['static'])
