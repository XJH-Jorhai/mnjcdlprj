# site/ · 工程看板与成果展示页

纯静态、零依赖、零构建的单页看板。平时它是三人的“共有记忆”：查接口、追 Gate、记决策。答辩时它直接作为 Project Showcase 使用。

**全站内容只来自一个文件：[`data/project_status.json`](data/project_status.json)。** 推进项目时只改这个 JSON（以及把截图放进 `docs/assets/role_x/`），不需要改 HTML / CSS / JS。

```
site/
├── index.html              看板首页
├── docs.html               文档中心（在线阅读仓库里的 Markdown 文档）
├── netlist.html            网表与框图（行为级框图、单元框图、Spectre 网表浏览）
├── assets/css/style.css    样式（浅色 / 深色主题）
├── assets/js/app.js        看板渲染逻辑（读取 JSON）
├── assets/js/docs.js       文档中心渲染逻辑
├── assets/js/netlist.js    Spectre 网表解析与渲染
├── assets/js/netlist-diagrams.js  行为级框图与单元框图
├── assets/vendor/          随仓库打包的 marked（Markdown）、KaTeX（公式）、netlistsvg + elkjs（框图自动排版），不依赖外部 CDN
├── data/project_status.json  ← 唯一需要维护的文件
└── check_status.py         JSON 校验脚本
```

## 文档中心

`docs.html` 会在打开时直接读取仓库里的 `.md` 文件并渲染成网页。它支持 `$…$` / `$$…$$` 公式、表格、插图放大、目录导航，`[待填入]` 会高亮成待补充标记。文档内容的唯一来源仍是 `docs/` 下的 Markdown：改了 `.md` 并推送，网页随之更新，**不需要**把内容复制进网站。

每篇文档顶部有 “GitHub 查看 / 在线编辑 / 原始 Markdown / 打印存为 PDF” 按钮。要让一篇新的 Markdown 出现在文档中心，在 JSON 的 `documents` 里追加一条：

```json
{ "id": "comp-notes", "group": "核心文档", "title": "比较器设计笔记", "desc": "一句话说明", "path": "docs/comp_notes.md" }
```

文档里的相对链接会自动处理：指向其他已收录文档的链接在站内打开，图片和 `sim/`、`netlist/` 下的文件直接从网站读取，其余路径跳转到 GitHub。

## 网表与框图

`netlist.html` 打开时读取 `project.netlist`（默认 `netlist/sar_adc_8b_template.scs`）并实时解析，网表文件本身就是唯一来源。

**框图**（`assets/js/netlist-diagrams.js`）：

- **行为级框图**放在页首，画的是 `sim/sar_model.py` 的信号流：采样 → P/N 两侧 CDAC → 比较器 → SAR 逻辑，以及判决反馈。
  - 四个非理想因素（电容失配、顶板寄生、比较器失调与噪声）的扫描范围和 ENOB 变化读自 `project.metricsSummary`。
  - 每个模块链接到实现它的子电路。
- **单元框图**放在每个子电路卡片的顶部，由 [netlistsvg](https://github.com/nturley/netlistsvg) + ELK 在浏览器里根据网表自动排版，改了网表就会跟着变：
  - 含子电路例化的单元画成方框图：左侧输入、右侧输出，电源 / 地端口省略。
  - 连续编号的端口合并成总线（如 `sp[6:0]`）。
  - 同一单元里的 MOS 管合并成一个“晶体管级核心”方框，例如比较器的 StrongARM 主体。
  - 例化超过 16 个时（SAR 逻辑），名字只差编号的一组例化折叠成阵列，如 `XP[6:0] · dff_en ×7`。
  - 只含 MOS 的叶单元（`inv`、`nand2`、`nor2`、`tg`）画成晶体管级简图。
  - 交互：点击方框跳到该子电路，悬停连线显示节点名，点击连线在明细表中高亮该节点。
  - 端口方向是推断的：接 MOS 漏极或下层输出端口的算输出，其余算输入。
- 自动排版适合看连接关系，不是给人照着画的原理图。比较器、自举开关等关键模拟单元，最终仍以 Virtuoso 原理图截图为准（放进图库）。

**网表浏览**（每张卡片框图下方，器件明细默认折叠）：

- 自顶向下的层级树，每个子电路的展开 MOS 管数；
- 每个子电路的端口顺序、默认参数、网表中的设计注释、MOS 管 D/G/S/B 与 W/L/m 表、电容表、子电路例化的端口映射，参数表达式（如 `64*cu_sar`）自动求值；
- 点击任意节点名，高亮它在该子电路中的全部连接，方便照着网表画原理图；
- 一致性检查：例化端口数、未定义主体、单连接节点 / 未用端口，以及 JSON 里 `modules[].subckts` 记录的端口顺序是否与网表一致。

看板首页模块详情里的子电路条目会直接跳到对应的网表卡片。网表改了端口但 JSON 没同步时，`check_status.py` 会报错，阻止部署。

## 本地预览

浏览器不允许 `file://` 页面读取 JSON，所以要在**仓库根目录**启动静态服务器（看板会用 `../sim/outputs/` 等相对路径引用仓库文件）：

```sh
python3 -m http.server 8000
```

然后访问 <http://localhost:8000/site/>，文档中心在 <http://localhost:8000/site/docs.html>。

改完 JSON 后先校验一遍。脚本会检查语法、状态词、图片和文档路径是否存在，以及文件名是否会被 `.gitignore` 的 `pdk` / `tsmc18` 规则静默忽略：

```sh
python3 site/check_status.py
```

## 部署到 GitHub Pages

仓库已带 [`.github/workflows/pages.yml`](../.github/workflows/pages.yml)。首次启用时，在仓库 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。之后每次向 `main` 推送 `site/`、`sim/`、`docs/` 或 `netlist/` 下的改动，工作流会：

1. 运行 `check_status.py`，JSON 有错误时拒绝部署；
2. 按原目录结构打包 `site/ sim/ docs/ netlist/ README.md`，根目录放一个跳转页；
3. 发布到 `https://<owner>.github.io/<repo>/`，自动跳转到 `/site/`。

> 注意：GitHub Pages 站点公开可访问。私有仓库开启 Pages 需要 GitHub Pro / Team 等付费套餐（学生可免费申请 GitHub Student Developer Pack 获得 Pro）。

不用 Actions 的话，也可以选 **Deploy from a branch → main → / (root)**，然后访问 `/<repo>/site/`。

## 常见更新怎么改

| 想做的事 | 改 JSON 的哪里 |
| --- | --- |
| 更新当前周次 / 阶段徽章 | `project.currentWeek`、`project.currentStage`、`project.lastUpdated` |
| 填入前仿 / 后仿结果 | `stages[id=presim / postsim]` 的 `sndr`、`sfdr`、`enob`、`dnl`、`inl`、`power_uW`，并把 `status` 改为 `"running"` 或 `"done"`。达标与否会自动高亮；`fom_pJ` 留 `null` 时由功耗和 ENOB 自动计算 |
| 带误差的数值 | 写成 `{ "value": 7.98, "pm": 0.01 }` |
| 模块进度 | `modules[].status`：`pending` 待启动 → `presim` 前仿中 → `presim_pass` 前仿通过 → `lvs_pass` 版图LVS通过 → `pex_signoff` PEX签核（另有 `blocked` 受阻） |
| 子模块验收指标实测 | `modules[].specs[]`：填 `measured`（如 `"3.2 ns"`），`status` 改为 `pass` / `fail` / `running` |
| 认领角色 | `modules[].owner` |
| 勾选任务 | `gates[].tasks.role_x[].done` 改为 `true` |
| 签核 Gate | `gates[].status` 改为 `"signed"`，填 `signedDate`；正在进行的那道 Gate 用 `"active"` |
| 记录新决策 | 在 `decisions` 中追加 `{ id, date, category, title, context, decision, consequence, roles, refs }`；页面按日期倒序显示 |
| 截图上墙 | 图片放进 `docs/assets/role_x/`，在 `gallery` 对应条目填 `image`（相对仓库根目录的路径），不填就显示占位卡 |
| 新增文档 / 文献 | 在 `resources` 追加：仓库内文件写 `path`，外链写 `url`，论文可加 `doi`。若该 Markdown 已列入 `documents`，卡片会自动改为“在线阅读” |
| 文档中心收录新文档 | 在 `documents` 追加 `{ id, group, title, desc, path }` |

文本字段中可以用 `` `反引号` `` 标出代码，例如 `` "`cdac_rst = q1 | rst`" ``。

## 字段速查

| 顶层字段 | 用途 |
| --- | --- |
| `project` | 标题、工艺、周次、仓库地址。`assetBase` 是看板到仓库根目录的相对路径，默认 `../`。`metricsSummary` 指向行为级指标 JSON，用于一致性校验和交互曲线。`fs_Hz` 用于计算 FoM。`keySpecs` 是顶部参数条 |
| `metrics` | 四阶段对比表的行：`key`、`label`、`unit`、`digits`、`target {op, value}`；`targetByStage` 可按阶段覆盖目标（如后仿 ENOB ≥ 7.2） |
| `stages` | 四阶段列。`status` 取 `done` / `running` / `pending`，`short` 是图表上的短标签 |
| `interfaces`、`powerDomains` | 接口宪法表与电源域 |
| `modules` | `role_a` / `role_b` / `role_c` / `top`。框图位置固定在 `app.js` 的 `BLOCKS` 中，内容来自这里 |
| `gates` | 4 周 Gate，`tasks` 按角色 id 分组 |
| `decisions` | 工程决策日志（ADR） |
| `galleryTabs`、`gallery` | 图库分组与条目 |
| `resources` | 文档与文献入口 |
| `documents` | 文档中心收录的 Markdown 列表。`project.reportPdf` 是侧栏里的 PDF 下载入口 |
| `project.netlist` | 网表浏览器读取的 Spectre 网表路径 |

## 与行为级数据的联动

页面会读取 `project.metricsSummary`（默认 `sim/outputs/metrics_summary.json`）：

- **一致性校验**：把理想 / 非理想列的 SNDR、SFDR、ENOB、DNL、INL 与仿真输出比对，表格下方显示 ✓ 或列出不一致的项。重跑 `sim/run_behavioral_sim.py` 后若数值变化，按提示更新 JSON 即可。
- **交互曲线**：“行为级仿真”页签下的失配、噪声、寄生、DNL/INL 曲线直接由该文件绘制，悬停可读数，也能展开数据表。
