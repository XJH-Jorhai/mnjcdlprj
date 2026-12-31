# 8 位 SAR ADC 课程前仿基线

本次课程交付到 **10 MS/s 晶体管级前仿和实验报告**。三方共用 [baseline.json](baseline.json)，其中锁定三个子电路文件的 SHA-256 和三个工况的测试台摘要。历史 W6、M20、延后 250 ps 和理想模型保留作对照。[系统模板](../sar_adc_8b_template.scs)仅供早期架构回顾。

| 角色 | 当前输入 | 选择 |
|---|---|---|
| A | [R06P4W12](../veriloga/a_candidates/role_a_r06p4w12.scs) | 两个自举开关，保护管、上拉管、主开关宽 0.6 / 4 / 12 µm。每侧 128 单位 MIM |
| B | [H2b](../role_b/oa_subckts_20261227.scs) | 3.5 µm MOM 补偿、NAND 型 SR 和缓冲。已给逻辑门加前缀。W2 的实际闭环文件与它相同 |
| C | [同步 SAR 与驱动](../veriloga/role_c_export.scs) | 原始 8/16 µm 最高位驱动，两侧各一组，eval 直连，延迟增量 0 ps |

## 整机前仿收尾

B 负责核定最终配置和整机前仿结果。C 已对照 B 的归档核对时序，暂停重复仿真，负责汇总报告。[六帧定位与交接](../../docs/assets/role_c/ABC_TIMING_HANDOVER.md)给出了具体捕获沿和下一帧 D7 余量。六帧的符号差异出现在 D1 或 D4，输出字与保持参考逐位比较均只差 D0。现有证据无法确定模拟误差的来源。

## 复核与接入

在仓库根目录用 Python 3.9+ 和 NumPy。第一条命令离线校验 B 的 OA 文件、三方输入、测试台、码字、逐拍余量、频谱、斜坡覆盖及三工艺角各 544 点静态区间。第二条生成提交给 Spectre 的独立目录，最后一条在已配置 Spectre 的 Linux 环境中仿真并提取。输出路径须为尚不存在的目录，工艺文件留在授权环境。

```sh
python netlist/top/run.py --check
python netlist/top/run.py --corner ss --emit simulation/inspect-ss
python netlist/top/run.py --corner tt --models "$SAR_MODELS" --run simulation/course-tt
```

`SAR_MODELS` 指向本机模型目录。`--emit` 未指定模型目录时保留相对引用 `models/`。换角可用 `tt`、`ss`、`ff`，各自复现表中采样长度。`--run` 输出 `result.json`、`timing.json`、`samples.csv`、`beats.csv` 和本地日志，按相同工况接收端校准检查数字捕获。结果中的 `changed_words_vs_archive` 统计重跑与归档的码差。离线复核不依赖波形，模拟就绪时刻和供电积分沿用归档。另装 Matplotlib 后可用 `python netlist/top/plot_course.py` 重建报告图。

- **复现** 直接用生成的 `bench.scs`。保留原仿真的平铺实例名、零伏电流探针和逐级保存点。三组测试台按归档核对，比较时只统一工艺模型目录、空白和整行注释。标准单元和 ADC 都使用晶体管网表，PRE、输入、时钟、启动复位及供电由测试台提供。MIM 均为典型角，数据来自器件模型，`cu` 参数不改变 MIM 几何尺寸。
- **在其他测试台例化** 在生成目录内加载同角模型后，仅包含 [sar_adc_8b.scs](sar_adc_8b.scs)，它会带入三个子电路文件。用下方顺序实例化。封装内的八条实例语句与归档平铺闭环逐条核对。另接输出探针时每位 1 fF。OA 绑定见 [B 的说明](../role_b/README.md)，A 的尺寸候选仍在独立网表中，未回写原理图。

```spectre
include "sar_adc_8b.scs"
Xdut (vip vin pre clk rst d7 d6 d5 d4 d3 d2 d1 d0 avdd agnd dvdd dgnd vref vss_dac) sar_adc_8b
```

外部 PRE 周期 100 ns，延迟 17 ns，双沿 500 ps，脉宽 75.5 ns。SMP 来自 C 的 Xtrack。q0、q1 跟踪，q1 或 rst 复位底板。q2 到 q9 在 clk 低相比较、上升沿捕获，D0 由 outp 直采，q9 转 q0 时更新输出。Xcmp 顺序为 `agnd avdd eval_in outn outp vtop_n vtop_p`。切勿交换两对差分端或叠加独测替代负载。

## 归档结果与适用范围

1.8 V，100 MHz 时钟，99% 差分满幅，前两帧预热，帧内 99% 处读数。下表基于 B 的 2026-12-31 Spectre 归档复算。共 1,219 个 BSIM4 器件。三组日志各 0 错误、0 警告。功耗含 AVDD、DVDD、VREF 的净输入，排除外部激励和参考缓冲器。

| MOS / MOM | N / M | 输入 MHz | ENOB bit | SNDR / SFDR dB | 功耗 µW | 最小捕获余量 ns |
|---|---|---:|---:|---:|---:|---:|
| TT 27 °C | 256 / 117 | 4.5703125 | 8.027 | 50.08 / 62.17 | 419.92 | 3.806 |
| SS 85 °C | 256 / 117 | 4.5703125 | 8.145 | 50.80 / 61.90 | 416.24 | 3.423 |
| FF 27 °C | 64 / 29 | 4.53125 | 8.080 | 50.40 / 59.06 | 436.70 | 4.070 |

[定量记录](../../docs/assets/role_b/gate2/metrics.json) · [输出电平](../../docs/assets/role_b/gate2/samples.csv) · [逐拍数据](../../docs/assets/role_b/gate2/beats.csv) · [TT 斜坡](../../docs/assets/role_b/gate2/tt_ramp.csv) · [同频三角、静态区间与复位](../../docs/assets/role_c/ac_followup/README.md)

576 帧均能从逐拍 SR 重组输出。`ready_ps` 相对实际 eval↑，余量为捕获沿减 eval↑、就绪延时和接收建立预算。`pre_mV` 取 clk↓ 前 300 ps，`eval_mV` 取实际 eval↑。两份长记录中，后者的符号与最终 SR 分别有 46 和 31 拍不同，TT 的 F5、F133 和 SS 的 F27、F76、F155、F204 同时出现保持参考码相差一码。保持参考由 D7 前顶板量化得到。两类差异均须与数字错拍分开看。

512 点斜坡只检查码覆盖与回退。静态边界见三角各 544 点阶梯记录。短相干记录的 ENOB 可超过 8，不能外推到噪声、失配或芯片有效位数。SS 高容角连续满码的顶板峰值 3.113 V 与开启阶段主开关 |VGS| 峰值 2.583 V 分属不同时间。报告保留过冲、低共模小差分和参考源假设，不作寿命、物理验证或后仿结论。
