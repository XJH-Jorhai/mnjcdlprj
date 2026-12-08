# 中山大学《混合信号集成电路》实验报告模板

编辑 `main.tex`。文件开头可填写院系、学号、专业、实验人和实验题目。蓝色文字是原模板的填写提示，红色数字是表格示例。将工艺、位数、采样率和实验结果换成自己的数据。

原理图或仿真图放在 `assets/` 中，按图环境内的注释插入。图、表、公式会连续编号，正文可用 `\ref{fig:comparator}`、`\ref{tab:beta}` 和 `\eqref{eq:input-resistance}` 引用。页面、页首和字号在 `sysu-report.sty` 中设置。

## 在 GitHub 编译

修改本目录中的文件并推送到 GitHub 后，打开 [Compile report PDF](https://github.com/XJH-Jorhai/mnjcdlprj/actions/workflows/report-pdf.yml)，选择对应提交的运行记录，在 **Artifacts** 下下载 **mixed-signal-ic-report**。解压后得到 `main.pdf`。也可以在该工作流页点击 **Run workflow**，选择分支后手动编译。

## 在本地编译

安装带中文语言包和 `latexmk` 的 TeX Live。在本目录运行以下命令，输出文件为 `build/main.pdf`。本地和云端都使用 TeX Live 随附的 Fandol 中文字体。

```sh
latexmk -xelatex -interaction=nonstopmode -halt-on-error -file-line-error -outdir=build main.tex
```
