# [TASK ORDER: WO-C-01] 角色 C（数字控制 + 底极板驱动链）Week 1 前仿建设与验证

> **工单执行方**：Codex（操作 Cadence IC618 / Spectre 环境）  
> **验收方**：角色 C 负责人 + 架构评审  
> **目标规格**：TSMC 180nm CMOS · 8-bit **10 MS/s**（主时钟 $f_{clk} = 100\text{ MHz}$，半周期 $5\text{ ns}$）· 电源 $1.8\text{ V}$  
> **接口契约**：[TEAM_PLAN_AND_SPEC.md](TEAM_PLAN_AND_SPEC.md) · **网表蓝图**：[sar_adc_8b_template.scs](../netlist/sar_adc_8b_template.scs)

---

## 一、 环境与工艺库核对（已从本地试跑记录确认）

1. **Cadence 目标库**：`cadence/lib_logic_c`（关联 `tsmc18rf`；切勿修改 `lib_fe_a`、`lib_comp_b`、`lib_top`）。
2. **Spectre 工艺模型**（已验证路径）：
   * `include "/home/IC/Tech/tsmc180_course/rf/models/spectre/cor_std_mos.scs" section=tt`（同时覆盖 `ss`、`ff`）
   * `include "/home/IC/Tech/tsmc180_course/rf/models/spectre/cr018gpii_v1d0.scs" section=stat_noise`
   * 1.8V 核器件 Spectre 模型名为 **`nch` / `pch`**（Virtuoso 原理图对应 `tsmc18rf` 的 1.8V MOS 单元，建图前需核对 PDK 实例参数 `w` 是总宽还是单指宽）。
3. **电源域红线**：
   * 数字逻辑单元（`inv`, `nand2`, `nor2`, `tg`, `dff_rst`, `dff_en`, `sar_logic_8b_sync`）使用 **`dvdd` / `dgnd`**；
   * CDAC 底极板驱动链（`cdac_drv_7b`）使用 **`vref` / `vss_dac`**。

---

## 二、 需在 `lib_logic_c` 中构建的 8 个子电路（`schematic` + `symbol`）

所有器件默认沟长 $L = 180\text{ nm}$，端口名、顺序与极性必须 100% 严格对齐接口契约与网表蓝图：

1. **6 个基础数字单元**：
   * `inv (a y dvdd dgnd)`：初值 $W_n = 0.6\text{ }\mu\text{m}, W_p = 1.5\text{ }\mu\text{m}$
   * `nand2 (a b y dvdd dgnd)`：串联 $W_n = 1.2\text{ }\mu\text{m}$，并联 $W_p = 1.5\text{ }\mu\text{m}$
   * `nor2 (a b y dvdd dgnd)`：并联 $W_n = 0.6\text{ }\mu\text{m}$，串联 $W_p = 3.0\text{ }\mu\text{m}$
   * `tg (a b en en_b dvdd dgnd)`：$W_n = 0.6\text{ }\mu\text{m}, W_p = 1.5\text{ }\mu\text{m}$
   * `dff_rst (d clk arst aset q dvdd dgnd)`：3 `inv` + 4 `tg` + 4 `nand2`（正边沿主从传输门 DFF，高有效异步复位/置位）
   * `dff_en (d en clk arst q dvdd dgnd)`：1 `inv` + 2 `tg` + 1 `dff_rst`
2. **10 拍同步 SAR 控制逻辑**：
   * `sar_logic_8b_sync (clk rst outp outn smp eval sp6 sp5 sp4 sp3 sp2 sp1 sp0 sn6 sn5 sn4 sn3 sn2 sn1 sn0 d7 d6 d5 d4 d3 d2 d1 d0 dvdd dgnd)`
   * 必须保留加固设计：`smp` 经 `dff_rst` 寄存防毛刺；`cdac_rst = q1 | rst` 在第 2 采样拍清零 `XP6..XN0` 消除 `q9 → q0` 末拍保持时间冒险；`eval = (~smp) & (~clk)`。
3. **CDAC 底极板分级反相器驱动链**：
   * `cdac_drv_7b (s6 s5 s4 s3 s2 s1 s0 bp6 bp5 bp4 bp3 bp2 bp1 bp0 vref vss_dac)`
   * **极性铁律**：`s[k] = 0 → bp[k] = vref (1.8 V)`；`s[k] = 1 → bp[k] = vss_dac (0 V)`（奇数级反相）。
   * **10 MS/s 尺寸调优权限**：初值参考网表（`drv6` $W_n=8\text{ }\mu\text{m}, W_p=16\text{ }\mu\text{m}$ 逐位减半）。若在 **SS 85°C** 下驱动 $64C = 1.28\text{ pF}$ 无法满足 `< 3.0 ns` 建立指标，允许放大 `drv6 / drv5` 尺寸或采用 3 级反相缓冲链（如 1× → 4× → 16×，保持总反相极性），并在验收报告中记录最终定稿尺寸。

---

## 三、 必须执行的 4 项 Spectre 晶体管级仿真与硬验收标准

所有仿真电源电压为 $1.8\text{ V}$（SS 角可附加验证 $1.62\text{ V}$ 或保持标称 $1.8\text{ V}$ 并在日志中注明），时钟 $f_{clk} = 100\text{ MHz}$（周期 $10\text{ ns}$，上升/下降时间 $100\text{ ps}$）：

| 编号 | 测试项目 | 仿真条件与工艺角 | 硬验收指标（Pass Criteria） |
| :---: | :--- | :--- | :--- |
| **T1** | `dff_rst` 单元功能与延时 | `TT 27°C` & **`SS 85°C`** | `arst/aset` 异步动作正常，上升沿采样干净；SS 85°C 下 $t_{ck2q} < 0.5\text{ ns}$ |
| **T2** | `sar_logic_8b_sync` 10 拍全功能验证 | `TT 27°C` & **`SS 85°C`**，连续喂至少 3 帧码字：`11000000` (192)、`01010101` (85)、`10101010` (170) | ① `smp` 每 10 拍高电平 20 ns 无毛刺；② `eval` 仅在 `q2..q9` 低半拍高 5 ns；③ `sp/sn` 在 `q1` 拍统一清零；④ `d[7:0]` 3 帧全部准确锁存并整帧保持 100 ns，**无竞争冒险** |
| **T3** | `cdac_drv_7b` 最大位 $64C$ 建立时间 | **`SS 85°C`**，`bp6` 接 $1.28\text{ pF}$ 电容负载（由真实 `sar_logic_8b_sync` 驱动 `s6`） | ① `clk↑ → s6 / bp6` 逻辑+驱动传输延时 $t_{ck2q} + t_{drv} < 1.5\text{ ns}$；② `bp6` 从 $1.8\text{ V}$ 跌落至 **$< 7\text{ mV}$（$0.5\text{ LSB}$）总建立时间 $< 3.0\text{ ns}$** |
| **T4** | 100 MHz 平均动态功耗 | `TT 27°C` & `FF 27°C`，带模拟双边 CDAC 负载（$2 \times 128 C_u$）连续多帧平均 | 逻辑（`dvdd`）+ 驱动（`vref`）**总平均动态功耗 $< 800\text{ }\mu\text{W}$**（分别报告逻辑与驱动功耗占比） |

---

## 四、 交付物与命名红线（供验收方检查）

1. **Virtuoso 库交付**：
   * 完成 `lib_logic_c` 中全部 8 个 cell 的 `schematic` 与 `symbol`（均通过 `Check and Save`，0 Error）；
   * 关闭 Virtuoso 后，按 `clouddisk/00_网盘交接指南（必读）.md` 打包纯净的 `lib_logic_c_W1.tar.gz` 放入 `clouddisk/Gate1_W1_单模块前仿/role_c/`（严禁含 `*.cdslck`、`simulation/`、`psf/`）。
2. **可视化验收证据（放入 `docs/assets/role_c/`，严禁文件名含 `tsmc18` 或 `pdk`！）**：
   * `docs/assets/role_c/sar_timing_ss.png`：SS 85°C 下多帧 `clk / rst / smp / eval / sp6 / sn6 / d7..d0` 时序波形图；
   * `docs/assets/role_c/cdac_64c_settling_ss.png`：SS 85°C 下 `clk → s6 → bp6`（$1.28\text{ pF}$ 负载）建立放大图，标出 $t_{50\%}$ 与 $< 7\text{ mV}$ 建立时刻；
   * `docs/assets/role_c/w1_role_c_metrics.json`：汇总 T1–T4 在 TT / SS / FF 下的实测数值、最终定稿 $W/L$ 尺寸表及 Pass/Fail 判定。
3. **禁止事项**：严禁向 Git 暂存任何 PDK 文件、`cds.lib`、`*.cdslck`、Spectre 原始波形目录（`psf/`、`simulation/`、`*.raw`）。

---

## 五、 回执协议（Execution Receipt Protocol）

完成后严禁输出冗长过程流水账，必须以固定格式的 `[CODEX_RECEIPT]` 结尾；任意一条 Gate 未通过时，`status` 必须标 `PARTIAL` 或 `BLOCKED`，不得标 `DONE`：

```text
[CODEX_RECEIPT]
order_id: WO-C-01
status: <DONE | PARTIAL | BLOCKED>
artifacts:
  - cadence/lib_logic_c/（8 个 cell 的 Virtuoso schematic + symbol）
  - clouddisk/Gate1_W1_单模块前仿/role_c/lib_logic_c_W1.tar.gz（纯净打包库）
  - docs/assets/role_c/sar_timing_ss.png（SS 85°C 多帧时序图）
  - docs/assets/role_c/cdac_64c_settling_ss.png（SS 85°C 64C 建立放大图）
  - docs/assets/role_c/w1_role_c_metrics.json（实测指标与定稿 W/L 尺寸表）
gate_results:
  - Gate-1 (T1 dff_rst 延时): TT=<x> ns, SS 85°C t_ck2q=<x> ns (< 0.5 ns) (PASS | FAIL)
  - Gate-2 (T2 SAR 10拍功能): 3/3 测试码 [192, 85, 170] 锁存一致, smp/eval/cdac_rst 波形无冒险 (PASS | FAIL)
  - Gate-3 (T3 64C 建立时间): SS 85°C t_ck2q+t_drv=<x> ns (< 1.5 ns), bp6<7mV 建立=<x> ns (< 3.0 ns) (PASS | FAIL)
  - Gate-4 (T4 动态功耗与红线): TT/FF 100 MHz 总功耗=<x>/<x> uW (< 800 uW), 打包库 0 cdslck/PDK 残留 (PASS | FAIL)
anomalies:
  - <列出驱动尺寸调优变更、未覆盖工艺角/电压条件或遗留告警；无则写 None>
```
