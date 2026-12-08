# 纯 PDF 端到端学术论文封面 Agent 轨迹数据集（305 条 V2 · 549 张观察图）

[![Dataset](https://img.shields.io/badge/Dataset-305_Pure--PDF_V2-1B365D.svg)](dataset/train-pure-pdf-v2.jsonl)
[![Images](https://img.shields.io/badge/Verified_Images-549%2F549-0F766E.svg)](dataset/validation-pure-pdf-v2.json)
[![Quality Gates](https://img.shields.io/badge/Quality_Gates-16%2F16_Passed-16A34A.svg)](scripts/verify_dataset.py)
[![Protocol](https://img.shields.io/badge/Agent_Loop-6_Tools_OfficeCLI-B45309.svg)](docs/DATA_SCHEMA.md)

本仓库专注于 **「单页学术论文封面 · 100% 纯 PDF 端到端输入」** 多模态 Agent 轨迹数据集的构建、物理来源溯源、多轮清洗、质量门禁与规范化交付。每条轨迹均从仅包含原始 `paper.pdf` 的干净工作区起步（**不预置任何裁剪图片或 `assets/` 素材目录**），完整记录 Agent 解析论文首页、自然关键词检索、按需抓取官方标识（无果时主动止损）、全篇扫描图注、看整页后精准裁图、使用 [OfficeCLI](docs/DATA_SCHEMA.md) 构建单页 `cover.pptx`、视觉审稿自纠错并最终交付的完整多模态交互过程。

> **关联仓库**：配套的模型微调脚本、实验记录与评测对比已拆分至独立仓库 [`laishuo133/ppt-agent-training`](https://github.com/laishuo133/ppt-agent-training)；本仓库仅聚焦 **轨迹数据本体、数据来源演进与质量校验**。

[V2 全量轨迹 · 305 条](dataset/train-pure-pdf-v2.jsonl) · [官方验证报告](dataset/validation-pure-pdf-v2.json) · [数据规范与六工具协议](docs/DATA_SCHEMA.md) · [轨迹来源与构建全记录](docs/TRAJECTORY_CONSTRUCTION.md) · [Word 详细构建说明](docs/纯PDF学术封面轨迹整理与构建说明.docx) · [一键校验脚本](scripts/verify_dataset.py)

---

## 一、轨迹是怎么来的（四阶段演进与端到端闭环）

### 1.1 数据集四阶段构建流水线

全量 `305` 条纯 PDF 轨迹经历了「真实探索清洗 → 扩量暴露入口失配 → 物理溯源剔除伪图并重铸 → 去 URL 搜词与止损补强定版」四次迭代：

```mermaid
flowchart LR
    S1["阶段一：spliced-001-030<br/>30 条真实 DSH 探索拼接<br/>8 轮清洗确立 6 工具协议"] --> M["汇合：265 条 Pure-PDF"]
    S2["阶段二：031–492 候选<br/>462 条顶会封面（曾含 assets/）"] --> A{"逐篇物理来源审计"}
    A -->|"A(73)+B(61)+C1(83)+C2(18)"| S3["阶段三：pilot-7 → pure-pdf-abc<br/>235 条纯 PDF 重铸<br/>45 个小众 Logo 诚实文本降级"]
    A -->|"PDF 中物理不存在原 PPT 插画/头像"| D["果断剔除 227 条 D 类<br/>及废弃 assets/ 目录"]
    S3 --> M
    M --> S4["阶段四：去 URL 搜词 (44→0)<br/>site: 64.8%→29.9%"]
    R40["新增 pure-pdf-resilience-40<br/>20 官网止损 + 20 Logo 止损"] --> V2["定版：train-pure-pdf-v2.jsonl<br/>305 条 / 7,036 消息 / 549 观察图"]
    S4 --> V2
    V2 --> QA["verify_dataset.py<br/>16 项零容忍门禁 100% PASSED"]
```

### 1.2 单条纯 PDF 轨迹工具闭环

```mermaid
flowchart TD
    A["工作区唯一输入：paper.pdf"] --> B["bash: pdftotext / fitz 读取首页题名·作者·机构·脚注"]
    B --> C["web_search + web_fetch: 自然关键词核验官方来源 / 按需抓取官方 Logo"]
    C -->|"1-2 次无果或超时（resilience 止损）"| D["以 paper.pdf 首页为准，或改用清晰文字署名"]
    C -->|"检索与抓取接地成功"| D
    D --> E["bash (fitz): 全篇扫描 Figure / Fig. 图注定位目标页"]
    E --> F["pdftoppm 渲整页 PNG + read_image 看整页 → PIL.crop() 裁取核心图"]
    F --> G["render_slide: 生成 960×540pt 可编辑 cover.pptx + cover_preview.png"]
    G --> H["read_image('cover_preview.png'): 多模态视觉审稿"]
    H -->|"存在裁切残行 / 对比度 / 对齐瑕疵"| I["重裁或 patch_commands 增量精修（触发二次看图复查）"]
    I --> H
    H -->|"图文完整且布局清晰"| J["交付可编辑 cover.pptx"]
```

---

## 二、全量 305 条轨迹全景分类与精确统计

### 2.1 三大互不重叠子集构成

| 子集目录 | 条数 | 占比 | 观察图 | 助手轮次 | 来源与构建说明 | 入口 |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **`spliced-001-030`**（锚点） | **30** | 9.8% | 75 | `8–16`（均 `10.7`） | 早期真实 DSH 端到端纯 PDF 探索拼接，经过 8 轮深洗（System Prompt `6,585→223` 字、38→6 工具、全篇扫图注替换 11 处魔法跳页） | [spliced-001-030/](spliced-001-030/) · [real-001-030/](real-001-030/) |
| **`pure-pdf-abc`**（溯源重铸） | **235** | 77.0% | 386 | `6–17`（均 `9.9`） | 从 462 篇顶会封面经物理溯源剔除 227 条 D 类后重铸：`A` 纯文字几何 `73` + `B` PDF 原图 `61` + `C1` 官方 Logo `83` + `C2` 原图+Logo `18`（45 个无可靠直链机构诚实文字降级） | [pure-pdf-abc/](pure-pdf-abc/) · [逐条索引](pure-pdf-abc/reports/cases.md) · [降级清单](pure-pdf-abc/reports/degradations.json) |
| **`pure-pdf-resilience-40`** | **40** | 13.1% | 88 | `9–14`（均 `10.8`） | 从完全未重叠论文新建：`20` 条官网无果/超时（≤2 次止损回退 `paper.pdf`，含 8 条开放指令与 4 条 0.30s 超时恢复）+ `20` 条裁好主图后 Logo 无果立即改用文字署名 | [pure-pdf-resilience-40/](pure-pdf-resilience-40/) · [去重核验](pure-pdf-resilience-40/reports/overlap.json) |
| **合计（Pure-PDF V2）** | **305** | **100%** | **549** | 均 `10.1` | 统一 **223 字 System Prompt** + **6 工具 Schema**；总计 **7,036 条消息**、**3,091 助手轮次**（`loss=True 96.3%` / `loss=False 3.7%`） | [train-pure-pdf-v2.jsonl](dataset/train-pure-pdf-v2.jsonl) |

### 2.2 六工具调用与视觉/版式多样性

- **工具调用总计 `2,786` 次**：`bash`（**912**）、`read_image`（**549**，与观察图严格 1:1）、`web_search`（**495**，共 571 条查询词）、`web_fetch`（**438**）、`mcp__officecli_ppt__render_slide`（**333**，`250/305 = 82.0%` 含监督渲染）、`mcp__officecli_ppt__patch_commands`（**59**，`19.3%`）。
- **视觉自纠错闭环 `86` 例**：`59` 条 `patch_commands` 局部修补 + `27` 条（`8.9%`）看图诊断后重新精裁；初版残次步保留为 `loss=false` 上下文（共 `115` 轮），仅监督看图诊断与修复交付步骤（`2,976` 轮）。
- **视觉与来源多样性**：深色模式 **68 条**（`#192D40` / `#262E40` / `#163C35` / `#332C45` 等）+ 浅色模式 **237 条**；纯排版无图 `81` / 单图 `170` / 多图 `54`；含独立可编辑 `affiliations` **155 条**；覆盖 NeurIPS（`90`）、CVPR（`90`）、ICLR（`62`）、ICML（`39`）、ICCV（`12`）、其他/arXiv（`12`）。

---

## 三、16 项零容忍质量门禁（实测全部 `0` 失败）

| 核验维度 | V2 实测结果 | 校验内容与约束边界 |
| :--- | :---: | :--- |
| **协议与 Schema 一致性** | **`0` 偏差** | System Prompt（`223` 字符）与 6 工具 JSON Schema 在全量 305 条中字节级一致 |
| **多模态图像 1:1 对齐** | **`549 / 549`（`0` 缺失）** | 所有 `<image>` 占位符与 `images` 列表长度相等且磁盘文件真实非空 |
| **物理隔离与路径卫生** | **`0` 泄漏** | 全集零 `source.json`、`candidates.jpg`、`reference.png`、`/Users/` 或废弃 `assets/` 引用 |
| **搜索与查询卫生** | **`http(s)://` `0 / 571`** | 清除原 44 条 URL 搜词与上游私有噪声（`\ue200–\ue2ff`、`wordlim:`、`Crawled:`、裸 `[[` 数组），`site:` 占 `29.9%`，连续重复搜索 `0` |
| **URL 接地（Grounding）** | **`0` 幻觉链接** | 所有 `web_fetch` 与 `curl` 下载地址均在论文正文或前序搜索/抓取结果中真实出现过 |
| **非盲裁与视觉自纠错** | **`0` 盲裁 / `86` 纠错** | 裁图前必先全篇扫图注并 `read_image` 看整页；`patch_commands` 与 `re-crop` 均具真实像素差异，`0` 空修补 |
| **文本互斥、去重与断链** | **`0` 冲突 / `0` 断链** | `text` 与 `runs` 严格互斥；`loss=True` 报错 `0`；305 条终稿汇总文本 `305/305` 独立；三大子集论文 `0` 重叠；全仓库 Markdown `0` 断链 |

---

## 四、可视化示例（全部来自实际轨迹产物）

### 1. PDF 原文精裁自纠错（Case `170` · CVPR 2023）
Agent 全篇扫描图注定位第 4 页并看整页后初裁，发现预览底边露出残行 `Figure 2` 图注（`loss=false`）；看图诊断后精准上移底边重裁并保留关键几何符号 `L_geo`，复查确认后交付终稿（`loss=true`）：

![Case 170 裁图自纠错对比](docs/assets/fig1_self_correction_170.png)

### 2. `pure-pdf-abc` 裁图与真抓官方 Logo 质检总览

| PDF 原文精裁主图 QA（40 张抽样） | 真实联网抓取官方顶会 / 机构 Logo QA |
| :---: | :---: |
| ![PDF 原文主图质检拼图](docs/assets/fig2_abc_figure_qa.jpg) | ![官方 Logo 质检拼图](docs/assets/fig3_abc_marks_qa.jpg) |

### 3. `pure-pdf-resilience-40` 搜索无果 1–2 次主动止损成品（40 篇）

| 类型 ① · 官网检索无果/超时止损（20 篇） | 类型 ② · 裁图后 Logo 无果改用文字署名（20 篇） |
| :---: | :---: |
| ![类型① 20 篇成品总览](docs/assets/fig4_v2_covers_paper.jpg) | ![类型② 20 篇成品总览](docs/assets/fig5_v2_covers_logo.jpg) |

---

## 五、仓库目录结构与快速校验

```text
ppt-sft-traces/
├── README.md                              # 仓库总览（聚焦轨迹数据本体与来源演进）
├── .gitignore
├── dataset/
│   ├── train-pure-pdf-v2.jsonl            # 唯一权威主数据集（305 条轨迹 / 7,036 消息 / 549 观察图）
│   └── validation-pure-pdf-v2.json        # 官方 16 项自动化校验报告
├── docs/
│   ├── DATA_SCHEMA.md                     # JSONL 字段、6 工具契约与 loss 掩码规范
│   ├── TRAJECTORY_CONSTRUCTION.md         # 详细轨迹演进脉络、全景统计、典型样本逐轮拆解与 FAQ
│   ├── 纯PDF学术封面轨迹整理与构建说明.docx # 14 页完整排版 Word 说明文档
│   └── assets/                            # 轨迹 QA 与成品可视化配图（fig1–fig5）
├── scripts/
│   └── verify_dataset.py                  # 零第三方依赖 16 项零容忍一键校验脚本
├── spliced-001-030/                       # 子集 1：30 条真实 DSH 拼接清洗轨迹与成品
├── real-001-030/                          # 子集 1：30 篇原始论文 PDF 与原始 DSH 会话留痕
├── pure-pdf-abc/                          # 子集 2：235 条物理溯源重构轨迹、QA 拼图与降级记录
└── pure-pdf-resilience-40/                # 子集 3：40 条搜索止损韧性轨迹、真实观察图与去重核验
```

在仓库根目录执行单行命令（纯标准库 Python 3，零第三方依赖），即可一键验证全量 `305` 条轨迹、`549` 张图片、全部门禁与 Markdown 链接：

```bash
python3 scripts/verify_dataset.py
```

直接读取 V2 轨迹数据：

```python
import json
from pathlib import Path

root = Path(".")
with (root / "dataset/train-pure-pdf-v2.jsonl").open(encoding="utf-8") as f:
    rows = [json.loads(line) for line in f if line.strip()]

print(f"Loaded {len(rows)} pure-PDF V2 trajectories")
for row in rows:
    img_tags = sum((m.get("content") or "").count("<image>") for m in row["messages"])
    assert img_tags == len(row["images"])
    for rel in row["images"]:
        assert (root / rel).is_file(), f"Missing image: {rel}"
```

---

## 六、版本归档说明

- 主分支 `main` 仅保留 **100% 纯 PDF 端到端 V2** 有效轨迹与数据文档；
- 早期依赖预置 `assets/` 图片目录的旧版轨迹（`eae5175b`）、初版 265 条合并文件（`337a254f`）及过程临时文件均完整保留在 Git 提交历史中，主分支已保持最简干净状态；
- 模型微调与评测对比代码已独立迁移至 [`laishuo133/ppt-agent-training`](https://github.com/laishuo133/ppt-agent-training)。
