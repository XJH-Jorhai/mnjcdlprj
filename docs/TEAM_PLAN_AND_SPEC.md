# 8 位 10 MS/s SAR ADC 团队接口与交付

**2027-01-01 更新**　本次以三方晶体管级前仿和课程报告为终点。提交前核对 [实验报告](SAR_ADC_Course_PreSim.pdf)、[网表版本](../netlist/top/baseline.json) 与 [复算说明](../netlist/top/README.md)。保留已有物理设计资料，全芯片版图、DRC/LVS、PEX 和后仿列为扩展工作。

## 一、当前分工

| 角色 | 交付内容 | 主要复核项 |
|---|---|---|
| A | R06P4W12 与双侧 128 单位 MIM | 采样误差、满码复位与开启端间电压 |
| B | H2b 和 NAND SR、W2 OA、整机前仿收尾 | 确认最终绑定，复核[六帧](assets/role_c/ABC_TIMING_HANDOVER.md)、三工艺角频谱与静态线性度 |
| C | 同步 SAR、两组原驱动、时序交接与课程报告 | 已复核归档，暂停重复仿真，按 B 的最终结果汇总报告 |
| 全组 | 核对专业、学号、姓名与实验分工 | 将署名补在递交副本中，公开版留空 |

## 二、整机连接

以 [顶层封装](../netlist/top/sar_adc_8b.scs) 的实例连接为准。外部端口顺序为 `vip vin pre clk rst d7 d6 d5 d4 d3 d2 d1 d0 avdd agnd dvdd dgnd vref vss_dac`。B 的实际端口顺序为 `agnd avdd eval outn outp vin vip`。早期 [架构模板](../netlist/sar_adc_8b_template.scs) 和理想模型保留作对照。

### 2.1 电源与地命名规范
* 模拟域：`avdd`（$1.8\text{ V}$）、`agnd`（$0\text{ V}$），供电给自举开关、比较器；
* 基准域：`vref`（$1.8\text{ V}$）、`vss_dac`（$0\text{ V}$），供电给 CDAC 底极板反相器驱动与固定底板，测试台分别计量三支路功耗；
* 数字域：`dvdd`（$1.8\text{ V}$）、`dgnd`（$0\text{ V}$），供电给 SAR 控制逻辑。

### 2.2 跨模块信号接口表

| 信号名 | 方向（源 $\rightarrow$ 宿） | 电平与有效极性 | 时序与功能说明 |
| :--- | :--- | :--- | :--- |
| `vip`, `vin` | 外部 $\rightarrow$ A | $0\sim 1.8\text{ V}$，$V_{cm}=0.9\text{ V}$ | 差分模拟输入，满摆幅 $3.6\text{ V}_{pp}$ |
| `vtop_p`, `vtop_n` | A $\rightarrow$ B | 模拟电压（敏感高阻节点） | CDAC 顶极板，接比较器差分正/负输入 |
| `clk` | 外部 $\rightarrow$ C | $100\text{ MHz}$ 方波（$0/1.8\text{ V}$） | 主时钟（周期 $10\text{ ns}$，50% 占空比） |
| `rst` | 外部 $\rightarrow$ C | 高电平有效（Active High） | 异步复位，仅在仿真初始释放一次 |
| `smp` | C $\rightarrow$ A | 高电平采样（`q0, q1` 拍为 `1`） | 由 C 的 `Xtrack` 驱动，标称 20 ns。下降沿发出关断指令，实际关断有传播延迟 |
| `eval` | C $\rightarrow$ B | `eval = (~smp) & (~clk)` | 直连 H2b。`q2` 至 `q9` 在 `clk` 低相判决，上升沿捕获。D0 直采 `outp` |
| `outp`, `outn` | B $\rightarrow$ C | 互补数字电平（$0/1.8\text{ V}$） | `vtop_p > vtop_n` 时 `outp=1, outn=0`；SR 锁存保持至下一拍 |
| `sp[6:0]`, `sn[6:0]` | C 内部 | `0` 选 `vref`，`1` 选 `vss_dac` | `q1` 与复位信号取或后统一清零 |
| `bpp[6:0]`, `bpn[6:0]` | C → A | 实际底板电压 | 从 64C 至 1C，另有一单位固定接 `vref` |
| `pre` | 外部 → A | 0 / 1.8 V | 周期 100 ns，延迟 17 ns，双沿 500 ps，脉宽 75.5 ns |
| `d[7:0]` | C $\rightarrow$ 外部 | $0/1.8\text{ V}$ 并行输出 | `q9 → q0` 上升沿统一更新，标称保持 100 ns，归档在帧内 99% 处读码 |

---

## 三、指标预算

运行 `python netlist/top/run.py --check` 复算三组记录。当前目标为 10 MS/s，ENOB ≥ 7.6 bit、SNDR ≥ 47.5 dB、SFDR ≥ 55 dB、三支路功耗 < 1.2 mW、FoM < 0.6 pJ/step。静态区间筛查列明单调可重复假设。下列原始预算用于回顾方案取舍，20 fF 仅是早期行为基准，当前整机采用实际 MIM 模型。

### 3.1 角色 A：自举采样开关 + 8-bit 差分 CDAC 指标细则

| 子模块 | 考核指标 | 硬性目标值 | 推导依据与仿真验收方法 |
| :--- | :--- | :---: | :--- |
| **自举开关** | 采样动态线性度（SFDR） | $\ge 65\text{ dB}$ | 接 $2.56\text{ pF}$ 负载、$f_{in}\approx 4.53\text{ MHz}$ 满摆幅输入做 FFT，需比整机 SFDR（55 dB）高 10 dB 以上 |
| **自举开关** | 栅源电压 $V_{GS}$ 恒定度 | $1.65\sim 1.80\text{ V}$ | 跟踪相全输入范围内保持近似恒定，防止 $R_{on}$ 调制产生 $HD_3$ |
| **自举开关** | 器件端间最大耐压 | $\le 1.85\text{ V}$ | TSMC 180nm 核器件栅氧耐压保护（检查 `Mlink` 的 $V_{SG}$ 与 `MT3` 的 N-well 电位） |
| **自举开关** | 采样建立时间常数 | $\tau < 1.0\text{ ns}$ | `q1` 有效建立窗 $10\text{ ns}$（总采样窗 $20\text{ ns}$）需满足 $N \ge 10$（理论下限 $6.2$），要求 $R_{on} < 390\text{ }\Omega$ |
| **CDAC** | 单位电容 $C_u$ 与总电容 | $C_u \approx 20\text{ fF}$<br>$C_{tot} = 2.56\text{ pF}$ | 远高于 8-bit $kT/C$ 下限（$0.25\text{ fF}$），满足 MIM 最小尺寸与抗寄生需求 |
| **CDAC** | 单位电容匹配精度（版图） | $\sigma_{cu} \le 1\%$ | 行为级 30 次 MC 表明：$\sigma_{cu}=1\%$ 时 $\text{ENOB}=7.98\text{ bit}$、$|\text{DNL}|<0.1\text{ LSB}$ |
| **CDAC** | 顶极板寄生电容比例（后仿） | $C_{p,top}/C_{tot} < 10\%$ | 行为级扫描表明：10% 寄生对应 9.1% 满摆幅衰减；需缩短顶极板走线并加 Dummy 环 |

### 3.2 角色 B：Strong-ARM 动态比较器 + SR 锁存器指标细则

| 考核指标 | 硬性目标值 | 推导依据与仿真验收方法 |
| :--- | :---: | :--- |
| 常规共模判决延时（$V_{cm}=0.9\text{ V}$） | $< 1.0\text{ ns}$ | 施加 $\Delta V_{in} = \pm 2\text{ mV}$（约 $0.14\text{ LSB}$），测 `eval` 上升沿到 `outp/outn` 翻转延时 |
| **最差低共模判决延时（$V_{cm}=0.45\text{ V}$）** | **$< 2.5\text{ ns}$**（SS 角） | **单调开关核心考点！** 转换末拍输入共模会单调降至约 $0.45\text{ V}$，必须在低共模 + SS 工艺角下远小于半周期 $5\text{ ns}$ |
| 输入参考等效热噪声 $\sigma_{noise}$ | $< 2.5\text{ mV}_{rms}$ | 行为级扫描表明：$\sigma_{noise} \le 3\text{ mV}_{rms}$ 时 ENOB $\ge 7.68\text{ bit}$，超 $5\text{ mV}$ 将跌破 $7.4\text{ bit}$ |
| 输入参考静态失调（MC $3\sigma$） | $< 15\text{ mV}$（$\approx 1\text{ LSB}$） | 差分单调结构下失调仅平移曲线不破坏 DNL/INL，但需控制在约 1 LSB 内避免满幅削波 |
| 差模回踢噪声（Kickback） | $< 1\text{ mV}$ | 比较器输入接 $2.56\text{ pF}$ 电容模型，观测 `eval` 跳变瞬间 `vtop_p - vtop_n` 差模扰动 |
| 平均动态功耗 | $< 250\text{ }\mu\text{W}$ | $100\text{ MHz}$（每帧有效 8 拍）瞬态平均功耗 |

### 3.3 角色 C：同步 SAR 逻辑 + 底极板驱动链指标细则

| 考核指标 | 硬性目标值 | 推导依据与仿真验收方法 |
| :--- | :---: | :--- |
| 功能与无冒险验证 | 0~255 全码正确 | 采用 `cdac_rst = q1 | rst` 消除 `q9 → q0` 末拍锁存保持时间冒险 |
| 时序总延时（SS 角，85°C） | $t_{ck2q} + t_{drv} < 1.5\text{ ns}$ | 留出 $> 3.5\text{ ns}$ 给 CDAC 充放电建立（半周期总长 $5\text{ ns}$） |
| 最大位 $64C$ 底极板建立时间 | $< 3.0\text{ ns}$（误差 $< 0.5\text{ LSB}$） | 驱动 $1.28\text{ pF}$ 负载从 $1.8\text{ V}$ 切至 $0\text{ V}$，按二进制比例放大反相器尺寸 |
| 数字+驱动总动态功耗 | $< 800\text{ }\mu\text{W}$ | $100\text{ MHz}$ 主频下瞬态平均功耗，确保整机总功耗 $< 1.2\text{ mW}$ |
| 版图规范 | 等高标准单元 + Guard Ring | 4 个基础门统一高度（上下共享 `dvdd/dgnd` 轨），外围加双层保护环隔离数字衬底噪声 |

---

## 四、早期四周计划存档

以下是最初规划，当前递交范围与实际分工见本文开头。

| 周期 | 角色 A（前端 + CDAC） | 角色 B（比较器 + 顶层） | 角色 C（数字 + 报告） | 阶段签核卡点（Gate） |
| :--- | :--- | :--- | :--- | :--- |
| **第 1 周**<br>Day 1–7 | Day 1–2 搭好极简 Verilog-A 顶层闭环；Day 3–7 完成自举开关 + CDAC 原理图与线性度前仿 | 完成 Strong-ARM + SR 锁存器原理图；完成低共模延时、SS 角、噪声、回踢与 MC 失调仿真 | 完成 4 个标准单元、10 拍同步 SAR 逻辑与驱动链原理图；验证 SS 角时序与 $64C$ 建立 | **Gate 1**：Verilog-A 顶层理想 ENOB $\approx 7.9\sim 8.0\text{ bit}$；三子模块各自前仿全部达标 |
| **第 2 周**<br>Day 8–14 | 按 **B $\rightarrow$ A $\rightarrow$ C** 顺序逐级替换进顶层跑混合仿真；全合体跑 64/128 点 FFT 与 TT/SS/FF 工艺角 | 协助混合替换 Debug（重点排查低共模与回踢）；Day 14 牵头敲定三人 **顶层 Floorplan 与出线层** | 接入顶层完成全晶体管联调；用 `eval_cadence_csv.py` 导出前仿频谱与功耗数据 | **Gate 2**：全晶体管前仿 **ENOB $\ge 7.5\sim 7.6\text{ bit}$**；**冻结原理图**，不再大改拓扑 |
| **第 3 周**<br>Day 15–21 | 画 CDAC 共质心/对称 MIM 阵列 + 外围 Dummy 环 + 自举开关版图；过 DRC/LVS 后**优先提 C+CC 局部后仿** | 画比较器严格镜像对称版图；过 DRC/LVS 后**优先提 C+CC 局部后仿**；Day 20–21 牵头顶层拼装与 Guard Ring | 画 4 个等高标准单元并拼出 SAR 逻辑与驱动行版图；过子模块 DRC/LVS 并配合顶层拼装 | **Gate 3**：顶层 **Calibre DRC = 0、LVS = Correct**；CDAC 与比较器局部后仿无明显掉点 |
| **第 4 周**<br>Day 22–28 | 协助分析后仿寄生衰减（若掉点，优先修 CDAC 顶极板走线） | 牵头全芯片 PEX（先纯 C 验功能，再 C+CC 测精度）跑最终后仿 FFT 与功耗 | 汇总 **四阶段对比表**（理想行为 $\rightarrow$ 非理想行为 $\rightarrow$ 前仿 $\rightarrow$ 后仿），定稿最终报告与答辩 PPT | **Gate 4**：全芯片后仿 **ENOB $\ge 7.2\text{ bit}$**，完成完整 Top-Down 闭环交付 |
