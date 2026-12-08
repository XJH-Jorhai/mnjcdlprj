# 理想 Verilog-A 模块

角色 A 在此交付 `comp_ideal.va`、`sar_logic_ideal.va` 和 `sw_ideal.va`，供 `lib_top` 搭建理想闭环。后续按 B → A → C 顺序将理想行为替换为电路视图，用同一 testbench 比较各阶段结果。

端口名称、方向、总线位序、电源域和有效极性遵循[团队接口契约](../docs/TEAM_PLAN_AND_SPEC.md)。生成 symbol 时与[网表骨架](../netlist/sar_adc_8b_template.scs)逐项核对端口顺序，尤其注意比较器差分方向和底极板控制极性。
