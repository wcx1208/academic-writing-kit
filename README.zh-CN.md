<div align="center">

<img src="assets/banner.svg" alt="academic-writing-kit 横幅" width="100%" />

<br />
<br />

[![Version](https://img.shields.io/badge/Version-0.1.0-F59E0B.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-38BDF8.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](#安装方式)
[![Core Deps](https://img.shields.io/badge/Core%20Deps-Zero%20(stdlib)-10B981.svg)](#两秒快速体验)
[![Node.js](https://img.shields.io/badge/Node.js-18%2B%20(可选)-339933.svg)](#安装方式)
[![CI](https://github.com/wcx1208/academic-writing-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/wcx1208/academic-writing-kit/actions/workflows/ci.yml)

[English](README.md) · **简体中文**

*可移植的 AI 原生科研与学术写作工作台：本地双语/语义/OCR 文献检索、基于 `result_id` 的跨文件防幻觉定量对账、去 AI 味学术文风检查、顶刊级 Matplotlib 绘图预设，以及一键 Word/PDF 编译与元数据清洗。*

</div>

---

AI 辅助写作能大幅提升出稿速度，但往往伴随三个隐蔽风险：正文数字与代码/表格口径漂移、充斥模板腔与防御性套话的“AI 味”文风，以及投稿成品残留工具库标记或引用错漏。**`academic-writing-kit`** 将零核心依赖的 Python 统一命令行（`tools/writing_pipeline.py`）、Node.js 工程初始化工具、可复用写作 SOP/技能卡（`guides/`）与开箱可跑的示例集（`examples/`）整合为一站式工作台，帮助研究者与 AI 编程助手产出证据可追溯、排版洁净的论文与技术报告。

> [!IMPORTANT]
> **100% 版权洁净（自带本地文献库）：** 本仓库**不包含**任何第三方版权论文 PDF、**不包含**本机二进制文件（`.exe`、`.dll`、`.traineddata`），也**不包含**任何私有路径。你可以通过 `--folder` 或参考 [templates/library_config.example.json](templates/library_config.example.json) 接入任意自定义本地 PDF 目录。全部索引与检索均在本机完成，绝不修改原始 PDF。

## 为什么需要 `academic-writing-kit`

| 科研写作中的真实痛点 | 纯对话生成 / 肉眼核对 | `academic-writing-kit` |
| :--- | :--- | :--- |
| 正文结论与 CSV / 计算脚本数字不一致 | 人工抽查易漏掉单位换算或改稿后的口径漂移 | `numbers --strict` 用 `result_id`（`<!-- R01 -->` / `% R01`）跨 Markdown/TeX/DOCX/PDF 与 CSV/JSON 对账，并支持 SI 单位等价（如 `0.5 s` == `500 ms`） |
| 数十篇中英文论文与扫描件难以检索 | 逐个打开 Ctrl+F，搜不到同义词和扫描页 | `search` 在本地构建 SQLite + 双语 LSA 潜在语义 + 可选 Tesseract OCR 索引，支持 `--compare`、`--kind figure\|table\|equation` 与 `--regex` |
| AI 腔明显、套话多或排版空格不规范 | 审稿人一眼看出机器痕迹，格式反复返工 | `prose-lint --strict-style` 筛查 AI 套话、防御性表述、标点/空格瑕疵与数值一致性 |
| 多张科研配图字号、宽幅、配色不统一 | 每次手工调字号与配色，投稿尺寸不合规 | `mpl_academic_style.py`、`replot-style` 与 `fig-audit` 内置顶刊尺寸规范（`nature`、`science`、`cell`、`ieee`、`asme`、`elsevier`、`chinese_mech`）与色盲友好 Okabe-Ito 配色 |
| Word/PDF 成品残留库信息或破坏双盲 | 泄露 `python-docx`、`LibreOffice` 或作者名 | `compile`、`export-pdf`、`scrub`、`audit --blind` 与 `contact-sheet` 一键编译、清洗元数据（`ACADEMIC_AUTHOR`）并生成拼图目检页 |
| 每次都要重复向 AI 交代写作约束 | 长提示词反复复制，执行深度不稳定 | 自包含 [AGENTS.md](AGENTS.md) 配合模块化 [guides/](guides/00-flexible-writing-workflow.md) 与 [guides/skills/](guides/skills/academic-de-ai/SKILL.md) |

## 端到端可验证写作流水线

<div align="center">
  <img src="assets/pipeline.svg" alt="academic-writing-kit 端到端可验证科研写作流水线" width="100%" />
</div>

## 两秒快速体验

核心命令（`--help`、`--version`、`numbers`、`prose-lint`、`doctor` 及离线 `ref-sync` / `cite-verify`）**仅依赖 Python 3.10+ 标准库，零第三方包即可运行**。克隆仓库后可直接拿自带 `examples/` 验证：

```powershell
git clone https://github.com/wcx1208/academic-writing-kit.git
cd academic-writing-kit

# 1. 检查工作台核心脚本与可选组件状态
python -B tools/writing_pipeline.py doctor

# 2. 对照 results.csv 与 calculation.json 严格核对 sample_draft.md 全部定量结论
python -B tools/writing_pipeline.py numbers examples/sample_draft.md --table examples/results.csv --source examples/calculation.json --strict

# 3. 运行去 AI 味文风、排版与数值一致性检查
python -B tools/writing_pipeline.py prose-lint examples/sample_draft.md --data examples/results.csv --strict-style

# 4. 离线清洗与标准化 BibTeX/RIS 文献条目
python -B tools/writing_pipeline.py ref-sync examples/sample_bib.bib --out ./normalized.bib
```

在自带示例上运行预期输出：`numbers --strict` 通过 `4` 项结果定义、`4` 项计算源核对与 `4` 项正文核对（`0` 项未绑定）；`prose-lint --strict-style` 输出 `ok: true` 且 `Matched 4/4`。

## 安装方式

按实际需求安装可选扩展依赖（Python `3.10+`；Node.js `18+` 用于工程脚手架、安全 Git 检查点与可选 Mermaid 渲染）：

```powershell
# 最小核心模式（无需安装任何 pip 包）
python -B tools/writing_pipeline.py --version

# 按需安装模块化扩展
pip install -e ".[search]"   # PyMuPDF + scikit-learn + NumPy/SciPy，启用本地 PDF 与语义检索
pip install -e ".[cite]"     # requests + bibtexparser，启用联网引文与 DOI 核查
pip install -e ".[docs]"     # python-docx + lxml + pypdf + Pillow + latex2mathml，启用 Word/PDF/OMML
pip install -e ".[plot]"     # Matplotlib + pandas + PyYAML + Pillow，启用期刊复刻绘图与图件体检
pip install -e ".[all]"      # 安装全量扩展（或 pip install -r requirements-optional.txt）
```

执行 `pip install -e .` 后，可使用 `academic-kit <子命令>` 或 `python -B tools/writing_pipeline.py <子命令>` 两种入口。

## 统一 CLI 命令总览（`tools/writing_pipeline.py`）

全部重型依赖均按子命令延迟加载，确保日常核对与自检毫秒级响应。

| 子命令 | 示例用法 | 核心用途 |
| :--- | :--- | :--- |
| `doctor` | `python -B tools/writing_pipeline.py doctor [--json report.json] [--print-json]` | 检查 14 个核心工具脚本、Python/Node 环境及 PDF/LaTeX/Word/OCR 等可选工具链 |
| `numbers` | `... numbers draft.md --table results.csv --source calc.json --strict [--json]` | 按 `result_id` 跨 Markdown/TeX/DOCX/PDF 与汇总表、计算 JSON/CSV 对账 |
| `prose-lint` | `... prose-lint draft.md --data results.csv --strict-style [--json report.json]` | 检查去 AI 味表达、防御性套话、格式空格规范与正文数值一致性 |
| `search` | `... search "电池续航" --folder ./my-pdfs --semantic --compare --limit 4 [--json]` | 对自备本地 PDF 目录执行全文、正则、双语 LSA 语义与可选 OCR 检索（支持 `--kind figure\|table\|equation`、`--index-only`、`--rebuild`、`--interactive`） |
| `cite-verify` | `... cite-verify refs.bib [--offline] [--json report.json]` | 离线校验 BibTeX 结构（内置标准库解析兜底）或联网核对公开题录 |
| `ref-sync` | `... ref-sync input.ris --out normalized.bib` | 将 `.bib` / `.ris` 文献库标准化并去重导出为洁净 BibTeX |
| `compile` | `... compile draft.md -o draft.docx --bibliography refs.bib [--blind]` | 将 Markdown 或 LaTeX 编译为 DOCX/PDF（支持 `--tex-engine`、`--pdf-engine`、`--reference-doc`、`--csl`、`--title`、`--author`、`--blind`） |
| `export-pdf` | `... export-pdf draft.docx --out draft.pdf [--engine auto\|word\|libreoffice] [--blind]` | 将 Word 导出为 PDF，支持引擎切换、超时控制与匿名/元数据控制 |
| `scrub` | `... scrub draft.docx draft.pdf [--title ...] [--author ...] [--blind]` | 清洗 DOCX/PDF/SVG 中的库标记（`python-docx`、`LibreOffice` 等）与隐私元数据 |
| `audit` | `... audit draft.pdf [--blind] [--forbidden-term ...] [--json report.json]` | 审查 DOCX/PDF 元数据洁净度、双盲泄露风险与禁用词 |
| `contact-sheet` | `... contact-sheet draft.pdf --out-dir preview [--dpi 150] [--cols 3]` | 将多页 PDF 拼合成高清晰度缩略图总览页，方便目视检查分页与公式 |
| `fig-audit` | `... fig-audit fig1.png --width-mm 89 --journal nature` | 核查科研配图分辨率、宽幅比例、裁切问题与目标期刊版心规范 |
| `replot-extract` / `replot-style` / `replot` | `... replot-style ... [--palette-catalog ...]` | 提取图表规范、套用顶刊 Matplotlib 样式（内置 Okabe-Ito / Nature / 机械工程配色）并生成可复现代码 |
| `diagram` | `... diagram arch.mmd arch.svg [--scale 2] [--theme neutral] [--transparent]` | 借助可选 `@mermaid-js/mermaid-cli` 渲染高清 Mermaid 架构图与流程图 |
| `init` | `... init my-paper --venue custom --lang zh --format docx` | 调用 `tools/init_paper_project.mjs` 初始化洁净论文工程（亦可用 `node tools/git-checkpoint.mjs` 做安全里程碑快照） |

Windows 用户也可直接双击或运行 [scripts/search_papers.cmd](scripts/search_papers.cmd) 进入交互式本地文献检索。

## 环境变量配置

所有路径默认基于仓库根目录（`Path(__file__).resolve().parent.parent`）自动解析，并支持以下可选覆盖：

| 环境变量 | 作用说明 |
| :--- | :--- |
| `ACADEMIC_WRITING_ROOT` | 覆盖工作台根目录 |
| `ACADEMIC_LIBRARY_DIR` | 指定 `search` 默认扫描的本地 PDF 文献库根目录 |
| `ACADEMIC_CACHE_DIR` | 指定本地 SQLite 文本与语义向量缓存目录 |
| `ACADEMIC_CONFIG` | 指定多库 JSON 配置文件路径（参考 [templates/library_config.example.json](templates/library_config.example.json)） |
| `TESSDATA_PREFIX` | 可选，指向本地 [Tesseract `tessdata_fast`](https://github.com/tesseract-ocr/tessdata_fast) 语言包以开启扫描件 OCR |
| `ACADEMIC_AUTHOR` | `compile` / `scrub` / `export-pdf` 写入的默认作者名（默认为空字符串 `""`，无任何个人硬编码） |
| `ACADEMIC_PALETTE_CATALOG` | 可选，自定义 `replot-style` 配色表文件路径 |
| `ACADEMIC_MML2OMML_XSL` | 可选，指向 Microsoft Word `MML2OMML.XSL` 以支持原生 OMML 公式转换 |
| `ACADEMIC_SOFFICE` | 可选，显式指定 LibreOffice `soffice` 可执行文件路径 |
| `ACADEMIC_USER_AGENT` | 可选，联网 `cite-verify` 时使用的礼貌 User-Agent |

## 沉淀的 SOP、技能卡与模板库

除命令行工具外，本仓库还收录了完整脱敏的实战指南、Agent 技能卡与可复现模板：

| 类别 | 内置资源 |
| :--- | :--- |
| 写作 SOP 与提示词（`guides/`） | [灵活写作工作流](guides/00-flexible-writing-workflow.md)、[去 AI 味与反防御表达规范](guides/01-de-ai-and-anti-defensive-style.md)、[模拟同行评审与审校提示词](guides/02-peer-review-and-audit-prompts.md)、[顶刊数据图双轨复刻 SOP](guides/03-figure-replot-dual-track-sop.md)、[一句话启动提示词](guides/04-quickstart-prompts.md)、[顶刊写作与配图解构手册](guides/05-journal-writing-and-figure-playbook.md)、[GB/T 7714 与 15835 速查](guides/06-gb-t-7714-and-15835-cheatsheet.md)、[期刊投稿格式规范](guides/07-journal-submission-specs.md)、[文献管理工具衔接指南](guides/08-reference-manager-bridge.md) |
| Agent 技能卡（`guides/skills/`） | [academic-de-ai](guides/skills/academic-de-ai/SKILL.md)、[academic-docx](guides/skills/academic-docx/SKILL.md)、[academic-peer-review](guides/skills/academic-peer-review/SKILL.md)、[academic-replot](guides/skills/academic-replot/SKILL.md) |
| 工程与绘图模板（`templates/`） | [figurespec_template.yaml](templates/figurespec_template.yaml)、[library_config.example.json](templates/library_config.example.json)、[project_agents_template.md](templates/project_agents_template.md)、[reproduce_template.py](templates/reproduce_template.py) |
| 开箱即用示例（`examples/`） | [sample_draft.md](examples/sample_draft.md)、[results.csv](examples/results.csv)、[calculation.json](examples/calculation.json)、[sample_bib.bib](examples/sample_bib.bib) |

## AI Agent 协作规范

让你的本地 AI 编程助手遵循 [AGENTS.md](AGENTS.md)，即可在每轮写作中直接基于本地证据推进，自动使用 `writing_pipeline.py numbers` 与 `prose-lint` 核验定量口径与文风、严格区分 OCR 片段与原页核验、坚守不篡改实验数据的红线，并在投稿成品阶段完成元数据清洗与目检。

## 离线测试与 CI 模板

仅需 Python 3.10+ 标准库与 Node.js 18+ 即可运行全量离线自动化测试：

```powershell
python -B -m py_compile tools/__init__.py tools/writing_pipeline.py tools/writing_doctor.py tools/paper_index.py tools/paper_search.py tools/result_check.py tools/prose_linter.py tools/cite_verifier.py tools/meta_scrubber.py tools/docx_engine.py tools/pdf_exporter.py tools/mpl_academic_style.py tools/paper_figure_replot.py tests/test_academic_kit.py
python -B -m unittest discover -s tests -v
node --check tools/init_paper_project.mjs
node --check tools/git-checkpoint.mjs
```

仓库内置了开箱可用的 GitHub Actions 模板 [docs/ci.yml.example](docs/ci.yml.example)（在 GitHub 网页端或授予 `workflow` 权限后复制到 `.github/workflows/ci.yml` 即可启用）。

## 学术诚信与开源许可

**严禁篡改或拼凑数据：** `numbers` 工具用于保障跨文件口径一致，但数字吻合并不能替代真实的实验与推导严谨性。请始终诚实区分实测值、推算值、假设值与示例值。

**仅发送公开题录：** 联网 `cite-verify` 仅向公开文献接口发送题录检索信息，切勿将保密初稿或私有数据发送到外部接口。

本仓库原创代码、指南、模板与示例采用 [MIT 许可证](LICENSE) 开源。
