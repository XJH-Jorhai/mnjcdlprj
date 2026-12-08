# 前端建设建议书：8-bit SAR ADC 团队工程看板与成果展示页（Shared Memory + Showcase）

> **交付对象**：Claude（前端构建）  
> **目标**：为 3 人混合信号 IC 设计团队构建一个**纯静态、数据驱动的 Web 工程看板**，平时作为三人的“工作共有记忆”（查接口、追 Gate 进度、记工程决策），结题答辩或对外展示时直接作为专业级 **Project Showcase**。  
> **视觉风格**：不做强制限制，由前端开发自由发挥，保证信息层级清晰、数据与工程图表易读即可。

---

## 一、 架构与部署约束（极简、零后端、与 Git 同步）

1. **存放目录与零后端部署**：
   * 放在仓库 `site/` 目录下，纯静态前端（HTML/CSS/JS 或轻量单页构建产物均可），可直接通过 **GitHub Pages** 或本地静态服务器访问，**不依赖任何后端或数据库**。
2. **单一数据源驱动（维护零负担）**：
   * 全站动态进度、四阶段指标、决策日志、图库清单统一由一个 JSON 文件 `site/data/project_status.json` 驱动（可同步引用或同步读取 `sim/outputs/metrics_summary.json` 中的行为级实测数据）。
   * 后续三位成员推进项目时，只需把新截图放进 `docs/assets/role_x/` 并更新 `project_status.json` 中对应字段，推送后看板自动刷新，无需改任何前端代码。

---

## 二、 五大核心功能模块（信息架构）

### 模块 1：项目总览与“四阶段指标演进”面板（Showcase 核心）
* **项目头信息**：芯片标题（TSMC 180nm 8-bit 10 MS/s 全差分单调开关 SAR ADC，保底 5 MS/s）、当前所处阶段徽章（如 `Week 1 · 行为级已完成 / 准备前仿`）、GitHub 仓库直达链接。
* **四阶段核心指标对比表**（Top-Down 评审核心亮点）：
  * 列：`理想行为级（Python）` | `非理想行为级（1%失配）` | `全晶体管前仿（Pre-Sim）` | `全芯片后仿（Post-Sim）` | `设计目标`
  * 行：`SNDR (dB)`、`SFDR (dB)`、`ENOB (bit)`、`Max |DNL| (LSB)`、`Max |INL| (LSB)`、`平均功耗 (μW)`、`Walden FoM (pJ/step)`
  * **预填已有真实数据**（来自 `sim/outputs/metrics_summary.json`）：
    * 理想行为级（$N=1024$）：SNDR `49.99 dB`、SFDR `64.01 dB`、ENOB `8.01 bit`；
    * 非理想行为级（$\sigma_{cu}=1\%$）：ENOB `7.98 ± 0.01 bit`、Max |DNL| `0.0605 LSB`、Max |INL| `0.0879 LSB`、无缺码；
    * 前仿 / 后仿列先展示 `待测试` 状态占位，待数据出炉后直接填入自动高亮达标与否。

### 模块 2：交互式系统架构与“接口宪法”速查（团队共有记忆）
* **交互式框图**：展示 4 大核心模块的信号流向（`Bootstrapped Switch + CDAC (Role A)` $\rightarrow$ `Strong-ARM Comparator + SR Latch (Role B)` $\rightarrow$ `8-bit Sync SAR Logic + Drivers (Role C)` $\rightarrow$ `Top Integration & PEX (lib_top)`）。
* **点击模块展开详情面板**（省去每次翻 Markdown 文档的麻烦）：
  * 负责角色、独占 Cadence 库路径（`cadence/lib_*`）与 Git 分支名；
  * **冻结端口与极性表**（如 `eval = (~smp) & (~clk)`、`sp[6:0]=1` 切至 `vss`、`cdac_rst = q1 | rst`）；
  * **硬性验收指标清单**（直接取自 `docs/TEAM_PLAN_AND_SPEC.md` 第三节，例如比较器在 $V_{cm}=0.45\text{ V}$ + SS 角下延时 $<2.5\text{ ns}$、自举开关 SFDR $\ge 65\text{ dB}$ 等）；
  * 当前模块状态标签（`待启动` / `前仿中` / `前仿通过` / `版图LVS通过` / `PEX签核`）。

### 模块 3：分阶段仿真图表与版图画廊（Visual Showcase）
* 采用 Tab 分组展示，**支持点击图片放大（Lightbox）查看高清细节**，每张图附 1~2 句核心工程解读：
  1. **Tab 1 · 行为级仿真（已就绪，直接挂载 4 张真图）**：
     * `sim/outputs/fig1_sar_convergence.png`（10 拍单调逼近收敛波：输入 $+0.9\text{ V} \to$ 码 192）
     * `sim/outputs/fig2_ideal_fft.png`（相干采样理想 FFT：$N=1024$ 与 $N=128$）
     * `sim/outputs/fig3_nonideality_sweep.png`（电容失配 / 比较器噪声 / 顶极板寄生三合一容差扫描）
     * `sim/outputs/fig4_dnl_inl.png`（1% 失配下 DNL/INL 曲线）
  2. **Tab 2 · 晶体管级前仿（Pre-Sim）**：按模块预留占位卡片（自举开关 SFDR、比较器低共模延时/MC 失调、SAR 时序、顶层前仿 FFT）。
  3. **Tab 3 · 定制版图与物理验证（Layout & DRC/LVS）**：预留 CDAC 共质心+Dummy 阵列、比较器镜像对称版图、顶层 Floorplan、Calibre DRC/LVS 绿灯截图卡片。
  4. **Tab 4 · 全芯片后仿（Post-Sim）**：预留前仿 vs 后仿 FFT 频谱对比及寄生退化分析卡片。

### 模块 4：4 周 Gate 里程碑与工程决策日志（Team Memory）
* **4 周进度与 Gate 1–4 签核条**：直观显示当前处于第几周、哪些 Gate 已签核（Gate 1 行为与子模块前仿 $\rightarrow$ Gate 2 混合替换与前仿冻结 $\rightarrow$ Gate 3 顶层 DRC/LVS 与局部 PEX $\rightarrow$ Gate 4 全芯片后仿交付），并可按角色 A / B / C 筛选查看各自任务清单。
* **工程决策与避坑日志（ADR / Engineering Log）**：按时间倒序记录全队已达成共识的关键技术决策，防止遗忘或重复踩坑。初始化预置 4 条真实记录：
  1. **架构与速度定型**：采用 8-bit 顶极板采样 + 单调开关策略（Liu 2010），单边电容减半至 $128 C_u$（$C_u=20\text{ fF}$），采样率升级为 $10\text{ MS/s}$（$f_{clk}=100\text{ MHz}$，保底 $5\text{ MS/s}$），兼顾高速亮点与版图可控性。
  2. **自举开关耐压加固**：在 `bootstrapped_sw` 中将 `Mselect` 源端改接 `low_plate` 并并联 `Mtrack_link`，确保 $0\sim 1.8\text{ V}$ 全摆幅下 `Mlink` 的 $V_{SG} \le 1.8\text{ V}$。
  3. **末拍锁存防冒险加固**：SAR 逻辑新增 `cdac_rst = q1 | rst` 在第 2 采样拍清零 CDAC 控制寄存器，彻底消除 `q9 → q0` 上升沿锁存输出字的保持时间竞争。
  4. **仓库防冲突隔离**：Cadence 拆分为 4 个独立 Library（`lib_fe_a / lib_comp_b / lib_logic_c / lib_top`），严格屏蔽本地 TSMC 180nm PDK 与 `.cdslck` 锁文件。

### 模块 5：核心文档与文献快速入口（Quick Resources）
* 一键跳转/下载：
  * 设计报告 PDF：`docs/SAR_ADC_Design_Report_v1.pdf`
  * 接口契约与分工：`docs/TEAM_PLAN_AND_SPEC.md`
  * 加固版 Spectre 网表蓝图：`netlist/sar_adc_8b_template.scs`
  * 4 篇核心参考论文（含可直接点击的 IEEE DOI 链接：Liu JSSC 2010、Razavi Bootstrapped 2015、Razavi StrongARM 2015、Hong & Lee JSSC 2007）。

---

## 三、 推荐数据文件结构（`site/data/project_status.json`）

请前端基于如下轻量 JSON 结构渲染页面，确保后续团队成员只需改 JSON 就能同步全站状态：

```json
{
  "project": {
    "name": "8-bit 10 MS/s Differential Monotonic SAR ADC",
    "process": "TSMC 180nm CMOS (1.8 V)",
    "currentWeek": 1,
    "currentStage": "行为级建模完成 · 准备启动 Cadence 前仿",
    "repoUrl": "https://github.com/XJH-Jorhai/mnjcdlprj"
  },
  "stages": [
    { "id": "ideal", "label": "理想行为级", "status": "done", "sndr": 49.99, "sfdr": 64.01, "enob": 8.01, "dnl": 0.0, "inl": 0.0, "power_uW": null },
    { "id": "nonideal", "label": "非理想行为 (1%失配)", "status": "done", "sndr": null, "sfdr": null, "enob": 7.98, "dnl": 0.0605, "inl": 0.0879, "power_uW": null },
    { "id": "presim", "label": "全晶体管前仿", "status": "pending", "sndr": null, "sfdr": null, "enob": null, "dnl": null, "inl": null, "power_uW": null },
    { "id": "postsim", "label": "全芯片后仿 (PEX)", "status": "pending", "sndr": null, "sfdr": null, "enob": null, "dnl": null, "inl": null, "power_uW": null }
  ],
  "modules": [
    { "id": "role_a", "role": "角色 A", "name": "自举开关 + 8-bit CDAC", "lib": "cadence/lib_fe_a", "branch": "feat/role-a-fe", "status": "pending", "specs": [], "ports": [] },
    { "id": "role_b", "role": "角色 B", "name": "Strong-ARM 比较器 + 顶层集成", "lib": "cadence/lib_comp_b", "branch": "feat/role-b-comp", "status": "pending", "specs": [], "ports": [] },
    { "id": "role_c", "role": "角色 C", "name": "同步 SAR 逻辑 + 驱动 + 报告", "lib": "cadence/lib_logic_c", "branch": "feat/role-c-logic", "status": "pending", "specs": [], "ports": [] }
  ],
  "gates": [],
  "decisions": [],
  "gallery": []
}
```
