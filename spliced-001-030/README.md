# 拼接训练轨迹

这里有 30 条 OfficeCLI 封面训练样本。每条先取同篇论文真实 DSH 会话中首次实质制页之前的步骤，再接入根据原封面命令实际回放的制作、看图和交付过程。

| 目录 | 从这里看什么 |
|---|---|
| [cases](cases/) | 按编号打开逐步讲解、逐轮对话、预览图和可编辑 PPT。每篇的 `officecli/` 包含封面命令及其图片素材，命令中的相对路径以该目录为起点。 |
| [dataset](dataset/) | 每条 JSON 记录包含消息、工具定义和图片路径。单看一篇可打开 `rows/编号.json`。[train.jsonl](dataset/train.jsonl) 收录全部 30 篇，每篇一条。`all.jsonl` 的内容与它相同。加载图片时以本目录为根。 |

以 001 为例，可以顺着[逐步讲解](cases/001/逐步讲解.md)、[模型输入输出 JSON](dataset/rows/001.json)、[最终预览](cases/001/cover_preview.png)和[可编辑 PPT](cases/001/cover.pptx)依次查看。
