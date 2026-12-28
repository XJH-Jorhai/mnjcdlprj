# H2b + SAR 联调与复跑

[本轮结论与待核查项](../../docs/assets/role_c/BC_HANDOVER.md) · [逐拍总表](../../docs/assets/role_c/bc_beats.csv) · [独立接口表征](../../docs/assets/role_c/ROLE_C_TO_B_INTERFACE_HANDOVER.md)

## 先跑一个角

Linux 终端需要 Spectre APS、Python 3.6+、NumPy。从仓库根目录或离线包根目录运行。脚本只写新的私有仿真目录，无须打开 OA 库。模型自动从当前用户课程目录查找，也可以用 `--models` 指向含 MOS、统计参数、三端 MOM 的本机 Spectre 模型目录。

```bash
cd netlist/veriloga
python3 run_bc.py direct --corner ss
python3 run_bc.py kick --corner ff --fine
python3 run_bc.py fft --corner tt --cu 35.60f --n 64 --m 29
```

每条命令会打印 `WORK`。先看该目录的 `timing.json` 和 `beats.csv`。改变 B 版本时仅需交付自包含子电路，保留 `strong_arm_comp_buf agnd avdd eval outn outp vin vip` 及内部 `raw_p/raw_n` 节点，私有逻辑门须加前缀。给单跑或整套命令追加 `--b-netlist 新文件.scs --b-sha256 确认过的摘要`。摘要按 LF 换行计算，C 的哈希仍锁定。正式替换前由交接双方确认版本。

## 一次跑完并生成可分享结果

```bash
python3 bc_suite.py --diagnostics --threads 2
# 将输出的 SUITE 路径代入下一行。可只复制 results 到装了 requirements.txt 的分析机。
python3 bc_report.py "$SUITE/results" --output ./bc_summary
```

- 默认 11 项包括三角可控差分、独立回踢、近奈奎斯特闭环，另加 TT 的 M=19 与 SS 的 40.87 fF。加 `--diagnostics` 再跑 3 项前 16 帧对照及 3 项加密回踢。容值都是线性等效值，MOS 和 MOM 取同名角。所有功耗按实际电源电流积分。
- Spectre 的退出码及错误、警告、提示数分别写在 `run.json` 的 `exit_code` 和 `counts`。分析脚本返回 2 表示未满足数字捕获、时序、eval 边沿或独立回踢检查，仍保留数据。整套命令在有结果时继续后面的工况。单独看 `capture_ok`、`eval_slew_ok`、`kick_ok`，避免把回踢超标算作错拍。输入或仿真不完整时先查日志。闭环模拟极性差异和 FFT 需结合项目目标单独复核。
- 取完整 FFT 工况下的 `samples.csv` 可独立运行 `python3 ../../sim/eval_cadence_csv.py samples.csv --fs 10e6 --count 64 --fin-bin 29`。M=19 时改用 19。分析从 D7…D0 电压重读，不用比较器预测字。诊断短记录不做 FFT。
- 只交付 `results` 或分析生成的表图。原始网表、运行日志、波形库、模型和用户目录留在本机。
- `bc_report.py` 汇总时还会按低阻 ±2 mV、0.9 V 共模的 1 ns 目标分角筛查 D7。SS 超限时 `d7_2mV_under_1ns` 为 false，汇总退出 2，但仍会写出 CSV、JSON 和图。

## 读逐拍表

- `direct` 给 B 低阻差分激励，`kick` 由 5 Ω 理想开关给每侧对地 2.56 pF 充电，clk 下降前约 1 ns 断开。两种模式下 C 仍带两侧阵列。共模按 0.9 V 每拍减半到 7.03125 mV。差分幅度为 2、0.5、0.1 mV，三组各重复 AA、AA、FF、55、55、00。每组 48 拍，帧索引从 0 开始。接真实 C 时不加 44/42 fF。
- `fft` 接真实 H2b、SR、冻结控制器及双驱动，采样开关和浮顶板电容使用理想前端。两帧预热，99% 满幅。每帧 0.99 周期读总线，电源积分涵盖完整 N 帧。 `VA:p` 是 B，`VD:p` 是逻辑，`VR:p` 是驱动和基准。理想输入、时钟源和真实 A 的功耗不计入。
- `pre_mV` 取 clk↓ 前 0.03 个时钟周期，`eval_mV` 取 eval↑ 50% 交点。`peak_mV` 是从前者至 clk↑ 前 50 ps 的最大绝对差分变化，保留正负号。浮顶板模式另算同一时刻七路底板扰动加权和 `bp_at_peak_mV`，权重为 2^k/128。闭环含驱动和电容耦合，1 mV 硬线只在独立回踢模式判断。
- `raw_ps` 检查核心内部再生。`sr50_ps` 只记录参与捕获的端口发生翻转时的最后一个 50% 交点，同判保持留空。`slack_ps` 从实测 clk↑ 减去核心有效与 SR 进入 90%/10% 稳定区两者中较晚的时间，再扣接收建立预算。D0 只采 P，N 始终核对互补与保持。另验 XP/XN、D0、相位、复位、低相保持和并行字。
- `bc_receiver.json` 是 1.8 V、100 MHz、500 ps 全摆幅斜坡的 C 专项扫描。以提前 2500 ps 为参考，同方向锁存正确且 clk→Q 恶化 ≤10%。从宽到紧取最后连续通过的档位，不能当成连续精确极限。三角按 `python3 bc_setup.py --corner ss` 分别重测，核查各自 `receiver.json` 后再更新。实测 SR 的 10%–90% 超过 400 ps 会标为表征范围外。
- `--isolate` 和 `--stiff-bp` 仅用于定位。前者隔离 B 输入，后者在底板加理想单位增益源。两者都会改变负载和残差，只能与同一工况的细步长基准对读，不纳入真实电路性能。
