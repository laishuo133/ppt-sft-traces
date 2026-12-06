# 纯 PDF 搜索止损样本

本目录收录 40 篇论文各一条完整轨迹。独立训练集位于 [dataset/resilience-40.jsonl](dataset/resilience-40.jsonl)，与旧集拼接后的 305 条位于 [train-pure-pdf-v2.jsonl](../dataset/train-pure-pdf-v2.jsonl)。两份 JSONL 的图片路径均从仓库根目录解析。

| 场景 | 篇数 | 封面制作 |
|---|---:|---|
| 论文官网检索止损 | 20 | 10 篇只搜一次，10 篇换词再搜一次。4 篇对搜索结果里的候选 DOI 实际发起限时抓取并超时。8 篇使用开放式组会指令。 |
| 标识检索止损 | 20 | 先在官方论文目录匹配题名、打开论文页，再从 PDF 裁图。16 篇进行一次标识搜索，4 篇再检索对应年份的会议标识。全部以可编辑文字署名。 |

每篇的 PDF、源页、裁图、幻灯片、预览和逐步讲解位于 `cases/<id>/`。对应的搜索回执、工具结果和多模态模型原始回答位于 `real/<id>/`。`crop-locator-vision.json` 与 `final-vision.json` 用 SHA-256 指向训练中实际可见的图片。官网故障样本使用 Bing RSS 检索，4 条额外用 Crossref 查询邻近书目。4 次候选链接抓取采用 0.30 秒的连接和读取超时预算。这是有意设置的故障条件，保存了真实请求异常。两组各有 4 条保留修订前后的预览。标识组 4 条微调样本的首次制页同时监督文字止损决定和完整排版，随后在看过初稿后调整署名对比度。

旧 265 条仅离线改写搜索参数，保留历史工具返回。逐项变化可在 [查询对照](reports/query-edits.json) 中查看。原版 PDF 的 SHA-256、留出论文及题名去重记录见 [重叠核验](reports/overlap.json)。

| 总览 | 官网检索止损 | 标识检索止损 |
|---|---|---|
| 原文裁图 | [20 张裁图](reports/crops-paper.jpg) | [20 张裁图](reports/crops-logo.jpg) |
| 封面 | [20 张封面](reports/covers-paper.jpg) | [20 张封面](reports/covers-logo.jpg) |

[新增集验收](validation.json) 和 [合并集验收](../dataset/validation-pure-pdf-v2.json) 记录每项门禁与逐篇结果。独立 OfficeCLI 进程的校验与重新截图回执在 `reports/replay/`。13 项历史门禁中，完整制页监督覆盖率沿用 V1 的按轨迹计数方式，报告也给出逐次制页调用的比例。
