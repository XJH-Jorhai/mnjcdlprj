#!/usr/bin/env python3
"""Plot measured WO-C-11 data; no raw PSF or local models required."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np


def plot(out):
    info = json.loads((out/"w2_driver_sweep.json").read_text(encoding="utf-8"))
    with (out/"driver_d2.csv").open() as fp:
        trace = list(csv.DictReader(fp))
    variants, tests = info["variants"],info["full_loop"]
    names = {"stock":"8 / 16", "M20":"6 / 20", "B19":"5 / 19"}
    colors = {"stock":"#4b617d","M20":"#058574","B19":"#ce650e"}
    cases = list(tests["stock"])
    if len(cases)!=5 or any(set(tests[k])!=set(cases) for k in names):
        raise ValueError("The five FFT conditions must be complete for each displayed variant")
    labels = dict(tt29="TT\n35.60 · 29", ss29="SS\n35.60 · 29",ff29="FF\n35.60 · 29",
                  tt19="TT\n35.60 · 19",sshi="SS\n40.87 · 29")
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    font=next((f for f in ("Microsoft YaHei","Noto Sans CJK SC","Source Han Sans SC","SimHei","PingFang SC")
               if f in fonts),None)
    if not font:
        raise RuntimeError("Choose an installed CJK font in plot_driver_sweep.py")
    ink="#172e47"
    muted="#486178"
    plt.rcParams.update({"font.family":font,"font.size":11,"axes.unicode_minus":False,
                         "text.color":ink,"xtick.color":muted,"ytick.color":muted,
                         "axes.labelcolor":muted,"axes.titleweight":"bold","axes.titlecolor":ink,
                         "axes.linewidth":.8,"axes.edgecolor":"#cfdae2"})
    fig = plt.figure(figsize=(16.4,11.9),facecolor="white")
    fig.text(.052,.947,"底板驱动尺寸扫描",fontsize=25,weight="bold")
    fig.text(.052,.913,"WO-C-11    /    H2b + SAR 晶体管前仿     ·     10 MS/s     ·     1.8 V     ·     64C 支路尺寸按 Wn / Wp 标注，单位 µm",color=muted,fontsize=12)
    for j,t in enumerate(names):
        xx=.626+.118*j
        fig.text(xx,.952,"●",fontsize=16,color=colors[t])
        fig.text(xx+.021,.952,("原版 " if not j else "")+names[t],fontsize=12,color=colors[t],weight="bold")
    fig.add_artist(plt.Line2D([.05,.96],[.89,.89],transform=fig.transFigure,color="#d6e1e6"))
    grid = fig.add_gridspec(2,2,left=.075,right=.96,top=.808,bottom=.12,hspace=.59,wspace=.22)
    def panel(i,title,subtitle):
        ax=fig.add_subplot(grid[i//2,i%2])
        ax.text(0,1.18,title,transform=ax.transAxes,fontsize=15,weight="bold")
        ax.text(0,1.077,subtitle,transform=ax.transAxes,fontsize=10,color=muted)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="y",color="#e2eaf0",lw=.8)
        ax.tick_params(length=0,pad=6)
        return ax
    ax=panel(0,"01    固定 66 个输入点回放","横轴为 TT 下 64C 上拉 / 下拉的小信号电阻比，纵轴为原差异剩余数")
    families = [("P","仅加宽上拉","#724d99","s"),("N","仅缩小下拉","#267bb5","^"),
                ("M","双侧调节",colors["M20"],"o"),("B","双侧调节并加宽低位",colors["B19"],"D")]
    def xy(tag):
        r=variants[tag]["R64_ohm"]["tt"]
        return r["P"]/r["N"],variants[tag]["remaining_fixed"]
    for prefix,label,color,marker in families:
        tags=[k for k in variants if k.startswith(prefix)]
        a,b=zip(*sorted(xy(t) for t in tags))
        ax.plot(a,b,lw=1.2,alpha=.55,color=color)
        ax.scatter(a,b,s=52,c=color,marker=marker,label=label,edgecolors="white",lw=.7,zorder=4)
    xx,yy=xy("stock")
    ax.scatter([xx],[yy],s=62,c=colors["stock"],zorder=6)
    ax.annotate("原版 66",(xx,yy),xytext=(-10,-2),textcoords="offset points",ha="right",weight="bold",color=colors["stock"])
    ax.axvline(1,color="#8698a5",lw=.9,ls="--")
    ax.set(xlim=(.72,1.8),ylim=(-5,75),yticks=range(0,71,10))
    ax.legend(loc="upper left",frameon=False,fontsize=10)
    ax=panel(1,"02    同一帧 D2 的顶板差分电压（mV）","TT · 35.60 fF · M=29 · 第 4 帧（从 0 起算），时间相对 clk 下降沿")
    for tag in names:
        items=[r for r in trace if r["tag"]==tag]
        ax.plot([float(r["t_ps"])/1e3 for r in items],[float(r["vin_diff_mV"]) for r in items],
                color=colors[tag],lw=2.2 if tag!="B19" else 1.7,ls="--" if tag=="B19" else "-")
    ax.axhline(0,lw=1.0,ls="--",color=muted)
    ax.axvline(0,lw=.9,color="#9dabb4")
    ax.text(1.67,.38,"判决分界",color=muted,ha="right",fontsize=10)
    ax.set(xlim=(-.3,1.7),ylim=(-9.8,5.8),xlabel="时间（ns）")
    x0=max((r for r in trace if r["tag"]=="stock"),key=lambda r:float(r["vin_diff_mV"]))
    x,y=float(x0["t_ps"])/1000,float(x0["vin_diff_mV"])
    ax.annotate("原版峰值 %+.2f mV"%y,(x,y),xytext=(x+.22,3.6),
                arrowprops=dict(arrowstyle="->",color=muted,lw=.8),fontsize=10)
    ax=panel(2,"03    自由闭环的极性差异数","每组 512 拍，标签依次为工艺角、Cu（fF）与相干频点 M")
    x=np.arange(len(cases))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    for j,tag in enumerate(names):
        vals=[tests[tag][c]["polarity"] for c in cases]
        bars=ax.bar(x+(j-1)*.235,vals,.207,color=colors[tag])
        for b,v in zip(bars,vals):
            if np.isfinite(v):
                ax.text(b.get_x()+b.get_width()/2,v+.28,str(v),color=colors[tag],ha="center",fontsize=10,weight="bold")
    ax.set_ylim(0,max(17,max(r["polarity"] for t in tests.values() for r in t.values())*1.24))
    ax.set_xticks(x)
    ax.set_xticklabels([labels[k] for k in cases],fontsize=10)
    ax=panel(3,"04    高容角满码翻转与复位（ns）","SS · 85 °C · 40.87 fF · 四帧最慢值，越短越快")
    metrics=["bp6_7_ps","top1_ps","reset_all7_ps","q1_track1_ps"]
    x=np.arange(4)
    for j,tag in enumerate(names):
        values=[variants[tag]["stress_sshi"]["worst"][k]/1000 for k in metrics]
        bars=ax.bar(x+(j-1)*.252,values,.223,color=colors[tag])
        for b,v in zip(bars,values):
            ax.text(b.get_x()+b.get_width()/2,v+.08,"%.2f"%v,color=colors[tag],ha="center",fontsize=9,weight="bold")
    ax.set_ylim(0,6.55)
    ax.set_xticks(x)
    ax.set_xticklabels(["64C 底板\n< 7 mV","顶板动态误差\n< 1 mV","七路复位\n> 1.793 V","顶板重跟踪\n< 1 mV"],fontsize=10)
    fig.add_artist(plt.Line2D([.05,.96],[.059,.059],transform=fig.transFigure,color="#d6e1e6"))
    totals=info["totals"]
    caption="    /    ".join("{} µm   {:.2f} µW".format(names[t],totals[t]["power_uW"]) for t in names)
    fig.text(.052,.027,"五组平均总功耗     "+caption,fontsize=11,weight="bold")
    fig.text(.96,.027,"三电源合计，未计真实采样前端和时钟源",color=muted,ha="right",fontsize=10)
    fig.savefig(out/"driver_sweep.png",dpi=175,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    plot(parser.parse_args().output)
