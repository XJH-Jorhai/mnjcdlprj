# 任务书：8-bit 1 MS/s 全差分单调开关 SAR ADC 行为级仿真、FFT 评估与网表骨架

> **交付对象**：Codex / Python 开发环境  
> **配套报告**：[SAR_ADC_Design_Report.md](SAR_ADC_Design_Report.md)  
> **工艺背景**：TSMC 180nm CMOS，$V_{DD} = V_{ref} = 1.8\text{ V}$，$V_{cm} = 0.9\text{ V}$，$f_s = 1\text{ MS/s}$，$f_{clk} = 10\text{ MHz}$

---

## 一、 任务目标

构建一套干净、可复现的 Python 仿真与分析工具链，实现以下三个目标：
1. **系统级行为仿真**：对 **8-bit 全差分顶极板采样 + 单调开关策略（Monotonic Switching）SAR ADC** 进行精确建模，可视化逐次逼近波形，并量化分析电容失配、比较器失调/噪声及顶极板寄生电容对性能的影响（输出可直接放进课程报告的高清图表）。
2. **通用 Cadence 数据评估工具**：编写独立的 FFT 与静态指标（DNL/INL）分析脚本，后续可直接读取 Cadence ViVA 导出的前仿/后仿 CSV 数据并一键生成报告图表。
3. **参数化 Spectre 网表骨架（同步参考蓝图）**：按模块化子电路写出完整的 Spectre 语法原理图网表骨架，明确每个 MOS 管（G/D/S/B）和电容的拓扑连接关系，方便在 Cadence Virtuoso 中照图画原理图或直接核对网表。

---

## 二、 预期目录结构

请在当前工作区下创建以下目录与文件：

```text
sim/
├── sar_model.py              # 核心：8-bit 差分单调 SAR ADC 行为级模型
├── fft_metrics.py            # 核心：相干采样 FFT、SNR/SNDR/SFDR/THD/ENOB 及 DNL/INL 计算
├── run_behavioral_sim.py     # 主脚本：运行理想仿真、收敛波形、非理想扫描并保存报告图表
├── eval_cadence_csv.py       # 实用工具：读取 Cadence ViVA 导出的 CSV 计算前仿/后仿 FFT 指标
└── outputs/                  # 自动生成：300 dpi 报告图表与汇总 metrics_summary.json

netlist/
└── sar_adc_8b_template.scs   # 可选同步交付：全晶体管级 Spectre 结构网表骨架（含详细引脚注释）
```

**依赖要求**：仅使用标准科学计算库 `numpy`、`matplotlib`、`scipy`（可选），确保无复杂第三方依赖。

---

## 三、 模块详细规格

### 3.1 `sim/sar_model.py` — 8-bit 差分单调开关 SAR ADC 行为模型

1. **默认系统参数**：
   * 分辨率：$B = 8$
   * 电源与基准：$V_{DD} = V_{ref} = 1.8\text{ V}$，$V_{cm} = 0.9\text{ V}$
   * 差分满摆幅：$V_{FS} = 2 V_{ref} = 3.6\text{ V}_{pp}$，$1\text{ LSB} = 3.6 / 256 = 14.0625\text{ mV}$
   * 单位电容：$C_u = 20\text{ fF}$
   * 单边电容权重：`weights = [64, 32, 16, 8, 4, 2, 1]`，另加终端电容 `C_term = 1`（单边总标称电容 $C_{tot} = 128 C_u = 2.56\text{ pF}$）

2. **非理想因素建模接口**（作为可配置参数传入，默认全为 `0` 表示理想模型）：
   * `sigma_cu`：单位电容相对失配标准差（如 `0.01` 表示 1%）。**必须按物理并联生成**：权重为 $w_i$ 的电容由 $w_i$ 个独立采样的单位电容 $C_u^{(j)} \sim \mathcal{N}(C_u, (\sigma_{cu} C_u)^2)$ 求和构成（同理终端电容独立采样 1 个），左右两排（`P` 侧与 `N` 侧）独立生成。
   * `cp_ratio`：单边顶极板寄生电容占总电容比例 $C_{p,top} / C_{tot}$（如 `0.05` 表示 5%）。
   * `v_os`：比较器输入参考静态失调电压（单位 V）。
   * `sigma_noise`：比较器输入参考随机热噪声 RMS（单位 V，每次比较独立采样 $n_k \sim \mathcal{N}(0, \sigma_{noise}^2)$）。

3. **单次转换算法（严格遵循单调开关电荷守恒）**：
   * 输入差分电压 $V_{ip}, V_{in}$（采样时刻直接赋给顶极板：$V_p = V_{ip}, V_n = V_{in}$，所有电容底极板位于 $V_{ref}$）。
   * 依次迭代 $k = 0, 1, \dots, 7$（对应输出码位 $D_7, D_6, \dots, D_0$）：
     1. 比较判决：$v_{diff} = (V_p - V_n) + v_{os} + n_k$，若 $v_{diff} \ge 0$ 则 $d_k = 1$，否则 $d_k = 0$。
     2. 若 $k < 7$（第 $k$ 位对应权重电容 $C_{p,k}$ / $C_{n,k}$）：
        * 若 $d_k == 1$（$V_p$ 较高）：将 `P` 侧第 $k$ 位电容底极板由 $V_{ref}$ 切至 $0$，则
          $$V_p \leftarrow V_p - \frac{C_{p,k}}{C_{tot,p} + C_{p,top}} V_{ref}$$
        * 若 $d_k == 0$（$V_n$ 较高）：将 `N` 侧第 $k$ 位电容底极板由 $V_{ref}$ 切至 $0$，则
          $$V_n \leftarrow V_n - \frac{C_{n,k}}{C_{tot,n} + C_{p,top}} V_{ref}$$
     3. 记录每拍的 `(Vp, Vn)` 轨迹，供绘制逐次逼近波形。
   * 输出无符号 8-bit 整数码 $D_{out} = \sum_{k=0}^{7} d_k \cdot 2^{7-k} \in [0, 255]$（以及二进制位列表 `[d0..d7]` 和轨迹数组）。

---

### 3.2 `sim/fft_metrics.py` — 动态 FFT 与静态 DNL/INL 分析库

1. **相干采样 FFT 指标函数 `compute_fft_metrics(codes, fs, fin_bin=None, window=None)`**：
   * 输入：`codes`（长度 $N$ 的 1D 实数/整数数组，如 $N = 64, 128, 1024$）、采样率 `fs`。
   * 处理：去直流均值 $\rightarrow$ 可选加窗（默认相干采样不加窗 `rect`，也支持 `hann`） $\rightarrow$ 计算单边归一化功率谱（单位 dBFS）。
   * 精确输出字典：
     * `SNR_dB`（排除 DC、基波及前 5 次混叠谐波后的噪声功率）
     * `SNDR_dB`（基波功率 / 除 DC 与基波外所有频点功率之和）
     * `SFDR_dB`（基波功率 / 除 DC 与基波外最大杂散功率）
     * `THD_dB`（基波功率 / 前 5 次谐波总功率，考虑奈奎斯特折叠频率）
     * `ENOB`：$(\text{SNDR} - 1.76) / 6.02$
     * `freqs`, `psd_dB`（用于绘图）
2. **静态 DNL / INL 计算函数 `compute_dnl_inl(adc_func, num_points=256*32)`**：
   * 施加高密度线性斜坡输入覆盖 $[-V_{ref}, +V_{ref}]$，通过码密度统计（Code Density / 跳变点法）计算每个码字的 `DNL[0..255]` 和 `INL[0..255]`（单位 LSB），返回最大/最小 DNL、INL 及是否缺码标志。

---

### 3.3 `sim/run_behavioral_sim.py` — 一键运行并生成报告级图表

运行后自动在 `sim/outputs/` 下生成 4 张高清图（300 dpi，字号清晰，中文/英文标注规范无乱码）和一份 `metrics_summary.json`：

1. **`fig1_sar_convergence.png`**：给定单个直流输入（如 $V_{ip} = 1.35\text{ V}, V_{in} = 0.45\text{ V}$，$\Delta V_{in} = +0.9\text{ V}$），绘制 10 个时钟周期内 `Vtop_p`、`Vtop_n` 及差分残差 `Vtop_p - Vtop_n` 的阶梯逼近波形，并标注各拍判决出的二进制码（作为 Cadence 联调的标准参考波形）。
2. **`fig2_ideal_fft.png`**：理想 8-bit 模型下，采用相干采样（对比 $N=1024, M=293$ 与对齐 Cadence 的 $N=128, M=31$），输入幅度取 $0.99 \times V_{ref}$（防削波），绘制 FFT 频谱图并在图中文本框标注 `SNR / SNDR / SFDR / ENOB`。
3. **`fig3_nonideality_sweep.png`**：3 合 1 子图分析（为报告提供定量设计依据）：
   * **(a) 电容失配扫描**：$\sigma_{cu} \in \{0\%, 0.2\%, 0.5\%, 1\%, 2\%, 3\%, 5\%\}$，每点跑 30 次 Monte Carlo，画 ENOB 均值 $\pm$ 标准差曲线；
   * **(b) 比较器噪声扫描**：$\sigma_{noise} \in [0, 15\text{ mV}]$，画 ENOB 随噪声退化曲线；
   * **(c) 顶极板寄生电容扫描**：$C_{p,top}/C_{tot} \in [0\%, 20\%]$，画有效满摆幅衰减（或增益误差 %）曲线。
4. **`fig4_dnl_inl.png`**：在典型工艺失配（如 $\sigma_{cu} = 1.0\%$）下绘制 8-bit 静态 DNL 与 INL 曲线，标注 `Max |DNL|` 与 `Max |INL|`。

---

### 3.4 `sim/eval_cadence_csv.py` — Cadence 导出 CSV 自动评估工具

编写命令行脚本，支持后续将 Cadence ViVA 导出的仿真数据直接喂入并出图：
* **模式 A（8 路并行数字输出）**：CSV 包含 `time, D7, D6, D5, D4, D3, D2, D1, D0`（模拟电压值），指定采样起始时间 `t_start`、采样周期 `Ts = 1 us`、判决阈值 `vth = 0.9 V`，自动在每个周期的锁存稳定时刻抽取 8-bit 码字。
* **模式 B（直接码字列）**：CSV 包含单列十进制整数码（0~255）。
* 输出：打印 `SNR / SNDR / SFDR / THD / ENOB`，并保存 FFT 频谱图 PNG。
* 附带一个 `--demo` 参数，生成一份模拟的测试 CSV 自测脚本解析功能是否正常。

---

### 3.5 `netlist/sar_adc_8b_template.scs` — Spectre 原理图网表骨架（同步交付）

按 Spectre 语法编写清晰、分层的全晶体管级结构网表模板（严格对齐报告第三章的初始 $W/L$ 尺寸）：
* 顶部集中定义工艺器件宏/注释说明（如 `nmos2v`、`pmos2v`、`mimcap`，标注“在 Cadence TSMC 180nm 环境中按实际 PDK 名称核对”）。
* 包含以下完整子电路（`subckt`），**每个 MOS 管必须显式写出 4 个端口 `(d g s b)`**：
  1. `inv`、`nand2`、`nor2`、`dff_rst`（带异步清零/置位的主从传输门 DFF）
  2. `strong_arm_comp`（Strong-ARM 动态比较器 + 后端 NAND2 SR 锁存器）
  3. `bootstrapped_sw`（简化 PMOS 充电型自举开关，明确标出充电 PMOS 管的 N-well 接至自举高电位节点）
  4. `cdac_8b_single`（$64C \sim 1C + 1C$ 电容阵列 + 按比例缩放的 CMOS 反相器底极板驱动）
  5. `sar_logic_8b_sync`（10 级移位寄存器 + 8 位数据锁存与单调开关控制逻辑）
  6. `sar_adc_8b_top`（顶层互连：2 路自举开关 + 2 路 CDAC + 1 路比较器 + 同步 SAR 逻辑）

---

## 四、 验收标准（交付前自检）

1. `python sim/run_behavioral_sim.py` 可无报错运行，且在 `sim/outputs/` 下生成全部 4 张 PNG 图表与 `metrics_summary.json`。
2. 理想 8-bit 模型（$N=1024, M=293$，满摆幅 99%）的仿真结果必须满足：**$\text{ENOB} \in [7.90, 8.05]\text{ bit}$**，**$\text{SNDR} \in [49.3, 50.2]\text{ dB}$**（验证算法与 FFT 归一化无误）。
3. `python sim/eval_cadence_csv.py --demo` 可无报错跑通并正确还原测试信号 ENOB。
4. `netlist/sar_adc_8b_template.scs` 端口数量、信号命名在所有 `subckt` 定义与例化处完全一致，无悬空或拼写不一致的节点名。
