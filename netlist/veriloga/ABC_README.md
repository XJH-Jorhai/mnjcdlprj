# WO-C-12 · 真实前端、H2b 和 SAR 逻辑闭环

[结果与建议](../../docs/assets/role_c/wo_c12/README.md) · [A 的输入](../../docs/assets/role_a/README.md) · [B+C 接收器校准](BC_README.md) · [驱动几何](DRIVER_README.md)

从包含 [A 的前端交付](https://github.com/XJH-Jorhai/mnjcdlprj/pull/6) 的仓库根目录执行。仿真用 Linux Spectre APS、Python 3 和 NumPy。绘图与汇总可在有 NumPy、Matplotlib 及中文字体的电脑上进行。沿用本地课程模型定位方法，需要时设置环境变量 `SAR_MODELS` 指向已授权的 Spectre 模型目录。保留至少 15 GB 空闲空间。代码只在独立目录内写临时网表与仿真文件。

## 完整复跑

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
v=netlist/veriloga
work=$(mktemp -d "$HOME/abc.XXXXXX")
echo "$work"
for spec in "tt fft" "ss fft" "ss stress" "sshi stress"; do
    set -- $spec
    for driver in stock M20; do
        for delay in 0 250; do
            d="$work/${1}_${2}_${driver}_${delay}"
            python3 "$v/run_abc.py" "$1" "$2" "$driver" "$delay" --out "$work"
            python3 "$v/abc_extract.py" "$d"
            if [ "$2" = fft ] && [ "$delay" = 0 ]; then
                python3 "$v/abc_tracking.py" "$d"
            fi
        done
    done
done
python3 "$v/run_abc.py" ss probe stock 0 --out "$work"
python3 "$v/abc_extract.py" "$work/ss_probe_stock_0"
python3 "$v/abc_probe.py" "$work/ss_probe_stock_0"
python3 "$v/abc_report.py" "$work" "$work/report"
python3 "$v/plot_abc.py" "$work/report"
python3 sim/eval_cadence_csv.py "$work/ss_fft_stock_0/codes.csv" --fs 1e7 --fin-bin 29 --window rect --output "$work/check.png"
```

每个工况用新目录，重复目录会报错。如需分机器处理，保留每组的 CSV、`run.json`、`summary.json`、`extract.ok`。把 Spectre 日志中含 `bsim4` 数量、`Number of accepted tran steps` 和 `spectre completes with` 的三行另存为同目录的 `status.txt`，汇总脚本就能核对步数、器件数和错误统计。勿上传本机日志、模型、缓存和原始波形。只看已完成部分可加 `--partial`，正式报告必须通过完整矩阵检查。不要以 Python 优化模式禁用断言。

## 电路和时序

- 直接接入 A 的两路 `bootstrap_sw_a` 和一份 `cdac_array_diff`、B 的 H2b 3.5 µm MOM 版、C 的同步逻辑和两侧驱动。无理想采样开关、理想线性阵列、代理电容或理想比较器。对三份输入网表校验 SHA-256。除常规 MOS、MOM 和 MIM 角外，A 的复位管 `M_RST_H` 还用同角的 3.3 V MOS 模型。
- 原版 64C 支路的 Wn/Wp 为 8/16 µm。M20 为 6/20 µm，按 WO-C-11 脚本在临时副本中调整全部位的分级尺寸及扩散参数。两者 L 均为 0.18 µm。
- 帧长 100 ns，时钟沿 100 ps，采样率 10 MS/s。以两帧预热后的帧起点为零，前一帧 93–93.5 ns 拉低 PRE，约 95 ns 开始跟踪。本帧 5 ns 的 clk↑ 启动七路复位，15 ns 的 clk↑ 触发 SMP 下降。PRE 在 17–17.5 ns 回升。PRE 由外部激励提供，实际 SMP、eval、q0…q9、SR 与捕获来自晶体管电路。
- 原时序直接由 C 的 NOR2 驱动 B。+250 ps 组在独立网表中把两输入都延后，时钟用同波形移相，SMP 用理想传输延迟。相同尺寸的 NOR2 仍直接驱动真实 H2b 栅极。原 NOR2 作为单独供电的输入负载保留，输出空载，因此延时组共 1,223 个 MOS，含 4 个测试用管，基准为 1,219 个。比较 B 实收的两个边沿并核对 SMP。该设置用于测试时序敏感性，物理延时单元、其布线和功耗均待实现。仅延后时钟的 `--clock-only` 用于诊断 D0 脉宽，排除在正式矩阵外。
- `tt` 为 TT 27 °C，`ss` 为 SS 85 °C，二者均使用典型 MIM。`sshi` 为 SS 85 °C 和高容 MIM 角，影响 CDAC、自举和泵电容。MOS、3.3 V MOS 和 MOM 随主角。电源、参考源均为理想 1.8 V，未做失配、瞬态噪声、参考阻抗、版图寄生或可靠性签核。

## 读数约定

- 正弦用 64 点、M=29、4.53125 MHz、99% 满幅，最大步长 60 ps，reltol 为 5e-4。每帧 99 ns 读出 D7…D0，矩形窗 FFT，无校正。只计 AVDD、DVDD、VREF 三路在 199 至 6599 ns 的平均功率。理想时钟、PRE、输入激励、额外测量电源和延时电路的功率不在其中。
- D7 的 19.7 ns 读数称为“评估前顶板”，不能据此假设采样管已完全关断。先对单端、差分及码字各自做 FFT，再用正弦最小二乘拟合剔除固定直流、增益与相位，单独计算残差。对 16.9 ns 和 19.7 ns 顶板离线量化仅用于诊断。两者采样相位不同。H2、H3、H5 用相对基波的 dBc，精确零幅值记为 null。
- 每拍用 clk↓ 前 300 ps 的差分符号对比下一 clk↑ 的实际 SR。另查评估边沿符号、原始节点、SR 电平及保持、逐位捕获、相位、接收余量和输出字。极性差异、相对顶板理想量化码的偏差和数字捕获错误分别统计。
- 应力仿真用正负满码中心重复及反转，共四帧。步长上限 10 ps，reltol 为 1e-4。检查复位前某侧七路均低于 7 mV、另一侧均高于 1.793 V。从 q1 的 clk↑ 到实际 SMP↓，求七路同时进入并保持在 1.8 V ±7 mV 的最晚时刻、顶板峰值和超限持续时间。没有建立则留空。另用 20 ps 重采样波形观测到 PRE 前及 1.793 V 单边阈值。顶板差分误差取绝对值，与每侧跟踪误差分别给出。
- MOS 极值对两侧 14 个器件逐端计算，复位窗 3–17 ns，整帧窗 −5–95 ns。各极值可能来自不同帧和器件，模型仿真的峰值不能单独判定耐压。精度复验用原频率和相位的前七帧，10 ps、1e-4，独立记录外部信号源总电流，未计入主表。
