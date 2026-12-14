# SAR ADC 理想闭环与 Role C 混合闭环

把整个目录复制到 Linux 本地硬盘，在已能运行 Spectre 的终端中进入该目录。不要在同步盘里运行。每次任务会在 `~/sar_runs/` 新建目录并打印 `WORK=...`，不会修改设计库。

## 直接运行

```bash
python3 run_closedloop.py ideal
python3 run_closedloop.py mixed
python3 run_closedloop.py mixed --ramp
```

- `ideal` 使用四个 Verilog-A 模型。也可以单独运行 `spectre -64 tb_sar_va_closedloop.scs`。
- `mixed` 保留理想开关、比较器和两组理想电容，切换到 `role_c_export.scs` 中的真实控制器和两路驱动器。该文件来自冻结的 Role C 原理图，只含电路网表。脚本校验其 SHA-256，自动查找本机课程模型并使用 `tt` 和 `stat_noise` 两节。若提示找不到或存在多个模型目录，追加 `--models "$SAR_MODELS"`，其中变量指向本机含两份模型文件的 Spectre 目录。没有 APS 时追加 `--classic`。
- `mixed --ramp` 额外检查 0 到 255 的码中心。每码一帧，只用于查缺码和错拍，不能据此估计精细 DNL/INL。

每次运行查看 `spectre.log`、`samples.csv` 和 `checks.json`。CSV 保留采样时刻及八位实测电压。脚本在每个时钟周期核验比较器保持、单调切换与并行锁存。混合模式还检查内部独热环和 `cdac_rst`。功耗由完整帧窗口对三路电源的 `-V·I` 积分得到，理想行为模块的内部功耗未建模。

## 在 Virtuoso 中逐块替换

1. 在个人测试库用 **File → New → Cell View**，Cell 取下表的模块名，View 取 `veriloga`，Type 选 Verilog-A。把对应文件全文导入或粘贴后保存并检查。接受创建 `symbol` 的提示，或用 **Create → Cellview → From Cellview** 从 `veriloga` 生成 `symbol`。已有正式 symbol 时勿覆盖，逐个核对端口。
2. 在顶层测试原理图按测试台的实例顺序连接。每一侧的 64、32、16、8、4、2、1 倍电容分别接 `bp6…bp0`，另一个单位电容固定接 `vref`。每单位 20 fF。正侧用 `sp`，负侧用 `sn`。电源均为 1.8 V，三个回流端在测试台单点接地。
3. 为测试顶层新建 `config`，在 Hierarchy Editor 选 **Use Template → spectre**，Top Cell View 选测试原理图。将四个模块显式绑定到 `veriloga`，更新并保存。逐步把 B 的比较器、A 的开关、C 的逻辑与两侧驱动切换到对应库的 `schematic`。跨库时同时改 Library 与 View。要复现本工单 T2，只切换 C。每次从 **config** 打开顶层进入 ADE，在网表中确认每个模块只绑定一种实现。

| 源文件 | Cell / module | 端口顺序 |
|---|---|---|
| `sw_ideal.va` | `bootstrapped_sw` | vi, vo, smp, avdd, agnd |
| `comp_ideal.va` | `strong_arm_comp` | vip, vin, eval, outp, outn, avdd, agnd |
| `sar_logic_ideal.va` | `sar_logic_8b_sync` | clk, rst, outp, outn, smp, eval, sp6…sp0, sn6…sn0, d7…d0, dvdd, dgnd |
| `cdac_drv_ideal.va` | `cdac_drv_7b` | s6…s0, bp6…bp0, vref, vss_dac |

以上各位均为独立标量，按高位到低位排列。保留共享模板原文。模板的开关、比较器末两脚 `vdd/vss` 对应 `avdd/agnd`，控制器末两脚对应 `dvdd/dgnd`。模板将七级反相器内嵌在 `cdac_8b_single`，本套件将其独立为 `cdac_drv_7b`，原 `vref/vss` 对应 `vref/vss_dac`。沿用内嵌驱动时不要再串接一组驱动。

## CSV 与频谱

主时钟 100 MHz，采样率 10 MS/s。差分输入 3.564 Vpp，共模 0.9 V。复位在 2 ns 释放，首个锁存沿约 95 ns。跳过两帧，在 299 ns 起每 100 ns 读一次，连续取 64 个码。相干输入 2.96875 MHz，占第 19 个频点。

在 ViVA 中选中 `d7…d0` 八条瞬态曲线，导出 CSV，使用同一时间列，第一行设为 `time,d7,d6,d5,d4,d3,d2,d1,d0`。单位用秒和伏，时间严格递增。回到仓库根目录运行下列命令，替换为实际 CSV 路径。

```bash
python sim/eval_cadence_csv.py samples.csv --fs 10000000 --count 64 --fin-bin 19 --window rect --output fft.png
python sim/eval_cadence_csv.py transient.csv --t-start 2.99e-7 --ts 1e-7 --vth 0.9 --count 64 --fin-bin 19 --window rect --output viva_fft.png
```

第一行用于自动导出的采样表，第二行用于 ViVA 全时域波形。若更改复位或时钟相位，应重新确定读码时刻。要生成带 T1/T2 标记的图，运行 `python netlist/veriloga/plot_fft.py mixed samples.csv --output mixed_fft.png`，纯理想时把 `mixed` 换成 `ideal`。
