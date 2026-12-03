# 真实 DSH 会话 001–030

[按论文编号浏览真实会话](cases/) · [原始论文 PDF](papers/) · [论文题名、来源与校验值](papers.json)

每篇论文对应一个编号。30 篇共保留 57 次启动或续跑，包含中断、失败及随后恢复的记录。以 [001](cases/001/) 为例，可按用途打开以下文件。

| 想看什么 | 打开哪里 |
|---|---|
| 实际怎样做封面 | [第 01 次会话](cases/001/attempts/01/trace.md)。同一编号下的尝试按顺序排列。每份记录保留该次提示、全部已归档公开步骤、工具回执、结束原因和对应图像链接。 |
| 实际发送的提示 | 每次尝试的 [input.txt](cases/001/attempts/01/input.txt)。续跑时给出的补充要求也保存在对应尝试下。 |
| 事件或工具定义 | 每次尝试的 [events.jsonl](cases/001/attempts/01/events.jsonl) 和 [context.json](cases/001/attempts/01/context.json)。 |
| 这篇的真实运行成品 | [PowerPoint](cases/001/cover.pptx) 和[预览图](cases/001/cover_preview.png)。 |
| 终稿的 OfficeCLI 命令及素材 | [officecli](cases/001/officecli/)。命令里的素材路径相对于同目录。 |

013 和 024 的便携版终稿命令将各一条旧工作区绝对路径换成同目录的素材路径，两张图片的 SHA-256 均与原素材一致。可从[整理前的完整归档](https://github.com/laishuo133/ppt-sft-traces/tree/full-001-030/real-001-030)查看原样的命令、逐步 JSONL、候选素材、检查报告和制作脚本。
