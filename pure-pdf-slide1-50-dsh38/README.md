# `pure-pdf-slide1-50-dsh38` · 高审美 38 工具冻结格式 Slide-1 子集（50 条）

本目录存放 **50 条基于 `v1-frozen` 38 工具契约的纯 PDF 高审美第 1 页（Slide-1）学术封面轨迹**及其审计清单、冻结协议快照与 205 张真实多模态观察图，与 [`spliced-001-030`](../spliced-001-030/)、[`pure-pdf-abc`](../pure-pdf-abc/)、[`pure-pdf-resilience-40`](../pure-pdf-resilience-40/) **论文零重叠**。

- **主数据文件**：[`../dataset/slide1-50-dsh38-v1.jsonl`](../dataset/slide1-50-dsh38-v1.jsonl)（50 条 / 205 张观察图）
- **355 条汇总数据集**：[`../dataset/train-pure-pdf-dsh38-355.jsonl`](../dataset/train-pure-pdf-dsh38-355.jsonl)（V2 305 条无损升格底座 + 本子集 50 条）
- **详尽审计报告**：[`audit/slide1-50-audit.md`](audit/slide1-50-audit.md) · [`audit/slide1-50-audit.json`](audit/slide1-50-audit.json) · [`audit/merged-355-check.json`](audit/merged-355-check.json)
- **冻结工具合同**：[`contract-38tools-v1.json`](contract-38tools-v1.json) · [`tools-list.json`](tools-list.json) · [`manifest.json`](manifest.json)

## 核心配比与规范特点

| 维度 | 统计（共 50 条） |
| :--- | :--- |
| **会议覆盖** | CVPR / ICCV / ICLR / NeurIPS / ICML 各 **10 篇**（均经 PDF SHA-256 与规范化题名零重叠去重） |
| **深底 / 浅底** | **25 深底 / 25 浅底**（打破深浅与抓标/构图隐性绑定） |
| **官方透明 SVG 标** | **25 条**真实抓取并经 `fetch-asset` 转透明 PNG（深底配浅色圆角徽章 **10 条** + 浅底 **15 条**） |
| **五大构图打散** | 上下结构 `17` · 左文右图 `11` · 左图右文 `9` · 底部要点卡 `9` · 双图对比 `4` |
| **文件名与增量接口** | `cover.pptx` `20` 条 + `deck.pptx` `30` 条；全部显式传入 `slide_index=1` 并严格遵守单值 `pt` `margin` 规范 |
| **视觉自纠错与审稿** | `26` 条触发真实 `patch_commands(slide_index=1)` 局部修补并重看新版预览；`50/50` 先看带坐标网格整页再精准裁图（0 残注、0 网格泄漏、0 几何告警、50/50 独立逐像素回放吻合） |

## 50 篇成品总览图

| 前 25 篇（含试产 10 篇 + 扩批 15 篇） | 后 25 篇（扩批第 16–40 篇） |
| :---: | :---: |
| ![前 25 篇成品总览](../docs/assets/fig6_slide1_50_part1.jpg) | ![后 25 篇成品总览](../docs/assets/fig7_slide1_50_part2.jpg) |
