# WO-C-11 底板驱动扫描复跑

[实验结论和选型](../../docs/assets/role_c/DRIVER_SWEEP.md) · [上一轮 B+C 联调](BC_README.md)

## 独立网表

在已配置 Spectre、Python 3 和 NumPy 的 Linux 终端进入仓库根目录。沿用 `run_bc.py` 的模型定位方式。需要指定时，在本机设置 `SAR_MODELS`。原始仿真目录放在仓库外，保留数 GB 空间。脚本只读取冻结的 B、C 子电路、采样开关和测试台，不调用 Virtuoso 保存 OA。每种候选只在新建目录的网表副本中替换 `cdac_drv_7b`。

```bash
set -e
work=$(mktemp -d "$HOME/driver-sweep.XXXXXX")
echo "$work"
v=netlist/veriloga
export OPENBLAS_NUM_THREADS=1
python3 "$v/driver_sweep.py" z --output "$work/zdata"
python3 "$v/driver_replay.py" --output "$work/replay"
```

`stock` 为原版。N、P 后缀分别按 0.1 µm、1 µm 标 64C 支路的下拉、上拉宽度。M 组固定 Wn=6 µm，B 组固定 Wn=5 µm，后缀为 Wp（µm）。B 组是尺寸标签，比较器在所有组中都采用同一份 H2b 子电路。两侧按位减半，5 nm 网格取整，下限为 N 0.60 µm、P 1.50 µm，B 组 P 下限为 2.35 µm。沟道长 180 nm。按冻结版的单指几何重算源漏面积、周长、方块数。B 组变动包含低位，不能当作只改 64C 的对照。

- `z` 在高、低两个静态输出工作点分别注入 1 A 的小信号 AC 电流，栅极和供电交流接地，断开外部电容。每路记录 1 Hz、100 MHz、1 GHz、3 GHz、5 GHz 的复阻抗，低频导通电阻取 1 Hz 的实部。此值不能直接代替翻转全过程的大信号电阻。
- `driver_replay.py` 从已发布的 `bc_beats.csv` 选出五组相干闭环中 66 个差异点。按各自的共模、差模和先前各位决定恢复两侧底板状态。每个 20 ns 周期先让两个顶板跟踪输入，约 14 ns 断开，15 ns 时钟下降，19.95 ns 读 SR。重新生成 NOR2 和 H2b，SR 端挂等效 44 / 42 fF。共模与差分复现误差分别要求小于 20 µV，核对原始节点复位、输出有效和符号。这里只回答相同初态下原来的问题能否复现。
- 自由闭环接完整的真实 SAR 接收端，不再挂替代电容。使用真实 1,191 个 BSIM4 管、同角 MOM、理想开关和线性浮顶板 CDAC。没有接入真实 A、版图寄生、失配或瞬态噪声。

## 完整闭环和应力

```bash
cases="fft_tt29 fft_ss29 fft_ff29 fft_tt19 fft_sshi"
python3 "$v/driver_sweep.py" tran --output "$work/baseline" --sizes stock --tests $cases
python3 "$v/driver_sweep.py" tran --output "$work/runs" --sizes stock --tests fft_tt29
python3 "$v/driver_sweep.py" tran --output "$work/runs" --sizes M20 B19 --tests $cases
python3 "$v/driver_sweep.py" tran --output "$work/runs" --sizes stock M20 B19 P28 P32 N50 N40 --tests stress_sshi
python3 "$v/driver_sweep.py" tran --output "$work/runs" --sizes M20 --tests probe_ss29 probe_tt29 --threads 1
python3 "$v/driver_report.py" "$work" --out "$work/report"
```

本次 `baseline` 用 WO-C-10 的五份原始 PSF 重新提取，并用独立的 `runs/stock_fft_tt29` 对照。上面给出了没有历史 PSF 时的全量生成命令。若仍有先前的 PSF，可调用 `bc_timing.read_psf`，给元数据补入 `stimulus_V=None`、`variant_sha256=c_sha256` 后，用 `driver_metrics.measured` 写到相应的新目录。各组输出目录不能重名。可将尺寸与工况拆开分批执行，使用 `--threads 1` 或 `--threads 2`。仿真中断时先查独立目录的 `spectre.log`，已完成的波形可用 `python3 "$v/driver_metrics.py" "$work/runs/M20_fft_tt29"` 重新分析。

- 正弦测试的采样率为 10 MS/s、时钟 100 MHz、差分满幅 99%，预热两帧后取 64 帧。常规 Cu=35.60 fF，`sshi` 为 SS、85 °C、40.87 fF、M=29。其余后缀 19 或 29 为相干频点，TT、FF 为 27 °C。正弦最大步长 80 ps，reltol 为 5e−4。
- 每拍以 clk↓ 前 300 ps 的顶板差分符号作为参考，以 clk↑ 的 SR 值判定差异。用工况、帧、位逐拍配对，同时核对当前位之前的判决是否一致。单列相位、字捕获、建立裕量和相对原版早到参考超过 110% 的 clk→Q 延时。接收器为冻结版，驱动器栅负载改变可使 clk→Q 变化。后者是相对原版的筛查，不等同丢码。
- 由 D7..D0 实测码计算矩形窗 FFT。按 199 至 6599 ns 全帧积分 VA、VD 和 VR 三路。保持值误差另以 D7 评估前电压得到的 8 位理想码为基准。对 `code − 127.5` 与 `128 × Vdiff / 1.8` 做直线拟合仅用于解释增益趋势，FFT 未作校正。
- `stress_sshi` 用满码中心的正负直流阶跃，暖机后检查同向和反向各两帧。最大步长 10 ps，reltol 为 1e−4。确认复位前一侧七路全低、另一侧全高。所有时间从实际 clk↑ 算到最后一次进入阈值。q1 底板要求全部超过 1.793 V，跟踪误差用输入与顶板差分之差，观察至 smp↓。D7 使用底板对地 7 mV、顶板相对下一次 clk↓ 前 300 ps 终值的 1 mV 两个阈值。另记终值相对理想 900 mV 步进偏差。正弦输入仍在变化，复位跟踪仅用直流应力组判定。
- `probe` 保留 29/64 相干频率与两帧预热，只截取开头六帧。以 10 ps 步长上限和 1e−4 相对容差复查逐拍判决，不计入主表的拍数和 FFT。
- `run.json` 的 `c_sha256` 标识冻结接收器参照，`variant_sha256` 标识实际使用的整份 C 网表副本。汇总脚本逐项核对版本、波形、码字、时间窗、事件和 FFT。它允许分批查看结果，最终报告应有三个版本各五组完整闭环、七组复位应力、两组加密复查和一组原版重跑。

有 Matplotlib 和中文字体的电脑只需复制精简后的报告目录即可出图。图表要求三个版本的全部工况齐全。

```bash
python3 netlist/veriloga/plot_driver_sweep.py "$work/report"
```
