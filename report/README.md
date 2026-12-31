# 8 位 10 MS/s 全差分 SAR ADC 课程实验报告

[可审阅 PDF](../docs/SAR_ADC_Course_PreSim.pdf) · [LaTeX 源码](main.tex) · [三方网表及复核](../netlist/top/README.md)

本次递交范围为前仿。整机动态表采用 B 的 TT、SS 长记录和 FF 短记录，另列 C 的同频三角对照。码宽为离散阶梯区间估计。图 2、5 引用 C 的联合验证，图 3、4 可从仓库根目录运行 `python netlist/top/plot_course.py` 重建。复核数据用 `python netlist/top/run.py --check`。

公开副本留空学号、专业、实验人和分工表的身份栏。提交课程前在本地副本填写并核对署名。学校的原模板仍可从本目录的 Git 历史取回。

## 在 GitHub 编译

修改本目录中的文件并推送到 GitHub 后，打开 [Compile report PDF](https://github.com/XJH-Jorhai/mnjcdlprj/actions/workflows/report-pdf.yml)，选择对应提交的运行记录，在 **Artifacts** 下下载 **mixed-signal-ic-report**。解压后得到 `main.pdf`。也可以在该工作流页点击 **Run workflow**，选择分支后手动编译。

## 在本地编译

安装带中文语言包和 `latexmk` 的 TeX Live。在本目录运行以下命令，输出文件为 `build/main.pdf`。本地和云端都使用 TeX Live 随附的 Fandol 中文字体。

```sh
latexmk -xelatex -interaction=nonstopmode -halt-on-error -file-line-error -outdir=build main.tex
```
