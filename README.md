# 8-bit 全差分 SAR ADC

**本次课程设计以整机晶体管级前仿和实验报告为交付终点。** 设计采用 TSMC 180 nm、1.8 V、10 MS/s 全差分单调切换架构。已有版图保留作扩展，递交不再等待全芯片布局、DRC/LVS、PEX 或后仿。

[课程报告 PDF](docs/SAR_ADC_Course_PreSim.pdf) · [报告源码](report/) · [ABC 顶层和复跑方法](netlist/top/) · [团队接口](docs/TEAM_PLAN_AND_SPEC.md) · [历史设计记录](docs/SAR_ADC_Design_Report.md)

## 当前版本

| 角色 | 联调输入 | 核对重点 |
|---|---|---|
| A | [R06P4W12 自举开关和 MIM 阵列](netlist/veriloga/a_candidates/role_a_r06p4w12.scs) | 每侧 128 单位。联调用 R06P4W12 独立网表，未回写 OA。`netlist/role_a/` 中的 W6 版本保留作对照。 |
| B | [H2b 和 NAND 型 SR](netlist/role_b/) | W2 的 [OA 库](cadence/lib_comp_b/) 已补齐 SR。联调用加前缀的闭环网表。 |
| C | [同步 SAR 与两组底板驱动](netlist/veriloga/role_c_export.scs) | 最高位 8/16 µm，eval 直连。 |
| 整机 | [顶层封装](netlist/top/sar_adc_8b.scs) · [Spectre 测试台](netlist/top/bench.scs) | 用[版本清单](netlist/top/baseline.json)核对子电路和测试条件。外部提供 PRE、时钟、输入与理想供电。SMP 和 eval 来自 C。 |

在仓库根目录运行 `python netlist/top/run.py --check`。该命令离线复核已归档的三组整机前仿与 TT 斜坡，无需工艺模型。TT 和 SS 各 256 点，FF 64 点，合计 576 帧数字捕获一致。前仿数据见 [复算结果](docs/assets/role_b/gate2/metrics.json) 和 [复位与三角静态区间](docs/assets/role_c/ac_followup/README.md)。满码过冲、器件应力和小差分判决的适用范围见课程报告。

B 负责整机前仿收尾。C 已交接[六帧时序核对与波形定位](docs/assets/role_c/ABC_TIMING_HANDOVER.md)，暂停重复仿真，按最终结果汇总报告。

## 本地快速上手

在仓库根目录使用 Python 3、NumPy 和 Matplotlib。运行行为级仿真可重建 `sim/outputs/` 下的四幅图和指标 JSON。

```sh
python -m pip install -r requirements.txt
python sim/run_behavioral_sim.py
```

对 Cadence 导出的十进制码 CSV，以下示例使用 10 MS/s、1024 点、第 293 个相干频点。将文件名和参数换成本次采集值。对于随时间记录的八位总线 CSV，用 `--t-start` 指定首个稳定输出的采样时刻（秒）。

```sh
python sim/eval_cadence_csv.py codes.csv --fs 10000000 --count 1024 --fin-bin 293
```

**整机复现**请从 [Spectre 顶层](netlist/top/README.md) 进入。仓库中的 `cadence/lib_fe_a/` 和 `cadence/lib_top/` 目前只有说明文件，无法直接打开 R06P4W12 或整机的 OA 原理图。若另用本地 Virtuoso 顶层，请核对实际导出的三份网表和 config 绑定。

**浏览 B、C 的 OA 原理图**时，在 IC618 环境中检查本地 `cds.lib`。首次配置且文件不存在时，可从 `cds.lib.template` 复制。保留本机原有设置，按授权目录映射工艺库 `tsmc18rf`，确认默认库可用。按 [B 的 W2 绑定说明](netlist/role_b/README.md) 核对 `lib_comp_b` 和 `lib_logic_c`。如需对照旧库，另行映射 `lib_comp_b_h2b`。在 Library Manager 中打开 `lib_comp_b/strong_arm_comp_buf` 和 `lib_logic_c/sar_logic_8b_sync`。

## 协作与文件范围

各角色独立维护对应 OA 库。修改视图前确认无人同时写入，关闭视图后核查 Git 清单。团队通过 GitHub PR 共享前仿网表、脚本、轻量数据和报告。早期模板与候选保留用于对照。

严禁提交本地 PDK、标准单元工艺库、个人 `cds.lib`、课程课件、Spectre 波形（`simulation/`、`psf/`）、Calibre 临时库（`svdb/`）及 `*.cdslck` 锁文件。为守住这条红线，`.gitignore` 会静默忽略路径或文件名含 `pdk`、`tsmc18` 字样的文件，因此 cell、截图和 CSV 命名都要避开这些字样。提交前运行 `git status --short --ignored cadence docs/assets`，确认本人交付物没有出现在 `!!` 忽略行里。
