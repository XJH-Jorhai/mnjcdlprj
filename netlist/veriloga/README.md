# 8 位 SAR 闭环套件

真实 H2b + SR 与真实 C 的接法、三角自动时序检查和回踢复测见 [B+C 联调指南](BC_README.md)。下文的 `mixed` 模式仍保留理想比较器。

在能运行 Spectre 的 Linux 终端进入本目录，使用 Python 3.6 或更新版本。将套件放在本地磁盘。每次运行都会新建私有目录并打印 `WORK=...`，默认保存到 `~/sar_runs/`，不写 Cadence 设计库。仿真和导出只用 Python 标准库。

## 选一个工况

```bash
# 早期理想基准，以及 5 MS/s 回归
python3 run_closedloop.py ideal
python3 run_closedloop.py ideal --fs 5e6 --n 64 --m 19 --cu 20f

# 真实 Role C + 理想开关、比较器和差分电容阵列
python3 run_closedloop.py mixed --fs 10e6 --n 64 --m 29 --cu 35.60f --corner tt --tolerance-mode analog

# 浮顶板与 q1 集中复位，分别核对四种满码组合
python3 run_closedloop.py mixed --stress --cu 35.60f --corner tt
python3 run_closedloop.py mixed --stress --cu 35.60f --corner ss
python3 run_closedloop.py mixed --stress --cu 40.87f --corner ss
```

- `ideal` 使用四个 Verilog-A 模型。直接运行 `spectre -64 tb_sar_va_closedloop.scs` 采用默认值 10 MS/s、N=64、M=19、Cu=20 fF。用脚本运行才会生成 `run.json` 并自动导出。
- `mixed` 校验 `role_c_export.scs` 的 SHA-256，使用冻结的控制器与两路驱动器。脚本自动寻找本机课程 Spectre 模型目录，也可用 `--models "$SAR_MODELS"` 指定。MOS 角为 `tt` 27°C、`ss` 85°C、`ff` 27°C，另加载 `stat_noise` 节。理想模式没有 MOS 模型。电容为给定数值的线性器件，`--corner` 不改变 Cu，须另传 `--cu 40.87f` 才会使用高容值。未建模 MIM 失配、顶板版图寄生或瞬态噪声。
- `--fs` 以 Hz 计，`--cu` 建议写成 `35.60f`、`35.60fF` 或 `35.60e-15`。普通数字如 `35.60` 以 fF 计。相干 FFT 要求 N ≥ 8、0 < M < N/2 且互质。输入频率为 M × fs / N，差分幅度为 3.564 Vpp，共模 0.9 V。混合模式可用 `--short` 选 N=32、M=9。
- `--ramp` 逐帧扫 256 个码中心，检查顺序和漏码，不能据此给出精细 DNL/INL。`--stress`、`--ramp` 和 `--short` 自定记录长度，勿同时传 N/M。混合模式默认 APS 双线程，无 APS 时加 `--classic`。加 `--fine` 可将 reltol 从 5e-4 收紧到 1e-4，最大步长从 200 ps 收至 20 ps，压力测试从 10 ps 收至 5 ps。

## 读码、功耗与误差

令 T = 1/fs，主时钟频率为 10 × fs，复位在 0.02T 释放。丢弃两帧后，第 i 帧从 (2+i)T 起算，i 从 0 开始。标称采样沿在 0.15T，锁存在 0.95T，读码在 0.99T。功耗积分窗为 [1.99T, (1.99+N)T]，首个读码时刻为 2.99T。脚本从 `run.json` 读取参数，无需手动改时间。

- `samples.csv` 保留实测 d7…d0 电压、锁存码、按保持电压预测的码、判决拼接码及输入误差。FFT 只解码实测总线。`checks.json` 中的 `rail_uW`、`total_rail_uW` 对 VD、VR、VA 的 −1.8 V × I 逐段积分，包含数字与基准供电负载。行为模型的内部功耗、输入信号源和外部时钟驱动未计入。全理想读数不代表芯片功耗。
- 默认 `strict` 还要求码字符合保持电压、提前一个时钟周期的 10% 观察到的差分极性以及理想底板状态。若有偏差，保留 CSV 和诊断并返回非零。接入真实 A/B 时用 `--tolerance-mode analog`，这些模拟偏差单列，不直接判数字失败。该选项只改变检查策略，电路替换仍按下节进行。
- 两种模式都检查时钟、采样与评估边沿、比较器互补和保持、单调控制及并行锁存。混合模式还查独热环和复位。重点看 `digital_capture_mismatch_count` 与 `timing_misalignment_count`。计数单位为失败检查项和未配对边沿，允许的时钟边沿偏差为 0.01T。它们不代替接收端建立、保持及 W1 严格交点检查。
- `hold_minus_external` 在 0.19T 读取两侧保持电压，减去实测 smp 下降穿过 0.9 V 时的外部电压，报告单端、差分均值、RMS、绝对峰值及峰峰值。`held_code_mismatch_count` 和 `external_code_mismatch_count` 分别以这两个时刻的电压预测理想码。`first_sign_changes` 记录预读与实际 eval 上升沿的符号变化，`eval_polarity_mismatch_count` 对照该沿与判决。真实失调也会引起极性差异。
- `--stress` 采用 255、255、0、0 循环，转换在 q0 更新输入，q1 期间输入固定。顶板在采样结束后浮置。D7 目标为切换前安静区的差分电压加或减 0.9 V。以 clk 上升穿过 0.9 V 为起点，测量最后一次进窗且保持到 eval↑ 或 smp↓ 的时间。查看 `settling` 内的每路复位时间、顶板峰值和重跟踪误差。保持和反转两种情况都应检查。静态重跟踪不能替代正弦跟踪测试。

要重新导出，令 `WORK` 指向控制台打印的本次目录。可用 `--simulate-only` 先保留波形。以下命令会更新该目录的 CSV 和检查摘要，保留原始波形。

```bash
python3 export_samples.py "$WORK" --tolerance-mode analog
```

## 在 Virtuoso 中逐块替换

1. 在个人测试库用 **File → New → Cell View**，Cell 取下表的模块名，View 取 `veriloga`，Type 选 Verilog-A。把对应文件全文导入或粘贴后保存并检查。接受创建 `symbol` 的提示，或用 **Create → Cellview → From Cellview** 从 `veriloga` 生成 `symbol`。已有正式 symbol 时勿覆盖，逐个核对端口。
2. 在顶层测试原理图按测试台的实例顺序连接。每一侧的 64、32、16、8、4、2、1 倍电容分别接 `bp6…bp0`，另一个单位电容固定接 `vref`。按测试条件设置 Cu，20 fF 仅用于早期回归。正侧用 `sp`，负侧用 `sn`。电源均为 1.8 V，三个回流端在测试台单点接地。
3. 为测试顶层新建 `config`，在 Hierarchy Editor 选 **Use Template → spectre**，Top Cell View 选测试原理图。将四个模块显式绑定到 `veriloga`，更新并保存。逐步把 B 的比较器、A 的开关、C 的逻辑与两侧驱动切换到对应库的 `schematic`。跨库时同时改 Library 与 View。要复现本工单 T2，只切换 C。每次从 **config** 打开顶层进入 ADE，在网表中确认每个模块只绑定一种实现。

| 源文件 | Cell / module | 端口顺序 |
|---|---|---|
| `sw_ideal.va` | `bootstrapped_sw` | vi, vo, smp, avdd, agnd |
| `comp_ideal.va` | `strong_arm_comp` | vip, vin, eval, outp, outn, avdd, agnd |
| `sar_logic_ideal.va` | `sar_logic_8b_sync` | clk, rst, outp, outn, smp, eval, sp6…sp0, sn6…sn0, d7…d0, dvdd, dgnd |
| `cdac_drv_ideal.va` | `cdac_drv_7b` | s6…s0, bp6…bp0, vref, vss_dac |

以上各位均为独立标量，按高位到低位排列。保留共享模板原文。模板的开关、比较器末两脚 `vdd/vss` 对应 `avdd/agnd`，控制器末两脚对应 `dvdd/dgnd`。模板将七级反相器内嵌在 `cdac_8b_single`，本套件将其独立为 `cdac_drv_7b`，原 `vref/vss` 对应 `vref/vss_dac`。沿用内嵌驱动时不要再串接一组驱动。

## CSV 与频谱

在装有 NumPy 和 Matplotlib 的分析机上使用。仓库版从仓库根目录运行前两条命令，套件版从解压后的 `veriloga/` 运行。将 `WORK` 指向对应的仿真输出副本。

```bash
python -m pip install -r requirements.txt
python sim/eval_cadence_csv.py "$WORK/samples.csv" --fs 10e6 --count 64 --fin-bin 29 --window rect --output fft.png
```

在本套件目录运行下式绘制带指标的频谱，`samples.csv` 同目录的 `run.json` 会提供采样率、N、M、Cu 和角。单独拷贝 CSV 时用显式参数。

```bash
python plot_fft.py mixed "$WORK/samples.csv" --output mixed_fft.png
python plot_fft.py ideal ideal5.csv --fs 5e6 --n 64 --m 19 --cu 20f --corner tt --output ideal_fft.png
```

在 ViVA 中选中 d7…d0 八条瞬态曲线，导出 CSV，首行为 `time,d7,d6,d5,d4,d3,d2,d1,d0`。时间单位用秒且严格递增，电压单位用伏。全时域波形应按实际锁存相位指定 `--t-start` 与 `--ts`。例如 5 MS/s、N=64、M=19 时可运行

```bash
python sim/eval_cadence_csv.py transient.csv --t-start 5.98e-7 --ts 2e-7 --vth 0.9 --count 64 --fin-bin 19 --window rect --output viva_fft.png
```
