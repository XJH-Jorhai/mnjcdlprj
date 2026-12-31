# H2b 比较器与 SR 锁存器

B+C 网表联调用 [oa_subckts_20261227.scs](oa_subckts_20261227.scs)。文件包含比较器核心、SR 锁存器和所需逻辑门。单独使用这份网表无需安装 B 的基线 OA 库。

## 接入 Spectre

在仓库根目录运行测试台时，可使用下列相对路径。先在本地测试台载入对应工艺角的 `nch`、`pch` 及三端 `cfmom` 模型。保留 C 实例和两侧驱动，将原来的理想比较器实例替换为下面的 `Xcmp`。

```spectre
simulator lang=spectre
include "netlist/role_b/oa_subckts_20261227.scs"
include "netlist/veriloga/role_c_export.scs"
Xcmp (agnd avdd eval outn outp vtop_n vtop_p) strong_arm_comp_buf
```

端口依次为 `agnd avdd eval outn outp vin vip`。正差分输入时 `outp/outn` 应为 1/0。`eval` 高电平判决，低电平期间 SR 保持。接入真实 C 后去掉独测替代电容，逐拍核对 [C 侧捕获窗口和负载](../../docs/assets/role_c/ROLE_C_TO_B_INTERFACE_HANDOVER.md)。

本文件已将 B 的 `inv`、`nand2` 及全部引用改名为 `h2b_inv`、`h2b_nand2`，无需再次加前缀。反向替换 9 个标识符后，与原始导出逐字节相同。顶层端口、内部连线和器件参数均保留。

## 在 Virtuoso 中打开

W2 的入口是 [lib_comp_b/strong_arm_comp_buf](../../cadence/lib_comp_b/strong_arm_comp_buf)。在本地工程中分别映射 `lib_comp_b`、`lib_logic_c` 和已有的 `lib_comp_b_h2b`，保留本地工艺库、`basic` 和 `analogLib`。旧 H2b 目录与新库分别保留，不要相互覆盖。检查实例绑定时，SR 选 `lib_comp_b/sr_latch_nand_buf`，反相器和与非门来自 `lib_logic_c`。

| Cell | 视图 |
|---|---|
| `strong_arm_core_p`、`strong_arm_comp_buf`、`sr_latch_nand_buf` | schematic、symbol |
| `strong_arm_comp`、`sr_latch_nor`（早期对照） | schematic、symbol |
| `tb_inv`、`tb_strong_arm_core_p`、`tb_strong_arm_comp`、`tb_strong_arm_comp_buf` | schematic |

**2026-12-31 补包** 已补齐旧入口缺少的 SR 两个视图。归档校验 10/10 通过。保留 44 个原生文件，跳过相同的 README，剔除 69 个 ADE 状态文件和 14 个缩略图。[清单](../../docs/assets/role_b/gate2/oa_manifest.json)记录原件和逐文件 SHA-256。器件所需的工艺库逻辑引用保留在 OA 内，不分发模型或本机路径。

W2 导出经续行拼接、空白归一、门名加前缀和按实例排序后，5 个子电路与仓库闭环版相同。包内实际闭环文件与本目录网表逐字节一致。这里验证的是交付文件及导出网表，未在 Virtuoso 中重开或重新生成网表。整机仿真统一从 [ABC 顶层](../top/README.md)进入。

## 交接记录

[瞬态](../../docs/assets/role_b/h2b/metrics.txt)、[输入电容](../../docs/assets/role_b/h2b/incap_metrics.txt)和[失配](../../docs/assets/role_b/h2b/mismatch_ordered_metrics.txt)均来自 B 的交接包。已去掉本机目录和波形路径，保留原始数值与工况名。瞬态记录沿用 `W12L180` 标签，版本归属须与 B 核实。这些记录不代表 B+C 联调结果。

原始归档可从合并提交 `7be556bb2d2c9fc7191f26bea516b0e42444b08f` 的根目录取回。

| 原件 | SHA-256 |
|---|---|
| `H2b_B_AC_20261228.tar.gz` | `c3c1e1f6e50303b8c54b42083503e0babe89f5fa03ed8f7852e29c9551cdc90f` |
| `oa_subckts_20261227.scs` | `9638a44087403e08999d39406e2261fe5e73495031ddce9ee26594d6f749c98b` |
