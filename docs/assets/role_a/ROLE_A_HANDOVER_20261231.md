> 这是 A-FE-r1 的独立测试记录。交付状态与复用边界请看[导入说明](README.md)。

# A 模块前端设计、仿真结果与联调交接

**SAR ADC 8-bit 10MSps Project · Role A · 2026-12-31 · A-FE-r1（联调候选；交接文档修订 1.1，电路版本不变）**

**结论：A 原理图级前端及独立验证已完成，可以进入 A+C 与 A+B+C 网表级联调；暂不冻结整机版本。** 两个正式 OA Cell 的 schematic/symbol 已建成并在虚拟机中打包（用户终端记录确认），可同时准备 OA 联调；OA 端口顺序、网表一致性、异机库映射及 layout/PEX 尚未验证。W6 自举开关、22 × 22 μm Cboot 与真实 MIM 差分阵列作为首轮基线。最后一批新增 20 组仿真全部成功；17 组预设路径 × 8 拍共 136 拍的评估前差分极性均与各自理想路径一致。近奈奎斯特单端 SFDR、集中复位应力、低共模小差分与带比较器负载的末拍绝对误差仍有风险。这里的独立测试不是 ADC 闭环码验证，也不是可靠性或版图签核。

[项目首页](https://chatgpt.com/space/page_6b228b2e7ef481919d1afd2a5316f628) · [项目验收标准](https://chatgpt.com/space/page_773f4e8aa2c88191aa5ee246489afc97) · [三人分工、接口和顶层交接](https://chatgpt.com/space/page_4625471fe2608191bcf1ef20a81f3765) · [B 侧交接需求](https://chatgpt.com/space/page_c98582f94a148191b086f2c821c1d5d0) · [H2b 联调](https://chatgpt.com/space/page_70380053e908819191eda9ca832b5d6a) · [C 的 WO-C-11](https://chatgpt.com/space/page_358f2010daf48191ba421e86ae25e9a6) · [项目 GitHub](https://github.com/XJH-Jorhai/mnjcdlprj/tree/main)

## 1 ｜设计范围与统一规格

| 项目 | 设计条件 |
|---|---|
| 工艺与工具 | TSMC 180 nm 1.8/3.3 V RF PDK，IC6.1.8、Spectre 18.1 |
| A 的设计范围 | 两侧 Bootstrap 采样开关、两侧纯 MIM CDAC 阵列、前端接口与测试台 |
| 结构 | 全差分顶极板采样、单调切换；每侧 64、32、16、8、4、2、1 Cu + 1 Cu dummy |
| 供电与参考 | avdd = dvdd = vref = 1.8 V，agnd = dgnd = vss_dac = 0 V；分域电流分别记录 |
| 输入 | VCM = 0.9 V，单端 0–1.8 V，差分满量程 3.6 Vpp，1 LSB = 14.0625 mV |
| 时序 | 100 MHz，10 拍/帧，10 MS/s；q0–q1 跟踪，q1 复位底板，q2–q9 判决 D7–D0 |
| 瞬态精度 | conservative，maxstep = 20 ps；最终批处理显式 reltol = 1e-4 |
| A 版本 | W6、Cboot 22 × 22 μm；仅 M_RST_H 采用 nch3，其余按实际导出网表；不采用 HV 全面替换方案 |
| 交付边界 | 原理图级 Spectre 网表与独立仿真数据；另有本地 OA 归档（两个正式 Cell 的 schematic/symbol）。不含 C 驱动器、B 比较器、PDK 模型、layout 或 PEX；OA 归档尚未上传到本报告配套包。 |

原先 CDAC 台采用 VREFH/VREFL = 1.6/0.2 V，差分步进对应 2.8 Vpp；最终测试统一为 1.8/0 V。两套试验的码宽、共模和残差不能混用。

## 2 ｜Bootstrap 设计与演进

### 2.1 电路与元件参数

预充电相由 PRE 控制复位和充电，SMP 高相开始跟踪，交叉电荷泵辅助充电，自举电容使主开关栅极随输入抬升。M_PRE、M_FB、M_PROT_N、M_RST_H/L 与 M_PASS_P 共同限定充电、反馈和复位路径。PRE/SMP 必须保留非交叠关系，本版 SMP 下降后实际关断还依赖 PRE；不要直接把 PRE 当作理想反相器输出而忽略实际门极关断。

| MOS | 模型 | W/L (μm) | MOS | 模型 | W/L (μm) |
|---|---|---:|---|---|---:|
| MAIN_NMOS | nch | 6/0.18 | M_CHG | nch | 4/0.18 |
| M_PRE | nch | 4/0.18 | M_FB | nch | 4/0.18 |
| M_RST_H | nch3 | 4/0.36 | M_RST_L | nch | 4/0.18 |
| M_PASS_P | pch | 8/0.18 | M_DRV_P | pch | 2/0.18 |
| M_DRV_N | nch | 2/0.18 | M_PROT_N | nch | 2/0.18 |
| M_INV_P | pch | 4/0.18 | M_INV_N | nch | 2/0.18 |
| M_PUMP_A | nch | 2/0.18 | M_PUMP_B | nch | 2/0.18 |

电容为 PDK 的 `mimcap_2p0_sin`，Cboot 22 × 22 μm，先前测得 969.98 fF；C_PUMP_A/B 12 × 12 μm，先前各为 294.48 fF。W6 单路共 14 个 MOS、3 个 MIM；双路各自独立实例化，同一模拟电源与时序。

### 2.2 历史关键实验

| 阶段 | 记录与结论 |
|---|---|
| NMOS 采样、理想 Bootstrap | 验证采样/保持与 PRE/SMP 基本时序，建立测试台 |
| MOS 化与保护优化 | 早期 CB_BOT 负压约 −0.947 V，VG 约 3.306 V；优化后 CB_BOT 仍约 −0.940 V，说明仅局部尺寸修改不足 |
| MIM 电荷泵化 | 原记录 PUMP_A 1.669–3.407 V、PUMP_B 1.776–3.622 V、CB_BOT 最低 −0.276 V、VG 最高 3.268 V。该轮随后发现精度配置遗漏，最终应以后续 conservative 数据为准 |
| 关断误差定位 | 双电平阶跃跟踪误差在 μV 级；关断时分两段下降并稳定在约 −3.347、−2.011 mV，延后 PRE 后 VG 保持至 PRE 上升，误差随关断而非保持窗持续累积，主要与关断注入/耦合有关 |
| 主开关宽度扫描 | W6：跟踪高/低 8.557/25.87 μV，保持高/低 −2.058/−1.337 mV；W8：7.929/22.39 μV，−2.711/−1.682 mV；较宽器件跟踪略改善但保持误差增大，选 W6 |
| 输入扫描 | 0.2–1.6 V，W6 跟踪误差约 8–29 μV，保持误差约 −1.34 至 −2.06 mV |
| 全高压 MOS 替换 | 替换部分器件后以增大尺寸补偿导通，45 组 PVT 保持性能显著变差；未采用 |
| 单端低频 FFT | 4.557 pF 理想负载，输入 0.9 V ±0.7 V，fs = 10 MHz，N = 256，fin = 898.4375 kHz，THD −60.821 dB、SNDR 60.821 dB、SFDR 61.380 dB、等效 ENOB 9.811 bit |

上述历史结果用于说明设计收敛过程；早期不同测试台、参考电压、模型与步长的数据不作为最终联调签核。最终 W6 网表器件参数以 `netlist/role_a/role_a_subckts.scs` 为准。

## 3 ｜45 组 PVT 与可靠性对照

PVT：TT/SS/FF/SF/FS × 1.62/1.80/1.98 V × −40/27/85 ℃。单端阶跃 0.2–1.6 V 使用历史半 LSB 2.734375 mV 阈值（1.4 V 单端跨度/256/2），**不是最终差分半 LSB 7.03125 mV 的闭环判断**。MIM/passive 角与 MOS 角不得混为一谈。

| 量 | W6 基线 | HV 对照 |
|---|---:|---:|
| 仿真成功 | 45/45 | 45/45 |
| 保持误差满足历史阈值 | 45/45 | 0/45 |
| 标称 TT 保持绝对最大值 | 2.058 mV | 3.673 mV |
| 最大跟踪绝对误差 | 42.578 μV（SS 1.98 V 85℃） | 12.668 mV（SS 1.62 V −40℃） |
| 最大保持绝对误差 | 2.340 mV（FF 1.98 V 85℃） | 14.318 mV（SS 1.62 V −40℃） |
| VG 最大 | 3.515 V | 3.456 V |
| CB_BOT 最小 | −0.101 V | −0.166 V |
| PUMP_B 最大 | 3.939 V | 3.909 V |
| 最大 VGS / VGD / VDS（FULL） | 3.169 / 2.031 / 2.988 V | 3.042 / 2.065 / 2.961 V |
| 最大 VGB（FULL） | 3.941 V | 3.909 V |

两版各 1260 行逐端应力（45 × 14 MOS × FULL/STEADY）；W6 最大 VGS 为 MAIN_NMOS（FF 1.98 V −40℃），最大 VDS 为 M_RST_H（SS 1.98 V −40℃），最高 VGB 为 M_PUMP_A（SS 1.98 V 85℃）。这些仅为模型仿真电压差，并非厂家耐压限值比较结果；未取得适用的动态应力准则、结电流限值或寿命规范，不能宣称薄栅器件可靠性通过。**低误差并不意味着安全工作区合格**。HV 替换也未消除全部风险，因此本次保留功能基线，联调后再依据真实应力决策。

数据：`data/historical/pvt_results.csv`、`pvt_results_hv.csv`、`pvt_stress_final.csv`、`pvt_stress_final_hv.csv`（同目录）。早期可靠性记录及 FFT 样点也随包提供。

## 4 ｜差分 CDAC 与真实负载

### 4.1 结构和码权

每侧使用 8 个实际 MIM 实例，单位几何 4 × 4 μm，权重由 PDK 的 `mf` 倍数实现。置顶端均接 VTOP，底端 bpp6…0/bpn6…0 接 C 的实际驱动输出；dummy 常接 vref。每侧 128 Cu，两侧合计 256 Cu。不存在内部反相器或 H/L 继电器；原 `cdac_side`、`cdac_diff`、`sar_frontend` 测试台中的理想选择开关仅用于历史功能验证。

| 位 | 6 | 5 | 4 | 3 | 2 | 1 | 0 | Dummy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 单位倍数 | 64 | 32 | 16 | 8 | 4 | 2 | 1 | 1 |
| TT 标称电容 (fF，以 35.6 估算) | 2278.4 | 1139.2 | 569.6 | 284.8 | 142.4 | 71.2 | 35.6 | 35.6 |

历史理想 CDAC：VINP/VINN = 1.2/0.6 V，VREFH/L = 1.6/0.2 V。八拍差分测得 600、−100、250、75、−12.5、31.25、9.378、−1.559 mV；末拍 P/N = 204.6/206.2 mV，CM = 205.4 mV。实际 Bootstrap 接入后曾出现 P/N 互换，纠正后单端采样误差 −1.955、−1.615 mV，差分误差 −0.3401 mV，末拍相对理想残差偏差 +0.5236 mV。以上是旧参考条件下的历史结果，不用作正式八拍目标。

本次新增正式 OA Cell：`lib_fe_a/cdac_array_diff`。根据用户提交的原理图和 Symbol 截图，P/N 侧顶板及各七路底板分别引出，dummy 接共同 `vref`，阵列不含原 H/L 理想选择开关。Symbol 共 17 个端口：`vtop_p`、`vtop_n`、`bpp6...bpp0`、`bpn6...bpn0`、`vref`。截图与设计权重一致；尚未取得该 OA Cell 的重新导出网表，未独立验证全部实例、端口排列及与已测网表的电气等价性。

### 4.2 实测有效电容（交 C）

电容采用缓慢斜坡通过已知电阻求 I/(dV/dt)，固定底板 vref；完整前端测试令 Bootstrap 处于关断状态。非 AC 提取、非 PEX，数值是该偏置/斜坡下的有效电容估算。

| 参数 | TT 27℃ 1.8 V | SS 85℃ 1.8 V |
|---|---:|---:|
| Cu (fF) | 35.592222 | 35.531527 |
| 单侧纯 CDAC (pF) | 4.555804 | 4.548035 |
| 单侧 CDAC + 关断 Bootstrap (pF) | 4.562306 | 4.554863 |
| Bootstrap 增量 (fF) | 6.501539 | 6.827784 |
| 64Cu 估计 (pF，64 × 实测 Cu) | 2.277902 | 2.274018 |

TT 单侧 128Cu ≈ 4.555804 pF，与先前 4.557 pF 等效负载一致。1% 初始顶板额外电容预算约 45.56 fF：若以低共模 32.49 fF B 等效输入及 TT Bootstrap 6.50 fF 计，剩约 6.56 fF 给互连等，属于一阶估算；尚未加入实际比较器动态行为和 PEX。正式测试中 vref、vss_dac、VIN 和驱动 PWL 为理想电压源（未建源阻抗、封装、供电压降），模型内器件寄生保留。SS 使用慢 MOS 模型，MIM 仍为典型模型（温度 85℃）。额外 5.27 fF/Cu 的敏感性分支只代表并联线性电容使总量近 40.80 fF/Cu（SS：35.5315 + 5.27），**不是** C 的 Cu = 40.87 fF 真实角落/模型复现。

数据：`data/a_cap_load.csv`。比较器等效负载 32.49 fF/侧来自 B 的最低理想共模表征；bare 分支不含比较器；Cproxy 分支仅增加固定电容，不含回踢、非线性 Cin 或比较器复位。

## 5 ｜预热后的八拍表与波形（交 B）

首批正式 18 组虽全部完成 Spectre，OCEAN 因命名差异首次提取失败，恢复后 18 组数据齐全。初次转换 D7 曾出现 −47.507 mV（TT code182）与约 −191.481 mV（TT code255）差分误差；VG 第一轮只有约 2.018 V（code182 P），第二轮约 2.985 V。确认首轮受启动状态影响后，增加两轮完整转换预热，第三轮正常测量。最终新增 20 组成功（15 组标准/敏感性路径 + 2 组复位边沿 + 3 组 FFT），沿用既有负载表与 FFT 基准。

输入按差分码中心生成：code182（VINP 1.283203125 V、VINN 0.516796875 V）；code255（1.796484375 V、3.515625 mV）；code0 交换正负。预设切换路径 code182 = PNPPNPP、255 = PPPPPPP、0 = NNNNNNN。P/N 表示该侧对应 64…1Cu 底板由高变低。D0 不再切换。不是实际比较器反馈闭环。

### 5.1 TT、27℃、code182、bare（mV）

| bit | eval start (ns) | VTOP_P | VTOP_N | VCM | VDIFF | VCM min | VCM max |
|---|---:|---:|---:|---:|---:|---:|---:|
| D7 | 120 | 1281.223 | 515.243 | 898.233 | 765.980 | 898.233 | 898.233 |
| D6 | 130 | 382.453 | 515.243 | 448.848 | -132.791 | 448.848 | 448.848 |
| D5 | 140 | 382.453 | 65.905 | 224.179 | 316.548 | 224.179 | 224.179 |
| D4 | 150 | 157.819 | 65.905 | 111.862 | 91.914 | 111.862 | 111.862 |
| D3 | 160 | 45.518 | 65.905 | 55.711 | -20.387 | 55.711 | 55.711 |
| D2 | 170 | 45.518 | 9.748 | 27.633 | 35.770 | 27.633 | 27.633 |
| D1 | 180 | 17.444 | 9.748 | 13.596 | 7.696 | 13.596 | 13.596 |
| D0 | 190 | 3.408 | 9.748 | 6.578 | -6.340 | 6.558 | 6.578 |

第三轮 D7差分误差 −0.426 mV，相比首轮 −47.507 mV 明显改善；本工况八拍最大绝对差分误差 0.803 mV。该路径 D0 = −6.340 mV，CM = 6.578 mV。全 17 组 136 个预设评估窗的评估前差分符号均与其理想路径相同；不能据此称 136 个真实比较器判决正确。

第三轮与第二轮 D7 顶板的非满码差异低至 μV 以下；码 0/255 的低输入侧仍可相差约 1.19–1.37 mV，说明极端输入下不应宣称已完全消除跨帧漂移，后续闭环须复核更多帧。

![Code 182 eight-beat comparison](figures/eight_beats.png)

### 5.2 B 优先核对的独立测试点（不同点分别列出）

| 选点 | 工况、bit | VCM (mV) | eval 窗 VCM min (mV) | 评估前 VDIFF (mV) |
|---|---|---:|---:|---:|
| 最低共模 | TT 27℃，code182，bare，D0 | 6.578 | 6.558 | −6.340 |
| 最小绝对差分 | SS 85℃，code182，Cproxy，D0 | 12.999 | 12.979 | −0.723 |
| 最大差分绝对偏离 | SS 85℃，code255，Cproxy，D0 | 13.073 | 13.053 | +21.878（理论 +7.031） |

最后一项误差 14.847 mV（1.056 LSB），不是动态建立误差，而是与理想目标的绝对残差偏差。32.49 fF 的固定负载在权重切换后改变实际电荷分配，bare 与 Cproxy 的末拍值不宜混用。B 已报告 H2b 低共模条件下 3σ Offset = 12.62 mV，–0.723 mV 测试点需优先用真实比较器检查失调、回踢和 SR 捕获。不要用本独立测试直接推断误码率。

### 5.3 时间轴与文件口径

原始仿真实际持续 420 ns；同步 CSV 中 time_ns 已减去 200 ns，absolute_time_ns = time_ns + 200 ns。第三轮 D7…D0 的标称 eval 120…190 ns，评估前测量 119.9…189.9 ns；每拍窗口 [eval_start,eval_start+5 ns]。SMP 在第三轮约 95.2–116 ns（归一化），PRE 在约 93–93.5 ns 下降、117–117.5 ns 上升。CLK、EVAL 为独立理想激励；捕获标称 125…195 ns，七次理想底板下拉始于 125.3…185.3 ns，0.1 ns 下降。下一帧 195.2 ns 左右开始跟踪，205 ns 集中复位，215.4 ns 检查建立，复位应力区间 203–217 ns。并非真实 C 的时序延迟、比较器捕获或闭环输出。

![Unified waveform, testbench relative time](figures/sync_code182.png)

数据：`data/a_eight_beats.csv`（136 行）、`data/a_b_priority_beats.csv`（3 个重点测试点）、`data/a_cycle_stability.csv`、`data/*_sync.csv`（20 ps 等间隔采样，包含 clk、smp、pre、eval、vtop_p/n、bpp6、bpn6、VG、VIN、CM/diff 及绝对时刻），完整 40 个原始电压信号见上传的 `A_final_results.zip`。B 实际回踢与共模极值在接入真实 C 后需要重新测量。

## 6 ｜q1 七路集中复位：C 侧重点

Code255/0 将某一侧七路全部下拉；下一帧集中恢复 VREF，向采样节点注入电荷。理想低阻 PWL 0.1 ns 上升沿导致明显的过冲。以下 SS 85℃、1.8 V、code255 正侧（对称负侧 code0 也已仿真）：

| 负载与复位沿 | 峰值 (V) | 高于 1.8 V (ns) | 至实际终值 ±1 mV (ns) | 至 VIN ±1 mV (ns) | 215.4 ns 对 VIN 误差 (mV) |
|---|---:|---:|---:|---:|---:|
| bare，0.1 ns | 3.550 | 9.08 | 9.70 | 10.22 | +0.798 |
| bare，1 ns | 3.303 | 9.28 | 9.80 | 10.40 | +0.991 |
| bare，2 ns | 3.044 | 9.50 | 9.90 | 未达到 | +1.297 |
| +5.27 fF/Cu，0.1 ns | 3.554 | 10.42 | 10.16 | 未达到 | +3.639 |

实际终值定义为 215.4 ns 的 VTOP，动态建立采用之后持续不越出 ±1 mV 的首时刻（相对 205 ns）。对真实输入的建立条件单独列出；空白代表窗口内未满足，并非零。20 ps 波形采样估计持续时间和峰值，可能遗漏更尖的瞬态。慢沿可缓解峰值，但牺牲跟踪建立裕量；不能仅因峰值降低把复位判为通过。C 的真实 driver 旧版/M20 已报告峰值 2.120/2.182 V（SS 85℃、Cu40.87 fF），它们来自不同驱动与负载，不能直接和理想 PWL 数值相减当作改进。

![Reset slew sensitivity](figures/q1_reset.png)

### 6.1 关键 MOS 端间应力（17 组、两侧，203–217 ns，绝对最大值 V）

| 器件 | VGS | VGD | VDS | VGB | VDB | VSB |
|---|---:|---:|---:|---:|---:|---:|
| MAIN_NMOS (nch) | 1.806 | 1.806 | 1.758 | 3.526 | 1.796 | 3.554 |
| M_RST_H (nch3) | 0.899 | 1.726 | 2.589 | 1.800 | 3.526 | 0.998 |
| M_PASS_P (pch) | 1.717 | 1.718 | 0.016 | 1.717 | 0.016 | 0.000 |
| M_PUMP_A (nch) | 1.766 | 1.766 | 0.0002 | 3.566 | 1.800 | 1.800 |
| M_PUMP_B (nch) | 1.766 | 0.0002 | 1.766 | 1.800 | 1.800 | 3.566 |
| M_FB (nch) | 1.718 | 1.806 | 0.092 | 3.526 | 1.796 | 1.811 |

各列最大值不保证同一时刻；全部 2856 行（17 × 2 × 14 × 6）见 `data/a_q1_mos_stress.csv`，含峰值符号、时刻、模型。最严重差分端应力与体端应力须分别核对，不能用 VTOP 对地峰值单独判断耐压合格。未检查实际 PDK 规定的瞬态过压、结电流及寿命限制。

C 下一轮用旧版和 M20 实际驱动同时接真实 A；复测 Cu = 40.87 fF 条件（目前 A 的高 C 只是近似灵敏度），七路恢复至 1.793 V 的时刻、VTOP 建立至 1 mV、偏差及端间应力，并保存捕获窗。A 不重复 C 的 18 组尺寸扫描；不冻结驱动尺寸。

## 7 ｜近奈奎斯特 FFT 与 Cboot 选择

独立 W6 单端采样开关 + 4.557 pF 理想电容，TT/27℃/1.8 V，fs = 10 MHz，N = 64，fin = 29/64 × fs = 4.53125 MHz，相干取样。每侧正弦偏置 0.9 V；保持相同一采样相位取 64 点。THD 使用2–10 次折叠谐波；SNDR 去 DC 后按基本频率以外能量；等效 ENOB = (SNDR−1.76)/6.02，仅表示模拟采样失真带来的等效值，**不是量化 ADC ENOB**，没有噪声/失配 Monte Carlo。

| Cboot 边长 (μm) | 输入幅度 (V) | THD (dB) | SNDR (dB) | SFDR (dB) | 等效 ENOB |
|---:|---:|---:|---:|---:|---:|
| 22 | 0.891 | −31.771 | 31.736 | 36.724 | 4.979 |
| 22 | 0.700 | −46.898 | 46.898 | 47.469 | 7.498 |
| 32 | 0.891 | −30.356 | 30.245 | 34.512 | 4.732 |
| 44 | 0.891 | −28.362 | 28.333 | 31.249 | 4.414 |

同输入幅度 0.7 V，低频 SFDR 61.380 dB → 近 Nyquist 47.469 dB（下降 13.911 dB）；高频扩大输入范围至 0.009–1.791 V 后进一步下降 10.745 dB。增大 Cboot 未改善满幅近 Nyquist 失真，且尺寸/充电负载增加。**保留 22 μm Cboot，不提交 32/44 μm 筛选版为正式候选。** A 开关约 65 dB SFDR 设计目标未达标；整机 Gate 2 的 ENOB≥7.6、SNDR≈47.5、SFDR≥55 dB 也不能凭本实验宣布通过，真实差分、共模抵消、比较器与实际驱动需统一重测。现阶段记录限制，不继续无约束增大电容或 MOS 宽度。

![FFT screening](figures/fft_sweep.png)

数据：`data/a_fft_sweep.csv` 与 `data/FFT_*_samples.csv`；历史低频采样 `data/historical/bootstrap_fft_samples.csv`。本版没有 ADC 静态 DNL/INL、分域功耗、Walden FoM 或面积测量。

## 8 ｜Spectre 接入与接口契约（交 C / B）

建议在原有闭环测试台中仅替换理想 A 子电路及实例，避免与旧版同名子电路重复 include；保留真实 B/C 的接入。A 网表自带显式 agnd，**没有自动 PRE 生成电路**，六端口 Bootstrap 与早期五端口契约存在差异；需要 C/顶层确认 PRE 非交叠时序，不能直接按旧五端口实例化。实际导出网表中 MIM 依赖 `mimcap_2p0_sin`、MOS 依赖 nch/pch/nch3，同一授权 PDK 中加载对应模型和工艺角一次。不要提交 PDK 文件或个人绝对路径。

```spectre
simulator lang=spectre
include "netlist/role_a/role_a_subckts.scs"
// A only: vin vout pre smp VDD agnd
XSWP (vip vtop_p pre smp avdd agnd) bootstrap_sw_a
XSWN (vin vtop_n pre smp avdd agnd) bootstrap_sw_a
// A only: top P/N, P bit6..0, N bit6..0, reference
XCDAC (vtop_p vtop_n bpp6 bpp5 bpp4 bpp3 bpp2 bpp1 bpp0 \
                   bpn6 bpn5 bpn4 bpn3 bpn2 bpn1 bpn0 vref) cdac_array_diff
// C existing driver instances: do not instantiate duplicates
Xdrvp (sp6 sp5 sp4 sp3 sp2 sp1 sp0 bpp6 bpp5 bpp4 bpp3 bpp2 bpp1 bpp0 vref vss_dac) cdac_drv_7b
Xdrvn (sn6 sn5 sn4 sn3 sn2 sn1 sn0 bpn6 bpn5 bpn4 bpn3 bpn2 bpn1 bpn0 vref vss_dac) cdac_drv_7b
// B existing H2b comparator: outn first, vtop_n first
Xcmp (agnd avdd eval outn outp vtop_n vtop_p) strong_arm_comp_buf
```

B/C 实例名称和控制接口取自项目 H2b 与 W2 交接说明，以上仅为接线片段，非可单独运行的测试台。实际 C 的 `sp/sn` 逻辑 0 = vref，1 = vss_dac，控制序号 6 为 64Cu。B/H2b 的 `eval↑` 判决、低相内部复位，SR 保持，C 在 clk↑ 捕获。接真实 B 时移除固定 32.49 fF 代理负载；接真实 C 时移除全部底板理想电压源；按实际比较器端时序复测。保留独立 avdd、dvdd、vref 电流测量。真实 PRE 若由新的门电路实现，其电源电流需计入分域；由 A/C 共同确定其实现和时序。

### 8.1 OA 接入与已测网表的关系

- OA 模块名称为 `bootstrap_sw`、`cdac_array_diff`；已测 Spectre 模块名称为 `bootstrap_sw_a`、`cdac_array_diff`。上面的接线片段适用于现有已测 Spectre 网表，而非新 OA 网表的已确认位置端口表。
- CDAC 的逻辑端口按第 4.1 节连接 C/B；Symbol 的图形位置不是 Spectre 的位置端口顺序。Bootstrap OA 对外端口、PRE/SMP 极性及地端（显式 agnd 或全局 gnd!）需用实际 netlist 核对，不能直接假设它与六端口交接模板一致。
- OA 实例引用当前工程的 PDK 逻辑库。队友使用自己的授权 PDK 与 cds.lib 映射，确认同版本器件/CDF；若团队环境使用其他逻辑库名，先核对映射和器件兼容性，不要直接改名。现有已测网表保持不变，待 OA 网表检查通过后再更新正式基线。

## 9 ｜归档及下一步（Gate 1 → A+C/Gate 2）

### A 本轮交付（候选，原理图级）

- `netlist/role_a/role_a_subckts.scs`：两个真实 PDK 子电路定义，已用于本批独立测量（同一模板；高 C 灵敏度/FFT 筛选版不含在正式网表）。
- `docs/assets/role_a/ROLE_A_HANDOVER_20261231.md`：本文；`figures/` 为八拍、同步、复位、FFT 四张图。
- `data/`：电容、PVT、逐拍、应力、建立时间与 FFT 原始/汇总 CSV；`a_b_priority_beats.csv` 为 B 快速选点。
- 完整原始逐点波形请保留在 Space 的 `A_final_results.zip`（以及历史首周期包 `A_results(1).zip`），不必重复提交大型波形到 Git。
- 新增独立 OA 归档 `A_OA_delivery.tar.gz`（用户终端显示 35K），包含两个正式 Cell 的四个 OA 视图及相关元数据；本配套 ZIP 仅附 OA 归档说明，不内嵌该 tar.gz。
- 旧 `cdac_side`、`cdac_diff`、`sar_frontend` 和各类 `tb_*` 为历史/独立验证模块，不属于当前两个正式接口 Cell 的必交视图。若另行交付它们，需要同时保留其引用依赖，不能替代纯阵列交付。

### 9.1 正式 OA 交付清单（新增）

| Cell / 内容 | 当前状态 | 交付位置 |
|---|---|---|
| `bootstrap_sw/schematic` | 已存在 sch.oa，已归档 | `cadence/lib_fe_a/bootstrap_sw/schematic/` |
| `bootstrap_sw/symbol` | 已存在 symbol.oa，已归档 | `cadence/lib_fe_a/bootstrap_sw/symbol/` |
| `cdac_array_diff/schematic` | 已建纯 MIM 原理图，已归档 | `cadence/lib_fe_a/cdac_array_diff/schematic/` |
| `cdac_array_diff/symbol` | 已建 17 端口 Symbol，已归档 | `cadence/lib_fe_a/cdac_array_diff/symbol/` |
| 两个 Cell 的 layout | 未见交付视图，未完成确认 | 同名 Cell 的 layout/ |
| DRC/LVS、局部 PEX 对比 | 未提供验证结果 | `docs/assets/role_a/` |
| `comp_ideal.va`、`sar_logic_ideal.va`、`sw_ideal.va` | 分工要求的理想模型；本次未确认仓库状态 | `veriloga/` |
| `lib_top` 闭环与相干采样台 | 最终整机 OA 顶层未建立/验证；未达到 Gate 2 交接 | 团队顶层库（A 在 Gate 2 前维护） |

本地归档由 `A_OA_delivery/cadence/lib_fe_a` 生成，用户的 `find` 和 `tar -tzf` 输出显示四个 OA 文件及 `master.tag`、`data.dm`、`cdsinfo.tag`、视图缩略图等；打包副本中的锁文件已删除，归档列表未见仿真目录、PDK、个人 cds.lib 或锁文件。原始 Bootstrap schematic 曾有打开时的锁文件，建议交付前在 Virtuoso Check and Save 并关闭编辑，再按原流程重打包（如有修改）。不要删除正在使用的原始库锁；只清理交付副本。

这次补齐的是正式 schematic/symbol 的文件交付，不等于布局、异机可打开性、网表等价性或 Gate 2 签核。本报告的归档清单来自 A 的终端记录。

### 联调职责

| 负责人 | 下一步 |
|---|---|
| A + C（优先） | 按六端口采样开关、纯阵列与 C 实际驱动接入，用一致 PRE/SMP、真实 eval/clk。比较冻结旧 driver 与 M20，复核 q1 峰值、VGS/VGD/VDS、体端应力、跟踪/保持以及实际 D7/D0 余量。补复 Cu40.87 fF、实际参考源阻抗与高低供电/温度重点工况。 |
| B | 优先使用最低 CM 6.558 mV 和最小 abs(VDIFF) 0.723 mV 的不同输入窗口，接入真实 H2b 后复核差分回踢、失调、判决极性和捕获，返回实际峰值与延时。 |
| A+B+C | 首先确认两路真实 CDAC 负载与 B 比较器输入；跑 TT/SS/FF 闭环相干正弦、斜坡、关键码宽，验收 10 MS/s、ENOB≥7.6、SNDR≈47.5 dB、SFDR≥55 dB、DNL/INL、功耗/FoM。必要时再依据整机瓶颈调整开关或驱动；不以上述强制路径代替闭环。 |
| A、B（后续） | Gate 2 之后再冻结、交接 lib_top；DRC/LVS、CDAC 匹配布局、局部 PEX、系统后仿仍待完成。 |

### 提交位置与版本说明

**Space（项目资料空间）**：更新 A 的交接 Page「A 模块前端设计、仿真结果与联调交接 · 2026-12-31」，正文采用本修订版；附以下四份资料，不覆盖 B/C 页：

| 文件 | 用途 |
|---|---|
| `ROLE_A_HANDOVER_20261231.md` | A 交接报告（本次修订） |
| `ROLE_A_HANDOVER_PACKAGE_20261231.zip` | 已测网表、报告、图、CSV 和 OA 归档说明（本次修订，不含 OA 二进制） |
| `A_final_results.zip` | 最终独立仿真原始数据，沿用原文件 |
| `A_OA_delivery.tar.gz` | 从虚拟机传出的两个正式 Cell 原始 OA 归档，Space 单独提供 |

**GitHub（团队源文件）**：采用 `feat/role-a-fe`。解压 `A_OA_delivery.tar.gz`，将两个 Cell 原始目录和库元数据放入仓库的 `cadence/lib_fe_a/`（如目标已有共享库元数据，先核对并保留团队配置）；解压配套 ZIP，提交 `netlist/role_a/`、`docs/assets/role_a/` 的网表、小规模结果、报告和图。提交前检查 diff，不提交锁文件、模型、仿真缓存或大体量原始 PSF；先由 B/C 审查再合并。历史原始 ZIP 可留 Space。理想 Verilog-A、layout 等尚未确认的分工内容不能标记为完成。

A-FE-r1 是原设计联调候选标签，修订 1.1 仅更新交付文档和 OA 状态，不改变原测量数据。OA 单独归档，尚未冻结。

**资料来源**：本地实测 `A_final_results.zip`（最终稳态和 FFT 筛选）、`A_results(1).zip`（初次转换/负载/FFT 基准）、历史 PVT/应力/低频 FFT CSV、此前 Virtuoso 测量记录、上述 Space 项目契约及 B/C 联调页面。全部数值除注明理论、替代负载或历史记录外，均取自用户提供的测量数据；未独立运行 Cadence、未读取或修改项目 Git 工作树。本次补充依据为用户提交的 cdac_array_diff schematic/symbol 截图及 2026-12-31 的 OA 文件检查、归档命令与 tar 清单；未取得归档二进制，未进行异机恢复或 OA 网表复测。
