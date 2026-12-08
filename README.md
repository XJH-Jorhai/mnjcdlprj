# 8-bit 全差分 SAR ADC

三人协作设计一款采用 TSMC 180 nm CMOS 工艺的全差分单调开关 SAR ADC。以下为设计目标。已复现的 Python 行为级结果见[指标汇总](sim/outputs/metrics_summary.json)。

| 分辨率 | 电源 | 采样率 | 前仿 ENOB | 后仿 ENOB |
| --- | --- | --- | --- | --- |
| 8 bit | 1.8 V | 10 MS/s (保底 5 MS/s) | ≥ 7.6 bit | ≥ 7.2 bit |

## 目录导航

| 路径 | 用途 |
| --- | --- |
| [docs/](docs/) | 接口契约、设计报告、任务书与各角色的签核数据 |
| [sim/](sim/) | Python 行为模型、Cadence CSV 评估脚本及基准图表 |
| [veriloga/](veriloga/) | 角色 A 编写的理想模块源文件交付位置 |
| [netlist/](netlist/) | Spectre 子电路网表骨架，用于核对端口顺序 |
| [cadence/](cadence/) | 三个模块库与一个按周交接的顶层集成库 |
| [site/](site/) | 工程看板与成果展示页（GitHub Pages），只需维护 `site/data/project_status.json` |

## 三人分工与交接清单

端口名、顺序、有效极性、电源域、时序及指标预算都以[团队接口契约](docs/TEAM_PLAN_AND_SPEC.md)为准。每个模块库只由对应角色写入，其他成员通过 symbol 实例化。每个 `.oa` 文件同时只由一人编辑。

| 角色与开发分支 | 独占模块库与交付视图 | 顶层与数据交付 |
| --- | --- | --- |
| A · 前端与 CDAC · `feat/role-a-fe` | `cadence/lib_fe_a/` 的自举采样开关、8-bit 差分 CDAC，各交付 schematic、symbol、layout | 在 `veriloga/` 交付 `comp_ideal.va`、`sar_logic_ideal.va`、`sw_ideal.va`。第 1–2 周独占 `lib_top`，搭建闭环和相干采样 testbench。在 `docs/assets/role_a/` 归档开关 SFDR 与耐压截图、CDAC 版图和局部 PEX 对比数据。 |
| B · 比较器与顶层 · `feat/role-b-comp` | `cadence/lib_comp_b/` 的 Strong-ARM 动态比较器、SR 锁存器，各交付 schematic、symbol、layout | 第 3–4 周接管 `lib_top`，交付 floorplan、顶层 layout 和后仿 config。在 `docs/assets/role_b/` 归档低共模与 SS 角延时、热噪声、回踢、MC 失调、顶层 DRC/LVS 通过截图及全芯片后仿 CSV。 |
| C · 数字控制与报告 · `feat/role-c-logic` | `cadence/lib_logic_c/` 的四个等高单元 INV/NAND2/NOR2/DFF、10 拍同步 SAR 逻辑、分级反相器驱动链，各交付 schematic、symbol、layout | 在 `docs/assets/role_c/` 归档 SS 角数字时序、64C 建立波形、逻辑版图与 DRC/LVS 截图。维护[设计报告](docs/SAR_ADC_Design_Report.md)，交付最终 PDF、答辩 PPT 及理想行为、非理想行为、前仿、后仿四阶段指标汇总表。最终 PPT 放在 `docs/`，不要放进被忽略的 `ppt/` 课件目录。 |

Gate 2 签核时，A 关闭顶层编辑视图，提交并合并顶层版本。B 核对交接提交后，从该版本继续编辑 `cadence/lib_top/`。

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

在 Cadence 工作站加载 IC618 环境，从仓库根目录执行 `cp cds.lib.template cds.lib`。在本地 `cds.lib` 中取消 `DEFINE tsmc18rf` 行的注释，将占位符替换为本人获授权的工艺库目录。工艺库逻辑名全员统一保持 `tsmc18rf`，不得改名，否则其他成员打开你的库时找不到关联的工艺库。确认机房默认库配置可由 `SOFTINCLUDE` 读取，再从该目录启动 Virtuoso，在 Library Manager 核对工艺库和四个团队库。首次建库时按机房流程关联对应工艺库。

## Git 分支与每周签核

1. 从最新 `main` 创建表中对应角色分支，例如 `git switch -c feat/role-a-fe`。后续工作切回已有分支。
2. 保存并关闭本次编辑的 Cadence 视图。提交前运行 `git status --short`，按路径暂存本人负责的文件，用 `git diff --cached --name-only` 再核对一次。
3. 全员严禁提交本地 PDK、标准单元工艺库、个人 `cds.lib`、课程课件、Spectre 波形（`simulation/`、`psf/`）、Calibre 临时库（`svdb/`）及 `*.cdslck` 锁文件。为守住这条红线，`.gitignore` 会静默忽略路径或文件名含 `pdk`、`tsmc18` 字样的文件，因此 cell、截图和 CSV 命名都要避开这些字样。提交前运行 `git status --short --ignored cadence docs/assets`，确认本人交付物没有出现在 `!!` 忽略行里。
4. 推送角色分支并提交 Pull Request。按接口契约核对本周指标，Gate 1–4 签核后合并到 `main` 并打标签，例如前仿通过用 `v1-pre-sim`，版图 LVS 通过用 `v2-layout-lvs`。

## GitHub 在团队中的四个用途

- **统一接口。** 接口改动通过 Pull Request 更新同一份团队契约，三人可在同一提交下核对端口、极性、电源域和预算。
- **交接模块。** 模块负责人提交干净的原理图、符号和版图。集成人员在 `main` 执行 `git pull --ff-only`，在 `lib_top` 中依次接入 B、A、C 的模块并运行混合仿真。
- **复现签核版本。** 每周 Gate 标签指向当时通过的版本。需要复查前仿基线时，可用 `git switch -c review-pre-sim v1-pre-sim` 从该签核点恢复工作。
- **共享报告证据。** 将轻量前仿与后仿 CSV、FFT 图和 DRC/LVS 截图按角色归档。角色 C 据此汇总四阶段性能，完成报告与答辩 PPT。
