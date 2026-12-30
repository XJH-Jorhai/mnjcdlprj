> 这是 A-FE-r1 的独立测试记录。交付状态与复用边界请看[导入说明](README.md)。

# A 模块 OA 交付说明（2026-12-31，修订 1.1）

原始网表 ZIP 与 OA 归档分开发放。OA 文件清单来自 A 的交接记录。

## 正式视图

- `cadence/lib_fe_a/bootstrap_sw/schematic/sch.oa`
- `cadence/lib_fe_a/bootstrap_sw/symbol/symbol.oa`
- `cadence/lib_fe_a/cdac_array_diff/schematic/sch.oa`
- `cadence/lib_fe_a/cdac_array_diff/symbol/symbol.oa`

一并保留归档中的 data.dm、master.tag、cdsinfo.tag 等元数据。原始打包副本的锁文件已清理；如果后续更新原理图，请 Check and Save、关闭编辑后重新打包。

## 提交与接入

Space 另附 tar.gz，GitHub 在 feat/role-a-fe 将其解压合入 cadence/lib_fe_a/，不覆盖现有团队库配置，不上传 PDK 或个人 cds.lib。接收方在自己的授权 PDK 环境完成逻辑库映射、打开检查、重新 netlist、核验端口和已测网表的一致性。

CDAC OA Symbol 的逻辑端口为 vtop_p、vtop_n、bpp6..bpp0、bpn6..bpn0、vref；实际位置端口顺序须由导出网表确认。Bootstrap OA Cell 名与现有 Spectre 的 bootstrap_sw_a 不同，需核对端口及地网，不得直接假定六端口一致。已有 role_a_subckts.scs 和实验数据未修改。layout、DRC/LVS、PEX、实际 B/C 闭环及 Gate 2 尚未签核。
