# 用 OfficeCLI 制作论文封面 · 492 条多模态 SFT 轨迹

这套数据用于训练模型阅读论文、选择素材、编写 OfficeCLI 命令并检查渲染结果。001–492 各对应一篇论文和一条拼接训练对话，全部用于训练。每条轨迹都能按编号找到论文、工具调用、实际预览和可编辑的 PowerPoint 封面。

[打开合并训练集 · 492 条](dataset/train.jsonl) · [纯 PDF V2 训练集 · 305 条](dataset/train-pure-pdf-v2.jsonl) · [详细阶段汇报（在线图文）](docs/PROGRESS_REPORT.md) · [详细汇报 Word 版](docs/纯PDF端到端PPT-Agent详细阶段汇报.docx) · [浏览 131–492](spliced-131-492/README.md#按论文查看) · [浏览 031–130](spliced-031-130/README.md#按论文查看) · [浏览 001–030](#按论文查看)

| 批次 | 制作任务与来源 |
|---|---|
| [001–030](spliced-001-030/) | 从论文和公开资料取材，保留原始 DSH 制作会话以及拼接后的 OfficeCLI 训练样本。 |
| [031–130](spliced-031-130/) | 提供论文、来源记录和候选素材。拼接轨迹展示如何根据带文件名的素材拼图选材、排版，再查看 OfficeCLI 实际渲染的预览。 |
| [131–492](spliced-131-492/) | 从论文和带文件名的候选拼图取材，用 OfficeCLI 制作可编辑封面。独立保存选材与终稿验收的真实看图会话。 |

## 跟着一条轨迹看制作过程

**001 · SNIP** 的要求是保留四位作者，并放入论文里的双编码器示意图。轨迹先扫描论文图注，定位到第 3 页并打开原图。OfficeCLI 初稿里的示意图两端被截掉，下缘还多出半行图注。随后模型回到同一页重新裁图、制页并查看终稿。

| 初稿 · 输入标签和右端矩阵被截断 | 终稿 · 从左侧输入到右端矩阵均完整可见 |
|---|---|
| ![SNIP 初稿，双编码器图裁切不全](spliced-001-030/cases/001/draft_preview.png) | ![SNIP 终稿，双编码器图完整显示](spliced-001-030/cases/001/cover_preview.png) |

[逐轮输入与输出](spliced-001-030/cases/001/轨迹.md) · [OfficeCLI 终稿命令](spliced-001-030/cases/001/officecli/cover.commands.json) · [可编辑的 PPTX](spliced-001-030/cases/001/cover.pptx)

016 从作者项目页取得主图，首次渲染后看图交付。025 在白底预览中发现标题颜色太浅，用 `patch_commands` 将标题改成深蓝色。[016 一次制页](spliced-001-030/cases/016/逐步讲解.md) · [025 局部修订](spliced-001-030/cases/025/逐步讲解.md)

## 读取训练数据

| 训练文件 | 纯 PDF 起步（001–030） | 论文与候选素材（031–492） | 合计 |
|---|---:|---:|---:|
| [每篇一次](dataset/train.jsonl) | 30 行 | 462 行 | 492 行 |
| [纯 PDF 样本采样两次](dataset/train-pdf2x.jsonl) | 60 行 | 462 行 | 522 行 |

两个文件都覆盖同样的 492 篇论文，可任选一个作为训练入口。522 行版逐字复用原对话，按固定种子 42 打乱行序。两类任务都可以查询公开资料，后 462 篇的工作区还提供来源记录及候选素材。训练对话中的封面预览来自制页后的渲染。纯 PDF 起步的样本占比从 6.1% 提高到 11.5%。

用旧评测复测时，可用与全量训练编号去重后的论文检查模型只收到 PDF 时的表现。REPA 的评测 PDF 与训练编号 095 的 PDF 逐字节相同，应单列为已见论文的流程复测。比较两种采样方案时可固定训练更新步数和推理工具预算，并分别记录模型是否找到方法图、裁图是否完整、能否交付可编辑封面。[095 · REPA 样本](spliced-031-130/cases/095/逐步讲解.md)

合并文件 `dataset/train.jsonl` 每行是一篇论文的完整对话。图片随仓库提供，合并版的图片路径以仓库根目录为起点。分批下载训练行时，图片路径以对应批次目录为起点。要查看一行的完整字段，可以打开 [001 的训练 JSON](spliced-001-030/dataset/rows/001.json)。

| 字段 | 读取方式 |
|---|---|
| `messages` | 按顺序读取用户要求、助手回复、工具调用与工具返回。助手轮的 `loss: true` 表示监督该轮回复或工具调用，`loss: false` 表示保留为后续上下文。 |
| `tools` | 本条对话可用的 6 个工具及其参数定义。制页调用的 `arguments` 中可以看到模型需要生成的 OfficeCLI 命令。 |
| `images` | 按顺序将每个 `<image>` 占位符与列表中的下一张图片配对。素材图、首稿和终稿按实际查看顺序出现。 |

<details>
<summary>用 Python 读取第一条样本</summary>

在仓库根目录运行以下代码，可看到 001 的用户要求和三张图片的位置。

```python
import json
from pathlib import Path

root = Path(".")
with (root / "dataset/train.jsonl").open(encoding="utf-8") as stream:
    sample = json.loads(next(stream))

print(next(m["content"] for m in sample["messages"] if m["role"] == "user"))
for relative_path in sample["images"]:
    path = root / relative_path
    assert path.is_file(), path
    print(path)
```

</details>

492 条样本均按多模态模板核验了图片与监督标记，成品也经过独立 OfficeCLI 回放。可以按篇检查各批的验证结果。[合并集验证记录](dataset/validation.json) · [001–030 验证记录](spliced-001-030/dataset/validation.json) · [031–130 验证记录](spliced-031-130/dataset/validation.json) · [131–492 验证记录](spliced-131-492/dataset/validation.json)

合并集有 209 条封面带可编辑机构署名，83 条样本包含视觉精修。[131–492 逐篇署名与版式核验](spliced-131-492/reports/directed-revision.json) · [86 次 patch 的前后预览与像素差](dataset/patch-validation.json)

## 按论文查看

下表列出 001–030。[131–492 目录](spliced-131-492/README.md#按论文查看)。[031–130 的论文、讲解和封面见新增目录](spliced-031-130/README.md#按论文查看)。点论文题名打开原始 PDF。「讲解」列出每轮做了什么、看到了什么以及是否计入损失。「封面」打开最终预览。

| 编号 | 论文 PDF | 拼接样本 |
|---|---|---|
| 001 | [SNIP: Bridging Mathematical Symbolic and Numeric Realms with Unified Pre-training](real-001-030/papers/001.pdf) | [讲解](spliced-001-030/cases/001/逐步讲解.md) · [封面](spliced-001-030/cases/001/cover_preview.png) |
| 002 | [YouDream: Generating Anatomically Controllable Consistent Text-to-3D Animals](real-001-030/papers/002.pdf) | [讲解](spliced-001-030/cases/002/逐步讲解.md) · [封面](spliced-001-030/cases/002/cover_preview.png) |
| 003 | [Enabling Differentially Private Federated Learning for Speech Recognition: Benchmarks, Adaptive Optimizers and Gradient Clipping](real-001-030/papers/003.pdf) | [讲解](spliced-001-030/cases/003/逐步讲解.md) · [封面](spliced-001-030/cases/003/cover_preview.png) |
| 004 | [Adam Can Converge Without Any Modification On Update Rules](real-001-030/papers/004.pdf) | [讲解](spliced-001-030/cases/004/逐步讲解.md) · [封面](spliced-001-030/cases/004/cover_preview.png) |
| 005 | [Model Zoos: A Dataset of Diverse Populations of Neural Network Models](real-001-030/papers/005.pdf) | [讲解](spliced-001-030/cases/005/逐步讲解.md) · [封面](spliced-001-030/cases/005/cover_preview.png) |
| 006 | [Linear Causal Representation Learning from Unknown Multi-node Interventions](real-001-030/papers/006.pdf) | [讲解](spliced-001-030/cases/006/逐步讲解.md) · [封面](spliced-001-030/cases/006/cover_preview.png) |
| 007 | [A novel notion of barycenter for probability distributions based on optimal weak mass transport](real-001-030/papers/007.pdf) | [讲解](spliced-001-030/cases/007/逐步讲解.md) · [封面](spliced-001-030/cases/007/cover_preview.png) |
| 008 | [Soft-Unification in Deep Probabilistic Logic](real-001-030/papers/008.pdf) | [讲解](spliced-001-030/cases/008/逐步讲解.md) · [封面](spliced-001-030/cases/008/cover_preview.png) |
| 009 | [Scattering Vision Transformer: Spectral Mixing Matters](real-001-030/papers/009.pdf) | [讲解](spliced-001-030/cases/009/逐步讲解.md) · [封面](spliced-001-030/cases/009/cover_preview.png) |
| 010 | [Benchmarking Estimators for Natural Experiments: A Novel Dataset and a Doubly Robust Algorithm](real-001-030/papers/010.pdf) | [讲解](spliced-001-030/cases/010/逐步讲解.md) · [封面](spliced-001-030/cases/010/cover_preview.png) |
| 011 | [Provably Safe Neural Network Controllers via Differential Dynamic Logic](real-001-030/papers/011.pdf) | [讲解](spliced-001-030/cases/011/逐步讲解.md) · [封面](spliced-001-030/cases/011/cover_preview.png) |
| 012 | [Generating Images with Multimodal Language Models](real-001-030/papers/012.pdf) | [讲解](spliced-001-030/cases/012/逐步讲解.md) · [封面](spliced-001-030/cases/012/cover_preview.png) |
| 013 | [OGC: Unsupervised 3D Object Segmentation from Rigid Dynamics of Point Clouds](real-001-030/papers/013.pdf) | [讲解](spliced-001-030/cases/013/逐步讲解.md) · [封面](spliced-001-030/cases/013/cover_preview.png) |
| 014 | [Unprocessing Seven Years of Algorithmic Fairness](real-001-030/papers/014.pdf) | [讲解](spliced-001-030/cases/014/逐步讲解.md) · [封面](spliced-001-030/cases/014/cover_preview.png) |
| 015 | [Weakly Coupled Deep Q-Networks](real-001-030/papers/015.pdf) | [讲解](spliced-001-030/cases/015/逐步讲解.md) · [封面](spliced-001-030/cases/015/cover_preview.png) |
| 016 | [Spontaneous Symmetry Breaking in Generative Diffusion Models](real-001-030/papers/016.pdf) | [讲解](spliced-001-030/cases/016/逐步讲解.md) · [封面](spliced-001-030/cases/016/cover_preview.png) |
| 017 | [Core-sets for Fair and Diverse Data Summarization](real-001-030/papers/017.pdf) | [讲解](spliced-001-030/cases/017/逐步讲解.md) · [封面](spliced-001-030/cases/017/cover_preview.png) |
| 018 | [Rewiring Neurons in Non-Stationary Environments](real-001-030/papers/018.pdf) | [讲解](spliced-001-030/cases/018/逐步讲解.md) · [封面](spliced-001-030/cases/018/cover_preview.png) |
| 019 | [Barely Random Algorithms and Collective Metrical Task Systems](real-001-030/papers/019.pdf) | [讲解](spliced-001-030/cases/019/逐步讲解.md) · [封面](spliced-001-030/cases/019/cover_preview.png) |
| 020 | [Explaining the Law of Supply and Demand via Online Learning](real-001-030/papers/020.pdf) | [讲解](spliced-001-030/cases/020/逐步讲解.md) · [封面](spliced-001-030/cases/020/cover_preview.png) |
| 021 | [Orthogonal Contrastive Learning for Multi-Representation fMRI Analysis](real-001-030/papers/021.pdf) | [讲解](spliced-001-030/cases/021/逐步讲解.md) · [封面](spliced-001-030/cases/021/cover_preview.png) |
| 022 | [Structure-Aware Image Segmentation with Homotopy Warping](real-001-030/papers/022.pdf) | [讲解](spliced-001-030/cases/022/逐步讲解.md) · [封面](spliced-001-030/cases/022/cover_preview.png) |
| 023 | [A Unified Model for Compressed Sensing MRI Across Undersampling Patterns](real-001-030/papers/023.pdf) | [讲解](spliced-001-030/cases/023/逐步讲解.md) · [封面](spliced-001-030/cases/023/cover_preview.png) |
| 024 | [Blur2Blur: Blur Conversion for Unsupervised Image Deblurring on Unknown Domains](real-001-030/papers/024.pdf) | [讲解](spliced-001-030/cases/024/逐步讲解.md) · [封面](spliced-001-030/cases/024/cover_preview.png) |
| 025 | [Olympus: A Universal Task Router for Computer Vision Tasks](real-001-030/papers/025.pdf) | [讲解](spliced-001-030/cases/025/逐步讲解.md) · [封面](spliced-001-030/cases/025/cover_preview.png) |
| 026 | [Conformal Prediction and MLLM aided Uncertainty Quantification in Scene Graph Generation](real-001-030/papers/026.pdf) | [讲解](spliced-001-030/cases/026/逐步讲解.md) · [封面](spliced-001-030/cases/026/cover_preview.png) |
| 027 | [Sketch Down the FLOPs: Towards Efficient Networks for Human Sketch](real-001-030/papers/027.pdf) | [讲解](spliced-001-030/cases/027/逐步讲解.md) · [封面](spliced-001-030/cases/027/cover_preview.png) |
| 028 | [CholecTrack20: A Multi-Perspective Tracking Dataset for Surgical Tools](real-001-030/papers/028.pdf) | [讲解](spliced-001-030/cases/028/逐步讲解.md) · [封面](spliced-001-030/cases/028/cover_preview.png) |
| 029 | [DiffAssemble: A Unified Graph-Diffusion Model for 2D and 3D Reassembly](real-001-030/papers/029.pdf) | [讲解](spliced-001-030/cases/029/逐步讲解.md) · [封面](spliced-001-030/cases/029/cover_preview.png) |
| 030 | [FocusMAE: Gallbladder Cancer Detection from Ultrasound Videos with Focused Masked Autoencoders](real-001-030/papers/030.pdf) | [讲解](spliced-001-030/cases/030/逐步讲解.md) · [封面](spliced-001-030/cases/030/cover_preview.png) |

[早期版本归档](https://github.com/laishuo133/ppt-sft-traces/tree/full-001-030)收录了制作脚本、原始封面蓝图、审计报告和中间产物。
