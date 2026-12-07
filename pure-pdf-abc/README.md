# 纯 PDF 封面轨迹 031–492

本批收录 235 条，按原编号升序排列。235 份工作区输入均核对了 PDF 的 SHA-256。合并文件前 30 行来自 001–030，图片路径以仓库根目录为基准。

| 文件 | 用途 |
|---|---|
| [本批训练行](dataset/train.jsonl) | 235 条 A、B、C1、C2 轨迹 |
| [合并训练集 V2（305 条）](../dataset/train-pure-pdf-v2.jsonl) | 当前主分支合并集（含本批 235 条已清洗轨迹），可从仓库根目录解析全部观察图 |
| [逐条验收表](reports/cases.md) | 轮次、观察图数、裁图页码、标识来源，以及预览、PPTX、轨迹链接 |
| [机器可读索引](reports/case-index.json) | 含原版 PDF 来源和机构署名处理 |
| [校验结果](validation.json) | 协议门禁、独立 OfficeCLI 回放、覆盖率与逐条结果 |
| [修订像素记录](reports/revision-pixels.json) | 初稿与终稿的哈希、变化区域和局部修订目标 |
| [标识处理记录](reports/degradations.json) | 改用文字署名、会议标识，或合并、省略图位的案例 |
| [D 类排除编号](reports/excluded-D.json) · [范围内跳过编号](reports/skipped.json) | 筛选范围对账 |

新执行的 228 条将完整 PDF 首页、论文与标识检索记录、图片观察和 OfficeCLI 工具回执存放在各自的 `real/<id>/` 下。论文核实使用公网搜索或按题名检索会议官方论文目录。标识的入集检索、抓取和下载回执保存在 `08-logo-provenance.json`，论文核实回执保存在 `09-paper-verification.json`。7 条迁入样板保留原始会话记录。图像会话通过哈希与实际观察图对应。

覆盖率的分母为 235 条轨迹。一次成稿 164 条，重裁重渲 24 条，两组合计 188 条含受监督的 `render_slide`。另有 47 条以受监督的 `patch_commands` 完成修订。按全部 259 次渲染调用计算，188 次参与损失。网络重试统计训练行中带失败回执的下载轮，素材发现和复验日志保存在 `real/` 与 `reports/`。

在本目录、使用装有 Pillow、PyMuPDF、jsonschema、requests、Beautiful Soup 的 Python 环境，可依次运行以下命令复验。独立回放记录按 PPTX 哈希复用，环境中的 OfficeCLI 用于生成缺失的记录。

```bash
python scripts/validate.py
python scripts/merge.py
python scripts/audit.py
```
