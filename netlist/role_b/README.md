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

在本地工程中把 `lib_comp_b_h2b` 映射到 [cadence/lib_comp_b_h2b](../../cadence/lib_comp_b_h2b)，沿用本地工艺库、`basic` 和 `analogLib` 映射。不要将候选库改名为 `lib_comp_b`。

| Cell | 视图 | 用途 |
|---|---|---|
| `strong_arm_core_p` | schematic、symbol | 比较器核心 |
| `strong_arm_comp_buf` | schematic、symbol | 联调入口 |
| `tb_strong_arm_comp_buf` | schematic | B 的独立测试台 |

**OA 依赖**　顶层还引用 `lib_comp_b/sr_latch_nand_buf`。原包未附该基线库的 schematic 和 symbol，完整 OA 层次联调需由 B 补齐。当前可以先用上面的纯网表。

## 交接记录

[瞬态](../../docs/assets/role_b/h2b/metrics.txt)、[输入电容](../../docs/assets/role_b/h2b/incap_metrics.txt)和[失配](../../docs/assets/role_b/h2b/mismatch_ordered_metrics.txt)均来自 B 的交接包。已去掉本机目录和波形路径，保留原始数值与工况名。瞬态记录沿用 `W12L180` 标签，版本归属须与 B 核实。这些记录不代表 B+C 联调结果。

原始归档可从合并提交 `7be556bb2d2c9fc7191f26bea516b0e42444b08f` 的根目录取回。

| 原件 | SHA-256 |
|---|---|
| `H2b_B_AC_20261228.tar.gz` | `c3c1e1f6e50303b8c54b42083503e0babe89f5fa03ed8f7852e29c9551cdc90f` |
| `oa_subckts_20261227.scs` | `9638a44087403e08999d39406e2261fe5e73495031ddce9ee26594d6f749c98b` |
