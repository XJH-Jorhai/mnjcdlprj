# netlistsvg（随仓库打包）

- `netlistsvg.bundle.js`：[netlistsvg](https://github.com/nturley/netlistsvg) 1.0.2 的浏览器打包文件（MIT，见 `LICENSE`），原样取自 npm 包的 `built/` 目录。
- `elk.bundled.js`：布局引擎 [elkjs](https://github.com/kieler/elkjs) 0.3.0 的浏览器版（EPL-1.0，见 `LICENSE-elkjs`），原样取自 npm 包的 `lib/`。netlistsvg 通过全局变量 `ELK` 使用它，必须先加载。

网表浏览页 `netlist.html` 用它把 Spectre 子电路自动排版成单元框图。框图符号（皮肤）由 `assets/js/netlist.js` 在运行时生成，不使用 netlistsvg 自带的皮肤文件。

**本地补丁（2 处，均在 `netlistsvg.bundle.js` 的 `removeDummyEdges` 里）**：多扇出总线的图（如 SAR 逻辑）中，有的连线没有拐点，原代码会读取 `undefined` 而崩溃。

1. `findBendNearDummy(...)` 返回 `undefined` 时，退回虚节点自身的位置：`findBendNearDummy(...) || dummyLoc`。
2. 判断连线方向前，先过滤掉空的拐点：`.filter(Boolean)`。

搜索 `patched:` 可以找到这两行。升级 netlistsvg 时需要重新确认。
