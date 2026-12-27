---
name: check-markdown-links
description: 检查 Markdown 文档中失效的本地链接和图片路径，定位缺失文件和大小写错误。适用于检查 README、文档目录或整个项目的相对路径和仓库根路径。不用于验证外部网址或标题锚点。
license: MIT
---

# 检查 Markdown 本地链接

从待检查的项目根目录运行 [检查脚本](scripts/check_links.py)。以本文件所在目录为 `<skill>`，即使 Skill 安装在项目之外，也保持工作目录指向待查项目。

```sh
python "<skill>/scripts/check_links.py" --json
python "<skill>/scripts/check_links.py" --json README.md docs/
```

- 只检查用户指定的文件或目录。未指定范围时扫描整个项目。在子目录执行时用 `--root` 指明仓库根目录，输入路径仍相对当前工作目录。
- 使用 Python 3.10+。优先用项目 `.venv` 中的解释器替换示例中的 `python`。缺少解析器时在隔离环境中用 `python -m pip install -r "<skill>/scripts/requirements.txt"` 安装。扫描本身无需联网。
- 默认将 `/images/logo.png` 映射到仓库根目录，将相对路径从引用它的文档所在目录解析。若项目使用不同的站点根目录或构建时生成资源，先核对项目配置再判断是否需要修改。

## 读报告

按 `files` 和 `checked` 说明扫描范围与实际检查次数。对 `issues` 给出 `file:line`、目标和原因。引用式链接的行号指向使用处，修改前查找对应定义并确认其他引用。单独说明 `skipped` 和 `errors`，不要把跳过的路径或未完成的扫描算作通过。

退出码 `0` 表示已查路径均通过，`1` 表示发现问题，`2` 表示扫描出错，此时也可能已有部分结果。没有扫描到文档时明确说明。脚本不验证外部 URL、片段标识符或原生 HTML 属性。

默认仅报告。用户要求修复时，先核实目标文件，再用尽量小的改动修正路径，保留查询串和片段。目标不唯一时列出候选，不猜测。用相同范围复查。
