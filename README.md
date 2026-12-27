# check-markdown-links

一个检查 Markdown 本地链接和图片路径的 Codex Skill，也可以单独在命令行运行。它会指出文件、行号和原因，方便你在移动文档或发布项目前找出断链。扫描只读，无需联网。

例如，仓库里实际存在 `assets/Cover.png`，文档却写了 `assets/cover.png`。即使在忽略大小写的系统上，检查器也会报告这处差异。

```text
README.md:8: case-mismatch (image) assets/cover.png
docs/start.md:12: missing (link) ../guide.md
2 files, 7 local paths, 2 issues, 0 skipped, 0 errors
```

## 在 Codex 中使用

本仓库已包含 [Skill 目录](.agents/skills/check-markdown-links/)。在其他项目使用时，将整个 `check-markdown-links` 目录复制到目标项目的 `.agents/skills/` 下，并保留 [MIT 许可证](LICENSE)。在目标项目中打开 Codex 后，可以这样提问。

> $check-markdown-links 检查 README.md 和 docs 里的本地链接与图片，按文件列出行号和建议，先不要修改。

## 在命令行试用

需要 Python 3.10 或更高版本。在项目根目录执行 `python -m venv .venv` 创建虚拟环境，已有环境可直接复用。

- Windows PowerShell 运行 `.\.venv\Scripts\Activate.ps1` 激活环境。
- macOS 或 Linux 运行 `source .venv/bin/activate` 激活环境。

安装 [解析器依赖](.agents/skills/check-markdown-links/scripts/requirements.txt)，然后检查本仓库。

```sh
python -m pip install -r .agents/skills/check-markdown-links/scripts/requirements.txt
python .agents/skills/check-markdown-links/scripts/check_links.py
```

在命令末尾添加文件或目录可缩小范围。加 `--json` 可将报告交给其他工具处理。

```sh
python .agents/skills/check-markdown-links/scripts/check_links.py --json README.md
```

| 退出码 | 含义 |
| --- | --- |
| `0` | 已检查的路径均通过。越界路径单列为 `skipped` |
| `1` | 存在失效路径，详见 `issues` |
| `2` | 缺少解析器依赖、输入无效或读取出错，结果可能不完整，详见 `errors` |

缺少 `markdown-it-py` 时，检查器会提示安装命令。使用 `--json` 时，安装提示会写入报告的 `errors` 字段，便于自动化任务区分环境问题和失效路径。

## 检查范围

- 递归读取 UTF-8 编码的 `.md`、`.markdown`、`.mdown` 和 `.mkd` 文件。默认跳过版本控制目录、`.venv`、`venv`、`node_modules`、`__pycache__` 及递归遍历中遇到的符号链接。
- 按 CommonMark 语法解析行内链接、引用式链接和图片，也支持 Markdown 表格。引用式链接报告使用行。代码示例不会参与检查。
- 相对路径以文档所在目录为基准。`/路径` 以项目根目录为基准，默认为当前工作目录，可用 `--root` 指定。输入文件和目录仍相对当前工作目录解析。
- 解析百分号编码，忽略查询串和片段。普通链接可以指向目录，图片须指向文件。空图片路径（如 `![logo]()`）会在使用处报告 `empty-image-path`。只检查路径，不解码图片内容。
- 不请求外部网址，不验证标题锚点、原生 HTML 属性、未定义的引用标签或站点生成器的虚拟路由。

## 验证改动

在同一环境中执行 `python -m unittest discover -s tests -v`。测试使用临时目录构造文档，无需改动自己的文件。
