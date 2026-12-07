# 纯 PDF 端到端学术论文封面 Agent（`Qwen3.8-27B` SFT · 305 条 V2 多模态轨迹）

[![Pure-PDF V2](https://img.shields.io/badge/Dataset-305_Pure--PDF_V2-1B365D.svg)](dataset/train-pure-pdf-v2.jsonl)
[![Images](https://img.shields.io/badge/Verified_Images-549%2F549-0F766E.svg)](dataset/validation-pure-pdf-v2.json)
[![Quality Gates](https://img.shields.io/badge/Quality_Gates-15%2F15_Passed-16A34A.svg)](scripts/verify_dataset.py)
[![Backbone](https://img.shields.io/badge/Model-Qwen3.8--27B_QLoRA-4338CA.svg)](docs/DATA_SCHEMA.md)
[![Protocol](https://img.shields.io/badge/Agent_Loop-6_Tools_OfficeCLI-B45309.svg)](docs/PROGRESS_REPORT.md)

本仓库面向 **单模型、纯 PDF 端到端** 学术论文封面制作 Agent 的多模态微调（SFT）。任务工作区只提供一个原始 `paper.pdf`，**不依赖任何外部前置脚本或预备素材**：由模型自主读取首页信息、按需检索与抓标（并在无果时主动止损）、全篇扫描图注定位页码、看整页后精准裁切核心图、调用 [OfficeCLI](docs/DATA_SCHEMA.md) 生成可编辑的单页 `cover.pptx`、查看渲染预览图自主纠错并最终交付。

[V2 训练集 · 305 条](dataset/train-pure-pdf-v2.jsonl) · [15 项门禁验证报告](dataset/validation-pure-pdf-v2.json) · [数据规范与协议](docs/DATA_SCHEMA.md) · [一键校验脚本](scripts/verify_dataset.py) · [详细阶段汇报（图文）](docs/PROGRESS_REPORT.md) · [详细汇报 Word 版](docs/纯PDF端到端PPT-Agent详细阶段汇报.docx)

---

## Agent 端到端闭环架构

```mermaid
flowchart TD
    A["空工作区输入：paper.pdf"] --> B["bash: pdftotext / fitz 读取首页题名·作者·机构·脚注"]
    B --> C["web_search + web_fetch: 自然关键词核验官方来源 / 按需抓取官方 Logo"]
    C -->|"1-2 次无果或超时（V2 韧性止损）"| D["以 paper.pdf 首页为准，或改用清晰文字署名"]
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

## 核心特性

- **100% 纯 PDF 真实前置链路**：彻底剥离早期预喂 `inputs/source.json + assets/` 的捷径与 `227` 条依赖原 PPT 自定义插画/头像的样本，所有 `305` 条轨迹均从光秃秃的 `paper.pdf` 起步，杜绝训练集与真机端到端推理的入口分布冲突。
- **V2 搜索止损韧性设计**：清零 `44` 条把 `http(s)://` 直接写入 `web_search` 的脏查询、`site:` 过度依赖从 `64.8%` 降至 `29.9%`，并新增 `40` 条官网/Logo 检索失败时在 `≤ 2` 次内主动止损并保底交付高美学封面的韧性样本。
- **真实视觉闭环与 Loss Masking**：每轮 `PIL.crop()` 前均有对应整页 `read_image`，每次成稿/修稿后均有 `cover_preview.png` 实看反馈；故意保留的残次初裁/微瑕初稿标记 `loss: false`，仅监督看图诊断与纠错交付步骤（`render_slide(loss=True)` 占比 `82.0%`）。
- **零依赖一键自检**：提供标准库 Python 校验脚本 [scripts/verify_dataset.py](scripts/verify_dataset.py)，克隆仓库后单条命令即可复核全量 `305` 条样本、`549` 张图片、查询卫生、URL 接地与全部文档链接。

---

## 数据构成（305 条轨迹 / 549 张观察图）

| 子集目录 | 条数 | 类型与来源说明 | 入口 |
|---|---:|---|---|
| **001–030（真实探索锚点）** | **30** | 早期真实 DSH 端到端纯 PDF 探索拼接，含全篇扫图注、看页裁图、官网检索/抓标与纠错回溯 | [spliced-001-030/](spliced-001-030/) · [real-001-030/](real-001-030/) |
| **pure-pdf-abc（高美学重构）** | **235** | 由顶会封面按图像来源溯源重构为纯 PDF 入口：`A` 纯排版 `73` + `B` PDF 原图 `61` + `C1` 官方 Logo `83` + `C2` PDF 原图+Logo `18`（`45` 条冷门机构无可靠官网直链诚实降级为文字署名） | [pure-pdf-abc/](pure-pdf-abc/) · [逐条索引](pure-pdf-abc/reports/cases.md) |
| **pure-pdf-resilience-40（搜索止损韧性）** | **40** | 从未使用论文新增：`20` 条官网搜不到/超时（含 `8` 条开放指令 + `4` 条超时恢复）在 `≤ 2` 次内止损直出高美学封面 + `20` 条主图裁好后 Logo 无果立即改用文字署名排版 | [pure-pdf-resilience-40/](pure-pdf-resilience-40/) · [重叠核验](pure-pdf-resilience-40/reports/overlap.json) |
| **合并训练集（V2）** | **305** | 统一 **223 字短 System Prompt** + **6 工具 Schema**，全部图片路径以仓库根目录为基准 | [train-pure-pdf-v2.jsonl](dataset/train-pure-pdf-v2.jsonl) |

---

## 15 项零容忍质量门禁与实验进展

| 核验维度 | V2 实测结果 | 详细说明 |
|---|---|---|
| **样本与观察图完整性** | **305 条 / 549 张** | 全部 `<image>` 占位符与图像文件逐一对齐，`0` 缺图，`0` 空文件 |
| **首轮排版监督覆盖率** | **`250 / 305 (82.0%)`** | `render_slide(loss=True)` 占比 `82.0%`，初稿试错步精确掩码为 `loss=False` |
| **真实视觉闭环纠错** | **`86` 处纠错** | `patch_commands` `59` 条（`19.3%`）+ 二次重裁 `27` 条（`8.9%`），`0` 零像素差 `patch` |
| **搜索与查询卫生** | `http(s)://` **`0 / 571`** | 清除全部 URL 搜词与私有控制字符（`\ue200–\ue2ff` / `wordlim:` / 裸数组），`site:` 占 `29.9%`，连续重复查询 `0` |
| **物理隔离与 URL 接地** | **`0` 泄漏 / `0` 未接地** | `0` 提及 `source.json` / `candidates.jpg` / `reference.png` / `/Users/`；全部 `web_fetch` 与 `curl` 地址均在前序结果中出现 |
| **合规性、互斥与去重** | **`0` 双写 / `0` 重叠** | 新增 275 条 `0` 盲裁/`0` 盲跳页；`text` 与 `runs` 严格互斥；终稿话术 `305/305` 独立；与 4 篇评测论文（`MobileNetV2` / `Subword Units` / `FPN` / `Mask R-CNN`）`0` 重叠 |

> **训练与评测速览**：在 `2 × NVIDIA A40 (96GB)` 上用 `ms-swift` NF4 QLoRA 训练 `Qwen3.8-27B`，**Pure-PDF V1（265 条）** 已验证单模型在零预处理下自主扫图精裁并端到端交付高美学 `FPN` 与 `Subword` 封面（零样本 Base 为 `0/4`），同时定位了评测 `web_search` 退化与训练集缺止损样本的死因；**V2（305 条）** 已清零上述病根，即将以 `lr=3e-5`（锁 `loss ≈ 0.18–0.25`）启动训练与「正常搜索 + 断网压力」双模式评测。完整步数曲线、逐篇轨迹回放与路线演进请参见 [详细阶段进展汇报](docs/PROGRESS_REPORT.md)。

---

## 视觉效果示例

### 1. 纯 PDF 视觉闭环自纠错（Case `170` · CVPR 2023）
模型全篇扫描图注定位第 4 页并查看整页后裁剪，初稿预览底边仍残留一行 `Figure 2` 图注；看图诊断后精准上移底边重裁（同时完整保留下方 `L_geo` 符号），复查确认后交付终稿：

![Case 170 视觉闭环自纠错对比](docs/assets/fig1_self_correction_170.png)

### 2. V2 搜索止损韧性封面抽样（40 篇新增）
当官网搜索返回无关噪音或旧年份官方 Logo 不可得时，模型在 `1–2` 次内主动止损并直接基于 `paper.pdf` 扫图精裁、完成深色/浅色高美学排版：

| 论文官网搜索无果止损（20 篇） | 会议 / 机构标识搜索无果止损（20 篇） |
| :---: | :---: |
| ![V2 类型① 20 篇成品总览](docs/assets/fig4_v2_covers_paper.jpg) | ![V2 类型② 20 篇成品总览](docs/assets/fig5_v2_covers_logo.jpg) |

---

## 仓库目录结构

```text
ppt-sft-traces/
├── README.md
├── .gitignore
├── dataset/
│   ├── train-pure-pdf-v2.jsonl               # 主训练集（305 条纯 PDF 端到端 V2）
│   └── validation-pure-pdf-v2.json           # 15 项零容忍门禁官方验证报告
├── docs/
│   ├── PROGRESS_REPORT.md                    # 详细阶段进展汇报（在线图文版）
│   ├── DATA_SCHEMA.md                        # JSONL 字段、Loss Masking 与训练超参规范
│   ├── 纯PDF端到端PPT-Agent详细阶段汇报.docx   # 7 页完整排版汇报（Word 下载版）
│   └── assets/                               # 汇报与 README 配图（fig1–fig5）
├── scripts/
│   └── verify_dataset.py                     # 零依赖一键校验脚本（数据、图片、门禁、死链）
├── spliced-001-030/                          # 001–030 真实 DSH 拼接轨迹与成品
├── real-001-030/                             # 001–030 原始论文 PDF 与原始会话留痕
├── pure-pdf-abc/                             # 235 条 A/B/C1/C2 纯 PDF 重构轨迹与验收报告
└── pure-pdf-resilience-40/                   # 40 条搜索止损韧性轨迹、真实视觉回执与拼图
```

---

## 快速校验与加载

在仓库根目录执行单行命令（无需任何第三方包），即可完成全量 305 条轨迹、549 张图片、查询卫生与全部 Markdown 链接的一键自检：

```bash
python3 scripts/verify_dataset.py
```

在训练或评测脚本中直接读取 V2 数据集：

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

## 版本归档说明

- 主分支仅保留面向**单模型纯 PDF 端到端 V2** 的有效数据与文档；早期依赖预备 `inputs/source.json + assets/` 的旧轨迹目录（`031–492` 原格式）、临时 7 条样板目录、构建过程日志与 V1 `train-pure-pdf.jsonl` 已从主分支移除，均完整保留在 Git 历史记录中（`eae5175b` 为 492 条旧版 `assets/` 终版，`337a254f` 为 V1 265 条纯 PDF 版）。
