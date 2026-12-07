# 数据规范与训练协议说明（V2）

本文档定义 [`dataset/train-pure-pdf-v2.jsonl`](../dataset/train-pure-pdf-v2.jsonl) 的样本结构、工具协议、视觉闭环监督规则与推荐训练参数。

---

## 1. JSONL 样本结构

每一行对应一篇论文的完整纯 PDF 端到端多模态轨迹，包含以下三个顶层字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `tools` | `list[dict]` | 6 个 OpenAI Function-Calling 工具定义与严格 JSON Schema 参数约束 |
| `messages` | `list[dict]` | 按轮次排列的 `system`、`user`、`assistant` 与 `tool` 消息序列 |
| `images` | `list[str]` | 按出现顺序与消息中 `<image>` 占位符一一配对的图像路径（均相对于仓库根目录） |

### 1.1 `loss` 监督掩码规则

每条 `assistant` 消息均带有布尔字段 `loss`：

- `loss: true`：参与监督损失计算的推理、工具调用或交付答复。涵盖：首页解析、检索与抓取、全篇图注扫描、看整页后精准裁切、`render_slide` 正确成稿、视觉审稿诊断、`patch_commands` 修复、以及最终交付说明。
- `loss: false`：仅作为后续上文（不计入梯度），用于保留两类真实试错轨迹：
  1. 故意构造的「残次初裁 / 初版微瑕草稿」，使模型仅从后续「看 `cover_preview.png` → 发现瑕疵 → 重裁或 `patch_commands` 修正」的完整纠错动作中学习；
  2. 极少数工具瞬时网络异常或格式报错的重试铺垫步（全集占比极低）。

---

## 2. 系统提示词与六工具契约

### 2.1 System Prompt（223 字）

```text
你可以读取论文、查询来源，用 OfficeCLI 制作可编辑的 PowerPoint。根据用户要求选择内容，题名、署名和机构以论文或已核实来源为准。在当前工作目录中处理文件。制作单页时先用 set 配置画布，再 add slide，然后按绘制顺序添加 shape 和 picture。用可辨识的英文 name 命名各元素，坐标以左上角为原点，长度用 pt，图片使用实际取得的文件。打开渲染的预览图，核对图文和布局后交付；需要修改时再次渲染并看图。
```

### 2.2 六工具能力边界

1. **`bash`**：读取 `paper.pdf` 首页（`pdftotext` / `fitz`）、全篇扫描 `Figure / Fig.` 图注并输出页码、渲染目标整页（`pdftoppm`）、对已看过的图像执行 `PIL.Image.crop((l, t, r, b))`、以及使用 `curl` 下载前序检索/抓取结果中真实出现的官方 Logo 资源。
2. **`web_search`**：以自然语言关键词查询论文官方页面与会议/机构标识页（V2 起严禁将 `http://` / `https://` 直接写入 query，连续不重复相同查询，无果最多 1–2 次即主动止损）。
3. **`web_fetch`**：抓取前序 `web_search` 返回的官方 URL 核对元信息与直链。
4. **`read_image`**：视觉闭环闸门——裁图前必看对应整页图；生成或修订 `cover.pptx` 后必看 `cover_preview.png` 核验图文后再交付。
5. **`mcp__officecli_ppt__render_slide`**：构建单页可编辑 `cover.pptx` 并同步输出 `1280×720` 的 `cover_preview.png`：
   - 画布默认 `16:9`（`slideWidth: "960pt"`, `slideHeight: "540pt"`）；
   - 以左上角为原点，长度统一使用 `pt` 单位，元素均带可读英文 `name`（如 `venue`、`paper_title`、`authors`、`affiliations`、`figure_panel`、`method_figure`）；
   - `shape.props` 中 **`text` 与 `runs` 严格二选一互斥**，避免双重文本渲染。
6. **`mcp__officecli_ppt__patch_commands`**：对既有元素按 `name` 局部调整位置、尺寸、字号、颜色、换行或替换图片文件。

---

## 3. 四类轨迹原型分布（V2 · 305 条）

| 原型 | 条数 | 核心训练能力 |
|---|---:|---|
| **A 类（纯文字 + 几何）** | 73 | 无需外部插图，依靠深/浅色卡片、几何装饰条与字体层次构建高美学学术封面 |
| **B 类（PDF 原文插图）** | 61 | 全篇 `fitz` 扫图注定位页码 → `pdftoppm` 渲页 → 看整页定位边界 → `PIL.crop()` 切出无残行方法图 |
| **C1 / C2 类（官方 Logo ± PDF 图）** | 101 | 通过真实 `web_search → web_fetch → curl` 取得官网高分辨率会议/机构 Logo 并无违和排入；无可靠直链时诚实文字降级 |
| **Resilience 类（搜索止损韧性）** | 40 | 官网或 Logo 搜索返回噪音/超时时，1–2 次内主动止损并回退 `paper.pdf` 顺利完成高质量交付 |
| **真实探索锚点（`001–030`）** | 30 | 保留原始 DSH 真实多步探索、重裁与 `patch_commands` 纠错路径 |

---

## 4. 推荐 SFT 训练与推理配置（`Qwen3.8-27B` 已验证配方）

- **训练配置（`2 × NVIDIA A40 96GB`）**：
  - `ms-swift 4.6.1`，NF4 QLoRA + BF16 计算 + 2-GPU DDP，`use_liger_kernel=true`，`gradient_checkpointing=true`（`use_reentrant=false`），**冻结 ViT**，LLM 全线性层挂载 LoRA（`enable_thinking=False`）；
  - 有效 batch size = `8`（单卡 batch `1` × 梯度累积 `4` × `2` 卡），推荐 **`learning_rate = 3e-5`**，训 **`2 Epoch`** 并每 `20` 步存盘，优先选择 **`loss ≈ 0.18 – 0.25`** 黄金区间的 checkpoint（避免 `< 0.10` 引发状态机僵化）。
- **端到端推理配置**：
  - 空工作区仅放 `paper.pdf`；`temperature = 0.2`，`presence_penalty = 0.2`，`seed = 42`，`enable_thinking = False`，建议预算 `max_turns = 18`、`max_calls = 36`。
  - 评测渲染端需确保 `text` 与 `runs` 严格互斥并在 `patch_commands` 切换时自动清理旧字段。
