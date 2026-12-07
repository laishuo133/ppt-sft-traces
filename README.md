# 纯 PDF 端到端学术论文封面 Agent · 305 条多模态 SFT 轨迹（V2）

本仓库用于训练**单模型、纯 PDF 端到端**的学术论文封面生成 Agent（面向 `Qwen3.8-27B` 多模态 SFT）。工作区只提供一个原始 `paper.pdf`，不依赖任何外部预处理脚本，由模型自主完成整条闭环：**读取首页题名/作者/机构 → 联网核验或止损回退 → 全篇扫描 `Figure` 图注定位页码 → 渲染整页 PNG 并看图精准裁剪核心插图 → 按需检索下载官方会议/机构标识 → 用 OfficeCLI 生成可编辑高美学 `cover.pptx` → 查看渲染预览图 `cover_preview.png` 自纠错并复查交付。**

[V2 训练集 · 305 条](dataset/train-pure-pdf-v2.jsonl) · [15 项门禁验证报告](dataset/validation-pure-pdf-v2.json) · [详细阶段进展汇报（图文）](docs/PROGRESS_REPORT.md) · [详细汇报 Word 版](docs/纯PDF端到端PPT-Agent详细阶段汇报.docx) · [001–030 真实探索](spliced-001-030/) · [235 条纯 PDF 高美学](pure-pdf-abc/) · [40 条搜索止损韧性](pure-pdf-resilience-40/)

---

## 数据构成（合计 305 条 / 549 张多模态观察图）

| 子集目录 | 条数 | 类型与来源说明 | 对应目录 |
|---|---:|---|---|
| **001–030（真实探索锚点）** | **30** | 早期真实 DSH 端到端纯 PDF 探索拼接，含 `fitz` 全篇扫图注、看页裁图、官网检索/抓标与纠错回溯 | [spliced-001-030/](spliced-001-030/) · [real-001-030/](real-001-030/) |
| **pure-pdf-abc（高美学纯 PDF 重构）** | **235** | 由既有顶会封面按图像来源溯源重构为纯 PDF 入口：`A` 纯排版 `73` + `B` PDF 原文插图 `61` + `C1` 官方 Logo `83` + `C2` PDF 插图+Logo `18`（已剔除 `227` 条依赖原作者 PPT 独有插画/头像的 `D` 类；`45` 条无可靠官网直链的冷门机构诚实文字降级） | [pure-pdf-abc/](pure-pdf-abc/) · [逐条索引](pure-pdf-abc/reports/cases.md) |
| **pure-pdf-resilience-40（搜索止损韧性）** | **40** | 从未使用论文新增：`20` 条论文官网搜不到/超时在 `≤ 2` 次内止损并直接基于 `paper.pdf` 完成封面（含 `8` 条极简开放指令 + `4` 条抓取超时恢复）+ `20` 条主图已裁好但会议/机构 Logo 无果时立即止损改用文字署名排版 | [pure-pdf-resilience-40/](pure-pdf-resilience-40/) · [重叠核验](pure-pdf-resilience-40/reports/overlap.json) |
| **合并训练集（V2）** | **305** | 全部采用统一的 **223 字短 System Prompt** 与 **6 个工具 Schema**（`bash`、`read_image`、`web_search`、`web_fetch`、`mcp__officecli_ppt__render_slide`、`mcp__officecli_ppt__patch_commands`），所有观察图路径均相对于仓库根目录 | [train-pure-pdf-v2.jsonl](dataset/train-pure-pdf-v2.jsonl) |

---

## 15 项零容忍质量门禁（V2 全量实测）

| 核验维度 | V2 实测结果 | 说明 |
|---|---|---|
| **样本与观察图完整性** | **305 条 / 549 张观察图** | 全部 `<image>` 占位符与图片文件逐一匹配，`0` 缺图，`0` 损坏文件 |
| **首轮排版监督覆盖率** | `render_slide(loss=True)` **`250 / 305 (82.0%)`** | 残次初裁或微瑕初稿标记 `loss=False`，仅监督看图诊断、精准裁切与最终修复/排版 |
| **真实视觉闭环纠错** | **`86` 处纠错**（`patch_commands` `59 / 19.3%` + 二次重裁 `27 / 8.9%`） | 初稿与终稿预览图 100% 存在真实像素差异，`0` 零像素差 `patch` |
| **搜索与查询卫生** | `web_search` 含 `http(s)://` **`0 / 571`**，`site:` **`29.9%`** | 清除全部 URL 搜索词与上游私有控制字符（`\ue200–\ue2ff` / `wordlim:` / 裸数组），同条连续重复相同查询为 **`0`** |
| **纯 PDF 物理隔离与接地** | **`0` 泄漏 / `0` 未接地 URL** | `0` 条提及 `source.json` / `candidates.jpg` / `reference.png` / `/Users/`；所有 `web_fetch` 与 `curl` 地址均在前序结果中真实出现 |
| **找图规范与独立回放** | 新增 275 条 **`0` 盲裁 / `0` 盲跳页** | `text` 与 `runs` 严格互斥（`0` 双写），`loss=True` 轮次 `0` 报错，终稿验收发言 **`305/305` 独立**，与 4 篇评测论文（`MobileNetV2` / `Subword Units` / `FPN` / `Mask R-CNN`）`0` 重叠 |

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

## 目录结构

```text
ppt-sft-traces/
├── README.md
├── dataset/
│   ├── train-pure-pdf-v2.jsonl          # 主训练集（305 条纯 PDF 端到端 V2）
│   └── validation-pure-pdf-v2.json      # 15 项零容忍门禁与覆核报告
├── docs/
│   ├── PROGRESS_REPORT.md               # 详细阶段进展汇报（在线图文版）
│   ├── 纯PDF端到端PPT-Agent详细阶段汇报.docx  # 7 页完整排版汇报（可下载）
│   └── assets/                          # 汇报配图（fig1–fig5）
├── spliced-001-030/                     # 001–030 真实 DSH 拼接轨迹与成品
├── real-001-030/                        # 001–030 原始论文 PDF 与原始会话留痕
├── pure-pdf-abc/                        # 235 条 A/B/C1/C2 纯 PDF 重构轨迹、脚本与验收报告
└── pure-pdf-resilience-40/              # 40 条搜索止损韧性轨迹、真实视觉回执与拼图
```

---

## 快速读取示例

在仓库根目录运行以下代码，即可加载全部 305 条对话并校验全部 549 张多模态图片路径：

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
print("All images and <image> placeholders verified!")
```

---

## 版本演进与清理说明

- 为聚焦**单模型纯 PDF 端到端**主线并保持主分支整洁，本仓库已移除早期依赖预备 `inputs/source.json + assets/` 的旧版轨迹目录（`spliced-031-130/`、`real-031-130/`、`spliced-131-492/`、`real-131-492/`、`pure-pdf-pilot-7/`）以及旧合并文件（`train.jsonl`、`train-pdf2x.jsonl`、`train-pure-pdf.jsonl`）。
- 上述历史数据与中间演进仍完整保留在 Git 历史记录中（如 `eae5175b` 为 492 条旧版 `assets/` 终版，`337a254f` 为 V1 265 条纯 PDF 版）。关于各轮训练超参、`loss` 曲线与端到端评测诊断详情，请查看 [详细阶段进展汇报](docs/PROGRESS_REPORT.md)。
