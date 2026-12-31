# A-FE-r1 前端联调输入

[原始交接页](https://chatgpt.com/space/page_8ddcea19b59481919809c891e7b092b7) · [独立测量报告](ROLE_A_HANDOVER_20261231.md) · [Spectre 子电路](../../../netlist/role_a/role_a_subckts.scs)

## 接入真实 B 和 C

- 每侧实例化一次 `bootstrap_sw_a (vin vout pre smp VDD agnd)`。需要额外的 PRE 预充相，PRE 和 SMP 高电平窗口须分开。检查实际 VG 下降及关断时刻。
- `cdac_array_diff` 只放一份。依次接两个顶板、正侧 bpp6…0、负侧 bpn6…0 和 vref。每侧 64+32+16+8+4+2+1 个开关单位及一个固定单位由 MIM 倍数实现。保留 C 两组真实驱动，移除线性电容阵列和理想底板激励。
- 两个顶板直接接 B。H2b 的位置端口顺序为 agnd、avdd、eval、outn、outp、vin、vip。接入后去掉输入端代理电容。顶层从本地授权环境加载工艺模型，分别指定 MOS、MIM 和 MOM 角。

## 来源与验证范围

交接包 `ROLE_A_HANDOVER_PACKAGE_20261231.zip` 的 SHA-256 为 `fe6b548487537cc4d986d59c873e70807dd0fb6bb0b22278737e562cf47b3a56`。本次保留全部 42 个文件，去掉历史清单的本机波形路径列和文档中的本机路径，统一文本行尾。网表 SHA-256 为 `e21b794b5c365d64890d0a490d4c6908ece136280e175a8d7cb34f1ccadfcb6a`，与压缩包内原件一致。

[OA 清单](OA_DELIVERY_README.md)来自 A 另附归档的说明。当前提交仅含可核验的网表、测量和文档，尚未核实单独 OA 归档、跨机导出一致性和版图。

`data/` 中的 136 拍来自指定的底板切换路径。独立 FFT 为单端采样开关试验，q1 波形采用理想 PWL 驱动。整机性能、失真和应力需要在真实闭环中独立验证。
