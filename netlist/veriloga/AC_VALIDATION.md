# A、B、C 真实前仿复跑

[交接结论和数据](../../docs/assets/role_c/ac_followup/README.md) · [A 原交接第 6 节](../../docs/assets/role_a/ROLE_A_HANDOVER_20261231.md) · [候选尺寸表](A_SWITCH_OPT.md)

## 从新目录运行

在可用 Spectre APS 的 Linux 环境、项目根目录执行。需要本地课程工艺模型、Python 3、NumPy。画图另需 Matplotlib 和中文字体。保留源文件及 `sim/`、`docs/assets/role_a/data/a_eight_beats.csv` 的相对位置。为本批次在仓库外留出独立磁盘空间，PSF ASCII 可能占用数十 GB。

```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
work="$HOME/sar_runs/ac_$(date +%Y%m%d_%H%M%S)"
python3 netlist/veriloga/ac_run.py --out "$work" --jobs 2
python3 netlist/veriloga/ac_plot.py "$work/report"
```

模型目录沿用 `run_closedloop.py` 的本地查找方式。存在多个版本时，设置 `SAR_MODELS` 指向本机 Spectre 模型目录。每个 APS 任务单线程，`--jobs` 控制主矩阵的并发数。全量入口要求新目录，原始网表、日志和波形仅留在运行目录。正式数据加图位于 `report/`。计算步长、温度、输入文件和计数见 `jobs.csv`、`metrics.json`。有本机模型绝对路径的完整测试台只登记哈希，换机后以子电路哈希、工况和结果复核。

本次实跑分批完成。复用前两批已校验的原 A 高容复位两组、优化 A 与原驱动 TT/SS 正弦两组。其余为本批新跑。完整入口会从头生成上述四组，运行时长和绝对路径相关的哈希不要求相等。前期定位、未开始求解的生成失败、6 点试运行和废弃的单端电容算法均不计入结果。

## 单项与复算

```bash
base=netlist/veriloga
single="$HOME/sar_runs/check_$(date +%Y%m%d_%H%M%S)"
python3 "$base/ac_verify.py" hi reset stock 0 --out "$single"
python3 "$base/ac_measure.py" "$single/hi_reset_stock_r0" "$single/measured"
python3 "$base/ac_verify.py" hi reset M20 10 --out "$single"
python3 "$base/ac_verify.py" ff fft stock 0 --out "$single"
python3 "$base/ac_ladder.py" ss 5 --out "$single"
```

- `ac_verify.py` 用 `opt_a.py` 生成 A 的独立尺寸副本，默认 R06P4W12。C 保留原驱动或调用 `driver_sweep.py` 生成 M20。B 使用导出的 H2b，两个输入分别直连实际 MIM 顶板。真实逻辑输出经零伏探针进入 eval，未移相。PRE 为测试台电压源。
- `ac_cap.py` 通过独立 4 µm × 4 µm 单元及两侧完整阵列的双向电压斜坡积分电荷。底板在 VREF，顶板以 10 mV/ns 经过 0.2–1.6 V。高容条件同时切换自举、泵和阵列的 MIM 模型。低压测试的电容表征仍按上述同一顶板电压区间，以便横向比较。
- `ac_cin.py` 将两份 H2b 置于同一历史状态。eval 为低，两个副本同时接收相反的小差分斜坡。先减去同端镜像副本电流，再积分斜坡中间 80%，除以两路激励电压变化之差。结果为每端差模增量负载。另用半幅、两倍斜坡时间交叉检查。
- `ac_ports.py` 的 sense 在真实 H2b 输入串入理想零伏电流探针。replay 用 A 的逐拍顶板电压预充另一组 MIM，底板固定，隔离后让真实 H2b 判决并由 C 捕获。此时 C 的实际底板与回放用顶板不相连。两组均记录判决前至时钟捕获前 50 ps 的 `Qp−Qn` 和顶板运动。不能将两组峰值直接相减归因。
- `ac_reset.py` 记录四帧所有通道，`ac_aperture.py` 只读提取 q0 开启窗口，`ac_refine.py` 收紧至 4 ps、相对容差 5×10⁻⁵。`ac_boundary.py` 单独复核 182 码中心及邻点，最大步长 10 ps、相对容差 10⁻⁵。所有验收数值使用全精度结果，图表采用缩减后的波形。
- `ac_measure.py` 调用现有逐拍检查器，输入电平阈值按供电缩放。单项初筛的接收基准来自 1.8 V。低压和高压必须等 `ac_receiver.py` 以相同 VDD、MOS 角和温度完成后再用 `ac_report.py` 重算建立余量与同方向时钟至 Q 延迟比。参考为原版 C，M20 也用这份基准。500 ps 全摆幅斜坡，按提前 2500 ps 的参考延迟核对 10% 恶化，取从宽到紧连续通过的最后一个离散档。
- `ac_ladder.py` 每角按 8 个区段做阶梯扫描，段首同电平预热两帧。相邻输入为各自实测转换，输出读取在帧内 99.7 ns，SR 每位在捕获前 0.3 ns 读取。5 ns 存储间隔只压缩斜坡数据，最大积分步长为 250 ps。该数据能检查 SR 和输出字以及取样电平，不能替代全波形建立保持检查。
- `ac_linearity.py` 对每个跳变 k，以输出小于 k 的最大输入和输出至少为 k 的最小输入构成区间。输入坐标为 `128 × (1 + Vdiff / 1.8)`。用首末跳变之差除以 254 得到拟合 LSB。用相邻跳变的最坏间距除以拟合 LSB 再减 1 得到 DNL 的上下界。INL 为实际跳变相对首末连线的偏移，除以拟合 LSB。上下界对分母也取不利端点。增益误差为名义 LSB 与拟合 LSB 的比值减 1。激励不等间距，不能用均匀直方图统计。

保留 `results/` 时，可以在本地用 `python3 netlist/veriloga/ac_report.py "$work/results" "$work/report2"` 重建汇总，再对新目录运行 `ac_plot.py`。仅需重画已发布图表时，将 `docs/assets/role_c/ac_followup/` 的副本作为画图输入目录。
