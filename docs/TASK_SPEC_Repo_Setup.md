# 任务书：8-bit SAR ADC 轻量级 GitHub 团队仓库初始化与目录规范

> **交付对象**：Codex  
> **目标**：将当前工作区整理为干净、轻量（$< 5\text{ MB}$）、零二进制冲突的 **三人协作 IC 设计 Git 仓库**，并完成本地初始化与安全检查，准备推送至 GitHub（**建议设为 Private 私有仓库**）。

---

## 一、 最高优先级安全与轻量化红线（严禁入库！）

检查当前工作区发现本地存在 **`tsmc180(1)/`**（台积电 180nm PDK 及 `tsmc18scx` 标准单元库）与 **`ppt/`**（课程课件）。在执行任何 `git add` 之前，**必须**先写入 `.gitignore` 彻底屏蔽以下内容：

1. **工艺库与 NDA 文件（绝对禁止上传！）**：
   * `tsmc180*/`、`*tsmc18*`、`*pdk*`、`*.tar`、`*.tgz`、`*.gz`、`*.zip`
   * 本地个人路径配置文件 `cds.lib`（仓库仅提交模板 `cds.lib.template`）
2. **课程大文件**：
   * `ppt/`
3. **Cadence IC618 / Spectre / Calibre 缓存、锁文件与波形**：
   * 锁文件与日志：`*.cdslck`、`*.lck`、`CDS.log*`、`panic.log`、`.cadence/`、`*.log`
   * Spectre 仿真产物：`simulation/`、`psf/`、`*.psf/`、`*.raw`、`*.wdb`、`*.dc`、`*.tran*`、`*.ac`
   * Calibre 产物：`svdb/`、`*.calibre.db`、`*.drc.results`、`*.lvs.report`、`*.pex.netlist*`、`lvs.rep*`
   * 临时试跑目录：`sim/outputs/demo/`、`sim/outputs/tsmc180_nmos_dc/`
4. **Python / LaTeX / OS 垃圾**：
   * `__pycache__/`、`*.pyc`、`.venv/`、`.DS_Store`、`Thumbs.db`、`*.aux`、`*.toc`、`*.out`、`*.fls`、`*.fdb_latexmk`

---

## 二、 目标仓库目录结构与现有文件归位

请将当前工作区整理为以下清晰、轻量的目录结构（**不要删除 `tsmc180(1)/` 和 `ppt/`，只把它们留在本地并被 `.gitignore` 忽略！**）：

```text
mnjcdlprj/
├── README.md                          # 新建：项目简介、三人分工速查、本地 PDK 挂载步骤、Git 协作规范
├── .gitignore                         # 新建：完整 Cadence IC618 + TSMC PDK + Python 屏蔽规则
├── cds.lib.template                   # 新建：Cadence 库挂载模板（每人本地复制为 cds.lib 并填 PDK 路径）
├── docs/                              # 文档目录
│   ├── SAR_ADC_Design_Report.md       # 移自根目录（同步修正图链接路径为 ../sim/outputs/fig*.png）
│   ├── SAR_ADC_Design_Report_v1.pdf   # 移自根目录
│   ├── TEAM_PLAN_AND_SPEC.md          # 移自根目录（同步修正对 docs/netlist 的相对链接）
│   ├── TASK_SPEC_Behavioral_Sim.md    # 移自根目录
│   └── TASK_SPEC_Repo_Setup.md        # 本任务书（可归档于 docs/）
├── sim/                               # Python 行为级仿真与 Cadence CSV 评估套件（保持不变）
│   ├── sar_model.py
│   ├── fft_metrics.py
│   ├── run_behavioral_sim.py
│   ├── eval_cadence_csv.py
│   └── outputs/
│       ├── fig1_sar_convergence.png
│       ├── fig2_ideal_fft.png
│       ├── fig3_nonideality_sweep.png
│       ├── fig4_dnl_inl.png
│       └── metrics_summary.json
├── veriloga/                          # 新建：存放极简理想 Verilog-A 占位模块（用于逐级混合替换）
│   └── README.md                      # 简述用途与端口对齐要求
├── netlist/                           # Spectre 原理图网表骨架（保持不变）
│   └── sar_adc_8b_template.scs
└── cadence/                           # 新建：4 个物理隔离的 Virtuoso 子库目录（防 .oa 二进制合并冲突）
    ├── lib_fe_a/README.md             # 角色 A 独占：自举采样开关 + 8-bit 差分 CDAC
    ├── lib_comp_b/README.md           # 角色 B 独占：Strong-ARM 动态比较器 + SR 锁存器
    ├── lib_logic_c/README.md          # 角色 C 独占：4 个标准数字单元 + 同步 SAR 逻辑 + 驱动链
    └── lib_top/README.md              # 顶层集成：sar_adc_8b_top、tb_top、Verilog-A 与 config 视图
```

---

## 三、 关键新建文件内容要求

### 3.1 `cds.lib.template`
提供简洁的 Cadence `cds.lib` 模板，包含：
* `SOFTINCLUDE $CDSHOME/share/cdssetup/dfII/cds.lib`（或注释提示机房环境默认 `cds.lib`）
* 注释占位：`# DEFINE tsmc18rf <替换为你的本地 TSMC180 PDK 路径>`
* 四个团队库定义：
  * `DEFINE lib_fe_a ./cadence/lib_fe_a`
  * `DEFINE lib_comp_b ./cadence/lib_comp_b`
  * `DEFINE lib_logic_c ./cadence/lib_logic_c`
  * `DEFINE lib_top ./cadence/lib_top`

### 3.2 `README.md`
需简洁实用，包含以下 5 块内容：
1. **项目简介**：TSMC 180nm CMOS、8-bit 1 MS/s 全差分单调开关 SAR ADC（核心指标表：1.8V / 1 MS/s / 前仿 ENOB ≥ 7.6 bit / 后仿 ENOB ≥ 7.2 bit）。
2. **目录导航**：一句话说明 `docs/`、`sim/`、`veriloga/`、`netlist/`、`cadence/` 的用途。
3. **三人分工与接口隔离规则**：明确 4 个独立 Library 的写权限归属（每人只改自己的 `lib_*`，不互碰 `.oa` 二进制文件）；指向 `docs/TEAM_PLAN_AND_SPEC.md` 作为唯一接口契约。
4. **快速上手（本地环境配置）**：
   * 复现 Python 行为级仿真：`python sim/run_behavioral_sim.py`
   * 评估 Cadence 导出 CSV：`python sim/eval_cadence_csv.py ...`
   * Cadence 挂载步骤：复制 `cds.lib.template` 为 `cds.lib`，填入本地 TSMC 180nm PDK 路径（切勿提交 `cds.lib`）。
5. **Git 分支与提交流程**：
   * `main` 为每周 Gate 签核主干；
   * 个人开发分支：`feat/role-a-fe`、`feat/role-b-comp`、`feat/role-c-logic`；
   * 提交前必须检查 `git status`，确保无 PDK、波形缓存、`.cdslck` 锁文件。
6. **GitHub 在本团队中的 4 大核心作用**（务必写入 `README.md`，让全员明确为什么用它）：
   * **唯一接口契约中心**：所有端口名、极性、电源域、指标预算以仓库内 `docs/TEAM_PLAN_AND_SPEC.md` 为准，防止微信群聊天记录刷屏导致接口对不上；
   * **轻量级模块交接通道**：每人只需在各自独立库（`cadence/lib_*`）提交纯净的原理图/符号/版图，队友一键 `git pull` 即可拉入 `lib_top` 做逐级混合替换仿真，告别微信反复发压缩包；
   * **可追溯的版本保险箱**：每周 Gate 1~4 合并到 `main` 并打标签（如 `v1-pre-sim`、`v2-layout-lvs`），一旦后仿或改版图改崩，随时一行命令回滚到上一个可用版本；
   * **数据与报告统一沉淀**：前仿/后仿导出的轻量 `.csv`、FFT 频谱图、DRC/LVS 截图统一归档，角色 C 随时汇总成最终报告与答辩 PPT。
7. **三人分角色提交物清单**（务必写入 `README.md`）：
   * **角色 A（前端 + CDAC）提交物**：
     * `veriloga/`：极简理想 Verilog-A 占位模块（`comp_ideal.va`、`sar_logic_ideal.va`、`sw_ideal.va`）；
     * `cadence/lib_fe_a/`：自举开关与 8-bit 差分 CDAC 的 `schematic`、`symbol`、`layout`；
     * `cadence/lib_top/`（第 1–2 周）：顶层闭环与相干采样 Testbench；
     * `docs/assets/role_a/`：自举开关 SFDR/耐压截图、CDAC 版图与局部 PEX 对比数据（`.png` / 轻量 `.csv`）。
   * **角色 B（比较器 + 顶层集成）提交物**：
     * `cadence/lib_comp_b/`：Strong-ARM 比较器 + SR 锁存器的 `schematic`、`symbol`、`layout`；
     * `cadence/lib_top/`（第 3–4 周）：顶层 Floorplan、顶层拼装 `layout`、`config` 后仿视图；
     * `docs/assets/role_b/`：比较器低共模/SS 角延时、热噪声、回踢与 MC 失调截图；顶层 DRC/LVS 绿灯截图与全芯片后仿导出 `.csv`。
   * **角色 C（数字控制 + 报告总装）提交物**：
     * `cadence/lib_logic_c/`：4 个等高标准单元、10 拍同步 SAR 逻辑与分级反相器驱动链的 `schematic`、`symbol`、`layout`；
     * `docs/assets/role_c/`：SS 角数字时序与 $64C$ 建立波形截图、逻辑版图与 DRC/LVS 截图；
     * `docs/SAR_ADC_Design_Report.md` 及最终导出 PDF / 答辩数据汇总表（汇总四阶段对比指标）。
   * **全员严禁提交**：本地 PDK（`tsmc180*`）、`cds.lib`、Spectre 波形目录（`simulation/`、`psf/`）、Calibre 临时库（`svdb/`）、锁文件（`*.cdslck`）。

---

## 四、 Git 初始化与验收自检清单（交付前必须全部通过）

1. 完成目录整理与相对路径修复（确保 `docs/SAR_ADC_Design_Report.md` 中 4 张图路径指向 `../sim/outputs/fig*.png`，`docs/TEAM_PLAN_AND_SPEC.md` 中链接有效）。
2. 运行 `git init`（默认主分支 `main`），完成首次 `git add` 与 `git commit -m "chore: initialize lightweight 8-bit SAR ADC repo"`。
3. **安全红线硬核自检**：执行 `git ls-files`，输出结果中**绝对不能出现**以下任何字样：
   * `tsmc180` / `tsmc18rf` / `tsmc18scx` / `pdk`
   * `ppt/`
   * `cds.lib`（仅允许 `cds.lib.template`）
   * `.cdslck` / `.lck` / `.dc` / `.log` / `demo/`
4. **体积自检**：整个已提交仓库体积（`git count-objects -vH`）必须 **$< 5\text{ MB}$**。
5. **功能回归自检**：运行 `python sim/run_behavioral_sim.py` 确认整理目录后无报错且指标不变。
6. 若用户提供了 GitHub 远程仓库 URL（或配置了 `gh` CLI），协助关联 `origin` 并推送至私有仓库；若未提供，则停留在干净的本地初次提交状态，并给出一步推送命令。
