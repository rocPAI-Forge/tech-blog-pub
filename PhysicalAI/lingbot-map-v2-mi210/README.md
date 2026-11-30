# LingBot Map 2.0：MI210 上的可部署优化实践
> LingBot Map 2.0: Deployable Optimization on MI210

**语言 / Language:** [中文](#中文) · [English](#english)

→ 技术详解版 / Deep-dive: [README-details.md](README-details.md)

![LingBot Map 2.0 MI210 optimization preview](assets/gifs/lingbot-mi210-optimization-demo-preview.gif)

---

## 中文

### 概要

我们把 LingBot Map 2.0 在单张 AMD Instinct MI210（`gfx90a`）上的长上下文 attention，从不适合该 exact-shape 工作负载的通用 ROCm fallback，推进到项目自有、显式选择、fail-closed 的 vLLM fast path。

基线 post-prefix mean 是 **246.75 ms/frame，约 4.05 FPS**。<!-- claim: BASELINE_MS, BASELINE_FPS --> 绑定源码、容器镜像、运行时、GPU 架构与两棵编译缓存后，重复的第二进程复测得到 pooled post-warm 中位数 **101.722 ms/frame，约 9.831 FPS**。<!-- claim: POOLED_MEDIAN_MS, POOLED_MEDIAN_FPS -->

但中位数不是完整结论。保留所有尖峰后，pooled mean 为 **115.341 ms/frame，约 8.670 FPS**，其中记录到 **16 个 >200 ms spike**。<!-- claim: POOLED_MEAN_MS, POOLED_MEAN_FPS, POOLED_SPIKES --> 因此我们只说“典型约 10 FPS”；P1–P5 的正式结论仍是 **部署稳定 10 FPS：REJECTED**。<!-- claim: DEPLOYMENT_VERDICT -->

<video controls preload="metadata" poster="assets/gifs/lingbot-mi210-optimization-demo-preview.gif">
  <source src="assets/videos/lingbot-mi210-optimization-demo.mp4" type="video/mp4">
</video>

### 谁负责什么

- **MI210 / `gfx90a`** 是本次固定的硬件与 ISA 目标，结果不自动外推到其他 GPU。
- **vLLM backend** 在 LingBot Map 2.0 内负责 paged K/V cache、backend 选择，以及 `write → run → commit` 的事务边界；这不是把整套 SLAM 变成 LLM serving。
- **Triton** 承担项目自有的 partitioned-attention kernel 与 reducer；isolated kernel 时间不能当成端到端 streaming FPS。
- **`torch.compile`** 只覆盖 DPT、CameraBlock 等合适的非 attention tensor 区域；cache publication 和 Python 事务保持 eager。

最终 partition-v3 对完整 partition 使用 vector page lookup，对 tail/current K/V 做精确处理，再用 FP32 softmax statistics 合并 partial output。部署 wrapper 同时验证源码、镜像、运行时、Inductor/Triton cache 和 GPU 身份；cache miss fail closed，输出经隔离检查后原子发布。

### 没有藏起来的失败

AITER CK 没有匹配这组 exact shape；内部重分页更慢；固定 Camera buffer、完整 RoPE cache 与 synthetic prewarm 没有稳定收益；整帧激进编译造成不可接受的输出漂移；FlyDSL 原型虽通过 correctness，却没有胜过 Triton partition-v3。CPU/NUMA pinning、input preload 和更多 full prewarm 也没有消除尾延迟。

这些失败决定了最终写法：不能用排除 spike 的单次漂亮数字替代重复复测，不能用功能正确替代实时稳定性资格，也不能把仍 open、尚未 merged 的拆分 PR 栈写成 upstream 已支持。

### 质量与结论边界

官方 KITTI odometry 目前只完成 scene 04：**1/11 scenes**。<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES --> 它不是 KITTI aggregate，也不是完整七数据集协议。本文同样不是公平的跨运行时或跨 GPU benchmark；所有性能数字只描述固定的单 MI210、单流资格验证。

**明确拒绝的结论：**部署稳定 10 FPS（**REJECTED**）；<!-- claim: DEPLOYMENT_VERDICT --> isolated Triton kernel 等于端到端 FPS；KITTI scene 04 的 **1/11 scenes** 代表整体质量；<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES --> open PR 已经 merged upstream。

实现与拆分 PR 可从 [LingBot Map 2.0 upstream](https://github.com/Robbyant/lingbot-map-v2) 和 [完整参考 fork](https://github.com/alexhegit/lingbot-map-v2) 开始审阅。复现前请按仓库部署文档重新验证容器、ROCm/PyTorch/HIP、`gfx90a`、源码与双 cache；任一项变化都需要重新 prime 和实机验收。

---

## English

### Overview

We moved LingBot Map 2.0's long-context attention on one AMD Instinct MI210 (`gfx90a`) away from a generic ROCm fallback that did not fit the exact-shape workload, into a project-owned, explicitly selected, fail-closed vLLM fast path.

The baseline post-prefix mean was **246.75 ms/frame, or about 4.05 FPS**.<!-- claim: BASELINE_MS, BASELINE_FPS --> After binding source, container image, runtime, GPU architecture, and both compile-cache trees, repeated second-process measurements produced a pooled post-warm median of **101.722 ms/frame, or about 9.831 FPS**.<!-- claim: POOLED_MEDIAN_MS, POOLED_MEDIAN_FPS -->

The median is not the whole result. With every spike retained, the pooled mean was **115.341 ms/frame, or about 8.670 FPS**, including **16 spikes over 200 ms**.<!-- claim: POOLED_MEAN_MS, POOLED_MEAN_FPS, POOLED_SPIKES --> We therefore say “typical behavior near 10 FPS,” while the formal P1–P5 conclusion remains **deployment-stable 10 FPS: REJECTED**.<!-- claim: DEPLOYMENT_VERDICT -->

<video controls preload="metadata" poster="assets/gifs/lingbot-mi210-optimization-demo-preview.gif">
  <source src="assets/videos/lingbot-mi210-optimization-demo-en-titled.mp4" type="video/mp4">
</video>

[English subtitles](assets/videos/lingbot-mi210-optimization-demo-en-titled.srt)

### Responsibility boundaries

- **MI210 / `gfx90a`** is the fixed hardware and ISA target; the result does not automatically extend to other GPUs.
- The **vLLM backend** owns paged K/V cache use, backend selection, and the `write → run → commit` transaction boundary inside LingBot Map 2.0. It does not turn the whole SLAM pipeline into LLM serving.
- **Triton** implements the project-owned partitioned-attention kernel and reducer. Isolated kernel time cannot stand in for end-to-end streaming FPS.
- **`torch.compile`** covers suitable non-attention tensor regions such as DPT and CameraBlock; cache publication and Python transactions remain eager.

The final partition-v3 uses vector page lookup for full partitions, exact handling for the tail/current K/V, and FP32 softmax statistics to merge partial outputs. The deployment wrapper verifies source, image, runtime, Inductor/Triton caches, and GPU identity together. A cache miss fails closed, and output is validated in isolation before atomic publication.

### Failures we kept in the story

AITER CK had no matching kernel for this exact shape; internal repaging was slower; fixed Camera buffers, a full RoPE cache, and synthetic prewarm had no stable benefit; aggressive whole-frame compilation caused unacceptable output drift; and a correct FlyDSL prototype did not beat Triton partition-v3. CPU/NUMA pinning, input preload, and additional full prewarm also failed to remove the tail.

Those failures constrain the conclusion: a spike-filtered attractive run cannot replace repeated measurements, functional correctness cannot replace real-time stability qualification, and the still-open, unmerged split PR stack cannot be described as upstream support.

### Quality and claim boundary

Official KITTI odometry qualification currently covers scene 04 only: **1/11 scenes**.<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES --> It is not a KITTI aggregate and not the full seven-dataset protocol. This article is also not a fair cross-runtime or cross-GPU benchmark; every performance number describes one fixed, single-MI210, single-stream qualification.

**Explicitly rejected:** stable 10 FPS deployment (**REJECTED**);<!-- claim: DEPLOYMENT_VERDICT --> isolated Triton latency equals end-to-end FPS; KITTI scene 04's **1/11 scenes** establishes overall quality;<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES --> or open PRs are already merged upstream.

Start review from [LingBot Map 2.0 upstream](https://github.com/Robbyant/lingbot-map-v2) and the [complete reference fork](https://github.com/alexhegit/lingbot-map-v2). Before reproducing, follow the repository deployment documentation to revalidate the container, ROCm/PyTorch/HIP versions, `gfx90a`, source, and both caches. Any change requires re-priming and a new physical acceptance run.
