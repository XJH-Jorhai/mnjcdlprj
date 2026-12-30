# A 采样开关候选的复跑方法

[整机结果](../../docs/assets/role_c/a_switch_opt/README.md) · [原始 A](../role_a/role_a_subckts.scs) · [原版 A+B+C 测试台](ABC_README.md)

## 使用独立候选

在独立测试台中用下表的一份网表替换原有 A 的 include。所有版本的子电路同名，同时加载会冲突。保留六端口 `bootstrap_sw_a (vin vout pre smp VDD agnd)` 和 `cdac_array_diff` 的端口顺序。原版 B、C 和模型引用方式不变。PRE 与 SMP 的非交叠时序仍需由测试台或顶层提供。

| 网表 | M_PROT_N 宽度 | M_DRV_P 宽度 | MAIN_NMOS 宽度 |
|---|---:|---:|---:|
| [A 原版](../role_a/role_a_subckts.scs) | 2 µm | 2 µm | 6 µm |
| [R06](a_candidates/role_a_r06.scs) | 0.6 µm | 2 µm | 6 µm |
| [R06P4](a_candidates/role_a_r06p4.scs) | 0.6 µm | 4 µm | 6 µm |
| [R06P4W12](a_candidates/role_a_r06p4w12.scs) | 0.6 µm | 4 µm | 12 µm |

R06P4 只改变自举单元中两只 MOS 的 W。M_PROT_N 调到 0.6 µm，M_DRV_P 调到 4 µm，L 均为 180 nm，主开关仍为 6 µm。每只管保持单指，保留端口、体端、原模型和原扩散布局假设。按原网表的几何约定重新计算 AD、AS、PD、PS、NRD、NRS。每侧面积为 W × 0.48 µm，周长为 2 × (W + 0.48 µm)，方块数为 0.27 µm / W。OA 回填后须用工具重新导出并核对这些值。

## 同条件重做

从仓库根目录在有 Spectre APS 与课程模型的 Linux 终端运行。沿用 `SAR_MODELS` 和 [WO-C-12](ABC_README.md) 的配置。每次用新的临时目录，目标目录已存在会拒绝覆盖。

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d "$HOME/swtest.XXXXXX")
v=netlist/veriloga
for corner in tt ss ff; do
    python3 "$v/opt_a_screen.py" "$corner" --out "$work/screen"
done
python3 "$v/opt_a_pvt.py" --out "$work/pvt"
for spec in "tt fft R06" "tt fft R06P4" "tt fft R06P4W12" \
            "ss fft R06" "ss fft R06P4" "ss fft R06P4W12" \
            "sshi stress R06P4" "sshi stress R06P4W12" \
            "ss probe R06P4" "ss probe R06P4W12"; do
    set -- $spec
    python3 "$v/opt_a.py" "$1" "$2" "$3" --out "$work/tests"
    python3 "$v/opt_a_reduce.py" "$work/tests/${1}_${2}_${3}_stock"
done
python3 "$v/opt_a_report.py" "$work" "$work/report"
python3 "$v/plot_opt_a.py" "$work/report"
python3 sim/eval_cadence_csv.py "$work/tests/tt_fft_R06P4_stock/codes.csv" \
        --fs 1e7 --fin-bin 29 --window rect --output "$work/check.png"
```

汇总和画图可转到有 NumPy、Matplotlib 和中文字体的电脑上。传输时保持目录结构，只需 CSV、`run.json`、`summary.json`、`status.txt`、`extract.ok`。汇总时使用仓库内冻结的 WO-C-12 结果作原版对照。勿用 Python 的优化模式关闭断言。

## 怎么读三类结果

- `screen` 用单端 4.58949 pF 线性负载，代表典型阵列和约 32.49 fF 的代理负载。12 种尺寸共享同一理想激励。相干基波在奇数频点 29，取相隔 32 帧的单端样本之差估计差分失真。只用于筛选，不计为整机 ENOB。
- `pvt` 每个工况用同一时序测四种尺寸，依次采 0.5% 和 99.5% 电源电压。单端负载固定为 4.58949 pF，泵和自举电容用典型 MIM。取 VG 最后一次下降到 VDD/2 的时刻作为关断观察量。到帧内 19.7 ns 未过阈值或 VG 仍高，记为超时。未及时关断时的小静态误差不能证明保持成功。CSV 各行的错误、警告是该工况共享的 Spectre 统计，只按运行计一次。
- `tests` 用真实双侧开关、MIM 阵列、H2b 与 SAR，测试台只替换临时 `a.scs`。正弦使用 10 MS/s、99% 满幅和 64 点 29 周期，`stock` 保留原版 C，eval 无额外延时。高容复位和前 7 帧精度复验用 10 ps 最大步长。所有功率按 AVDD、DVDD、VREF 求和，外置激励源不计入。单端筛选中的电源电流不用于计算整机功率。
