# 轨迹数据规范与六工具协议说明（V2）

本文档定义 [`dataset/train-pure-pdf-v2.jsonl`](../dataset/train-pure-pdf-v2.jsonl) 的样本结构、六工具调用协议、`loss` 掩码标记原则以及自动化校验约定。

---

## 1. JSONL 样本结构

每一行对应一篇论文的完整纯 PDF 端到端多模态轨迹，包含以下三个顶层字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `tools` | `list[dict]` | 6 个 OpenAI Function-Calling 工具定义与严格 JSON Schema 参数约束 |
| `messages` | `list[dict]` | 按轮次排列的 `system`、`user`、`assistant` 与 `tool` 消息序列 |
| `images` | `list[str]` | 按出现顺序与消息中 `<image>` 占位符严格 1:1 配对的图像路径（相对于仓库根目录） |

### 1.1 `loss` 掩码标记原则

每条 `assistant` 消息均带有布尔字段 `loss`（全集 `3,091` 轮助手回复中，`loss=true` 占 `96.3%`，`loss=false` 占 `3.7%`）：

- `loss: true`（**2,976 轮**）：标准正向动作与最终交付，包括：首页文本提取、自然关键词检索、官网/Logo 抓取与核验、全篇图注扫描、看整页后精准裁切、`render_slide` 正确成稿、视觉审稿诊断、`patch_commands` 局部微调以及最终交付汇总。
- `loss: false`（**115 轮**）：仅作为后续对话上下文保留，用于记录两类真实中间过程：
  1. 刻意保留的「残次初裁 / 初版轻微排版缺陷草稿」，确保后一步「看 `cover_preview.png` → 精准指出问题 → 重裁或 `patch_commands` 修正（标为 `loss: true`）」具备完整真实的视觉纠错因果链；
  2. 极少数瞬时网络超时（如 `0.30s` 连接/读取超时）或工具异常前的试探动作。

---

## 2. 系统提示词与六工具契约

### 2.1 System Prompt（统一 223 字符）

```text
你可以读取论文、查询来源，用 OfficeCLI 制作可编辑的 PowerPoint。根据用户要求选择内容，题名、署名和机构以论文或已核实来源为准。在当前工作目录中处理文件。制作单页时先用 set 配置画布，再 add slide，然后按绘制顺序添加 shape 和 picture。用可辨识的英文 name 命名各元素，坐标以左上角为原点，长度用 pt，图片使用实际取得的文件。打开渲染的预览图，核对图文和布局后交付；需要修改时再次渲染并看图。
```

### 2.2 六工具能力边界与使用规范

1. **`bash`**（全集 **912** 次）：在当前干净工作区（初始仅含 `paper.pdf`）执行 `pdftotext` / `fitz`（PyMuPDF）提取首页元数据、全篇扫描 `Figure / Fig.` 图注定位目标页码、`pdftoppm` 渲染目标整页 PNG、对已看过的图像执行 `PIL.Image.crop((l, t, r, b))`，以及下载并校验在前序检索/抓取结果中真实出现的官方 Logo 资源。
2. **`web_search`**（全集 **495** 次 / **571** 条查询）：以自然语言关键词查询论文官方页面与会议/机构视觉标识页。V2 严格禁止把 `http://` 或 `https://` 直接写进查询词（`0 / 571`），禁止连续重复完全相同的搜索词（`0` 次），无果最多尝试 1–2 次即主动止损。
3. **`web_fetch`**（全集 **438** 次）：抓取论文正文或前序 `web_search` 结果中真实出现过的网页 URL，提取题名、作者与高清官方 Logo 资源链接（`0` 未接地幻觉 URL）。
4. **`read_image`**（全集 **549** 次）：多模态视觉闭合闸门——每次裁图前必须先看整页 PNG，每次生成或修订 `cover.pptx` 后必须查看 `cover_preview.png` 核对无误后再交付。
5. **`mcp__officecli_ppt__render_slide`**（全集 **333** 次）：按顺序构建单页可编辑 `cover.pptx` 并同步输出 `1280×720` 的 `cover_preview.png`：
   - 默认 `16:9` 画布（`slideWidth: "960pt"`, `slideHeight: "540pt"`）；
   - 坐标以左上角为原点，单位 `pt`，元素均使用可读英文 `name`（如 `venue`、`paper_title`、`authors`、`affiliations`、`figure_panel`、`method_figure`）；
   - `shape.props` 中 **`text` 与 `runs` 严格二选一互斥**，全集 `0` 处双字段冲突。
6. **`mcp__officecli_ppt__patch_commands`**（全集 **59** 次）：按 `name` 对已有幻灯片元素做局部坐标、字号、换行、配色或图片替换调整，每次修补必须产生真实视觉/结构差异（`0` 例零像素差空调用）。

---

## 3. 五类轨迹原型分布（V2 · 305 条）

| 子集 / 原型 | 条数 | 核心动作特征与视觉呈现 |
| :--- | :---: | :--- |
| **`pure-pdf-abc · A 类`**（纯文字 + 几何排版） | **73** | 无需论文配图或外部图标，依靠深/浅色版式、几何分隔线与字体层级完成高美学封面 |
| **`pure-pdf-abc · B 类`**（PDF 原文插图） | **61** | 全篇 `fitz` 扫图注定位页码 → `pdftoppm` 渲整页 → `read_image` 看整页定界 → `PIL.crop()` 切出无图注残行的清晰主图 |
| **`pure-pdf-abc · C1 / C2 类`**（官方 Logo ± 原文图） | **101**（`83+18`） | 真实联网抓取官方顶会/高校机构透明底 Logo 并自然嵌入（45 个无可靠官网直链的小众机构诚实降级为文字署名） |
| **`pure-pdf-resilience-40`**（搜索止损韧性） | **40** | 官网或 Logo 检索返回噪音或超时时，1–2 次内主动止损并平滑回退 `paper.pdf` 扫图或清晰文字署名交付 |
| **`spliced-001-030`**（真实探索锚点） | **30** | 早期真实 DSH 端到端纯 PDF 探索拼接，保留完整跨页扫图注、重裁与局部修补纠错轨迹 |

---

## 4. 目录路径约定与自动化校验

- **路径基准**：`dataset/train-pure-pdf-v2.jsonl` 中所有 `images` 路径均以仓库根目录为基准（如 `pure-pdf-abc/cases/170/observations/04_final.png`），严禁出现宿主机绝对路径（`/Users/`）或旧版 `assets/` 目录引用。
- **官方报告与文档**：机器可读全量门禁结果见 [`dataset/validation-pure-pdf-v2.json`](../dataset/validation-pure-pdf-v2.json)；全过程演进与典型案例逐轮拆解见 [`docs/TRAJECTORY_CONSTRUCTION.md`](TRAJECTORY_CONSTRUCTION.md)。
- **一键自检**：仓库根目录执行 `python3 scripts/verify_dataset.py`（仅依赖 Python 3 标准库），自动验证 16 项零容忍质量门禁与全仓库 Markdown 内部链接完整性（[`scripts/verify_dataset.py`](../scripts/verify_dataset.py)）。

---

## 5. 38 工具冻结扩展协议（`v1-frozen` · 355 条）

为支持与完整 38 工具环境及后续多页 Deck 无缝兼容，仓库新增冻结版协议数据集 [`dataset/train-pure-pdf-dsh38-355.jsonl`](../dataset/train-pure-pdf-dsh38-355.jsonl) 与 [`dataset/slide1-50-dsh38-v1.jsonl`](../dataset/slide1-50-dsh38-v1.jsonl)，工具契约固定为 [`pure-pdf-slide1-50-dsh38/contract-38tools-v1.json`](../pure-pdf-slide1-50-dsh38/contract-38tools-v1.json)：

1. **V2 305 条底座无损升格**：保留全部 `305` 条原始 `messages` 与 `images` 字节不变，仅将外层 `tools` 替换为冻结版 38 项定义；经 `v1-frozen` 严格 Pydantic 校验确认 **`305/305`（`333` 次 `render_slide` 与 `59` 次 `patch_commands`）全部 `0` 报错通过**。
2. **新增 50 条高审美 Slide-1 规范（`pure-pdf-slide1-50-dsh38`）**：
   - 使用固定 **623 字符** 38 工具系统提示词；
   - `bash` 阶段规范示范 `pdf-inspect paper.pdf` 扫页定界与 `fetch-asset` 下载/转换官网 `.svg`/`.png` 透明标；
   - `mcp__officecli_ppt__render_slide` 与 `patch_commands` **100% 显式传入 `slide_index=1`**，并严格遵守单值非负 `pt` `margin`（`^(?:\d+(?:\.\d+)?|\.\d+)pt$`）及向下兼容多页 Deck 续写结构；
   - 全量可通过 `python3 scripts/verify_dataset.py --dataset dataset/train-pure-pdf-dsh38-355.jsonl --schema dsh38-v1` 自动化验证（报告见 [`dataset/validation-pure-pdf-dsh38-355.json`](../dataset/validation-pure-pdf-dsh38-355.json)）。
