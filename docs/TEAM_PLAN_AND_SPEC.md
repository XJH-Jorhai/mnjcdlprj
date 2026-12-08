# 8-bit 10 MS/s SAR ADC 三人分工方案与子模块指标确定细则

> **适用项目**：TSMC 180nm CMOS，8-bit 10 MS/s 全差分单调开关 SAR ADC（保底 5 MS/s，全定制前仿 + 版图 + PEX 后仿）  
> **参考蓝图**：[SAR_ADC_Design_Report.md](SAR_ADC_Design_Report.md) · [sar_adc_8b_template.scs](../netlist/sar_adc_8b_template.scs)  
> **设计方法学**：Top-Down（行为级反推指标 $\rightarrow$ Verilog-A 逐级混合替换 $\rightarrow$ 全晶体管前仿 $\rightarrow$ 局部优先 PEX $\rightarrow$ 全芯片后仿签核）

---

## 一、 三人角色分工、建议基础与工作量评估

本方案按**“模拟前端 / 模拟判决+顶层 / 数字控制”**切分为三个接口极少、可高度并行的角色（暂以角色 A / B / C 编号，由三位同学根据兴趣与基础自由认领）。为了防止单一模块工作量失衡，已将**顶层测试平台、顶层版图拼装、报告总装**三项公共任务均衡分摊到三位成员名下，确保总工作量基本保持 **1 : 1 : 1**。

| 角色 | 方向属性 | 核心负责模块 | 公共统筹职责 | 建议背景/基础 | 工作量占比拆分 |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **角色 A** | **偏模拟 + 版图细致型** | 1. 栅压自举采样开关（2 路）<br>2. 8-bit 差分单调 CDAC 电容阵列（$2 \times 128 C_u$） | 搭建 Cadence **Verilog-A 顶层闭环**与相干采样 Testbench（衔接 `eval_cadence_csv.py`） | 熟悉 RC 建立、信号线性度（FFT/SFDR），画阵列版图有耐心 | 原理图与前仿 30%<br>电容阵列版图 45%<br>顶层闭环搭建 25% |
| **角色 B** | **偏模拟核心 + 系统集成型** | 1. Strong-ARM 动态比较器<br>2. 后端 NAND2 SR 锁存器 | 牵头 **顶层 Floorplan 规划、顶层版图拼装、模数隔离（Guard Ring）与全芯片 PEX 签核** | 对 MOS 管瞬态开关、失调/热噪声/回踢感兴趣，具备整体把控意识 | 比较器电路与深仿 35%<br>比较器对称版图 25%<br>顶层拼装与 PEX 40% |
| **角色 C** | **偏数字逻辑 + 时序型** | 1. 4 个标准数字单元（`INV/NAND2/NOR2/DFF`）<br>2. 8-bit 同步 SAR 控制逻辑<br>3. CDAC 底极板分级反相器驱动链 | 负责 **四阶段性能对比数据汇总** 与 **最终课程报告 / 答辩 PPT 总装** | 熟悉数字电路（数电/触发器/建立保持时间），无需复杂模拟偏置基础 | 数字逻辑与时序前仿 40%<br>标准行版图排布 35%<br>数据整理与报告总装 25% |

> **选岗小贴士**：
> * 对模拟电路零基础但**数电/逻辑/写代码**比较顺手的同学 $\rightarrow$ 优先认领 **角色 C**；
> * 想重点体验**模拟核心器件仿真 + 芯片顶层集成**的同学 $\rightarrow$ 优先认领 **角色 B**；
> * 喜欢**信号频谱/线性度（通信背景友好）+ 规则阵列版图**的同学 $\rightarrow$ 优先认领 **角色 A**。

---

## 二、 全队统一“接口宪法”（Day 1 强制冻结）

为保证第 2 周“逐级混合替换”和第 3 周“顶层版图拼装”无缝对接，三位成员**必须严格遵守**以下端口命名、电源域与极性约定（与加固版网表 [sar_adc_8b_template.scs](../netlist/sar_adc_8b_template.scs) 100% 一致）：

### 2.1 电源与地命名规范
* 模拟域：`avdd`（$1.8\text{ V}$）、`agnd`（$0\text{ V}$），供电给自举开关、比较器；
* 基准域：`vref`（$1.8\text{ V}$）、`vss_dac`（$0\text{ V}$），供电给 CDAC 底极板反相器驱动（顶层测试时与 `avdd/agnd` 短接，版图内独立星型走线）；
* 数字域：`dvdd`（$1.8\text{ V}$）、`dgnd`（$0\text{ V}$），供电给 SAR 控制逻辑。

### 2.2 跨模块信号接口表

| 信号名 | 方向（源 $\rightarrow$ 宿） | 电平与有效极性 | 时序与功能说明 |
| :--- | :--- | :--- | :--- |
| `vip`, `vin` | 外部 $\rightarrow$ A | $0\sim 1.8\text{ V}$，$V_{cm}=0.9\text{ V}$ | 差分模拟输入，满摆幅 $3.6\text{ V}_{pp}$ |
| `vtop_p`, `vtop_n` | A $\rightarrow$ B | 模拟电压（敏感高阻节点） | CDAC 顶极板，接比较器差分正/负输入 |
| `clk` | 外部 $\rightarrow$ C | $100\text{ MHz}$ 方波（$0/1.8\text{ V}$） | 主时钟（周期 $10\text{ ns}$，50% 占空比） |
| `rst` | 外部 $\rightarrow$ C | 高电平有效（Active High） | 异步复位，仅在仿真初始释放一次 |
| `smp` | C $\rightarrow$ A | 高电平采样（`q0, q1` 拍为 `1`） | 持续 $20\text{ ns}$；`1 → 0` 下降沿为精确采样时刻 |
| `eval` | C $\rightarrow$ B | `eval = (~smp) & (~clk)` | `eval=0` 复位预充（$5\text{ ns}$）；`eval=1` 比较判决（$5\text{ ns}$） |
| `outp`, `outn` | B $\rightarrow$ C | 互补数字电平（$0/1.8\text{ V}$） | `vtop_p > vtop_n` 时 `outp=1, outn=0`；SR 锁存保持至下一拍 |
| `sp[6:0]`, `sn[6:0]` | C $\rightarrow$ A（底极板驱动） | **`0` $\rightarrow$ 底极板接 `vref`**<br>**`1` $\rightarrow$ 底极板切至 `vss`** | `sp6/sn6` 控制 $64C$，…，`sp0/sn0` 控制 $1C$；在 `q1` 拍统一清零 |
| `d[7:0]` | C $\rightarrow$ 外部 | $0/1.8\text{ V}$ 并行输出 | `q9 → q0` 上升沿统一更新并保持整帧（$100\text{ ns}$） |

---

## 三、 子模块指标确定细则（由行为级仿真定量反推）

根据前阶段 Python 行为级仿真与非理想容差扫描结果（见 [行为级指标](../sim/outputs/metrics_summary.json)），系统总预算目标为：**采样率 $10\text{ MS/s}$（保底 $5\text{ MS/s}$）、前仿 $\text{ENOB} \ge 7.6\text{ bit}$（$\text{SNDR} \ge 47.5\text{ dB}$）、后仿 $\text{ENOB} \ge 7.2\text{ bit}$、总功耗 $< 1.2\text{ mW}$**。现将总预算定量分解到三个子模块，作为各成员的**验收签核标准**：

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

## 四、 4 周并行推进与四道签核卡点（Gates）

| 周期 | 角色 A（前端 + CDAC） | 角色 B（比较器 + 顶层） | 角色 C（数字 + 报告） | 阶段签核卡点（Gate） |
| :--- | :--- | :--- | :--- | :--- |
| **第 1 周**<br>Day 1–7 | Day 1–2 搭好极简 Verilog-A 顶层闭环；Day 3–7 完成自举开关 + CDAC 原理图与线性度前仿 | 完成 Strong-ARM + SR 锁存器原理图；完成低共模延时、SS 角、噪声、回踢与 MC 失调仿真 | 完成 4 个标准单元、10 拍同步 SAR 逻辑与驱动链原理图；验证 SS 角时序与 $64C$ 建立 | **Gate 1**：Verilog-A 顶层理想 ENOB $\approx 7.9\sim 8.0\text{ bit}$；三子模块各自前仿全部达标 |
| **第 2 周**<br>Day 8–14 | 按 **B $\rightarrow$ A $\rightarrow$ C** 顺序逐级替换进顶层跑混合仿真；全合体跑 64/128 点 FFT 与 TT/SS/FF 工艺角 | 协助混合替换 Debug（重点排查低共模与回踢）；Day 14 牵头敲定三人 **顶层 Floorplan 与出线层** | 接入顶层完成全晶体管联调；用 `eval_cadence_csv.py` 导出前仿频谱与功耗数据 | **Gate 2**：全晶体管前仿 **ENOB $\ge 7.5\sim 7.6\text{ bit}$**；**冻结原理图**，不再大改拓扑 |
| **第 3 周**<br>Day 15–21 | 画 CDAC 共质心/对称 MIM 阵列 + 外围 Dummy 环 + 自举开关版图；过 DRC/LVS 后**优先提 C+CC 局部后仿** | 画比较器严格镜像对称版图；过 DRC/LVS 后**优先提 C+CC 局部后仿**；Day 20–21 牵头顶层拼装与 Guard Ring | 画 4 个等高标准单元并拼出 SAR 逻辑与驱动行版图；过子模块 DRC/LVS 并配合顶层拼装 | **Gate 3**：顶层 **Calibre DRC = 0、LVS = Correct**；CDAC 与比较器局部后仿无明显掉点 |
| **第 4 周**<br>Day 22–28 | 协助分析后仿寄生衰减（若掉点，优先修 CDAC 顶极板走线） | 牵头全芯片 PEX（先纯 C 验功能，再 C+CC 测精度）跑最终后仿 FFT 与功耗 | 汇总 **四阶段对比表**（理想行为 $\rightarrow$ 非理想行为 $\rightarrow$ 前仿 $\rightarrow$ 后仿），定稿最终报告与答辩 PPT | **Gate 4**：全芯片后仿 **ENOB $\ge 7.2\text{ bit}$**，完成完整 Top-Down 闭环交付 |
