# SHARP 单图 3DGS：在 MI210/ROCm 上完成预测资格验证
> SHARP Single-Image 3DGS: Qualifying Prediction on MI210/ROCm

**语言 / Language:** [中文](#中文) · [English](#english)

→ 技术详解版 / Deep-dive: [README-details.md](README-details.md)

![SHARP 在 MI210/ROCm 与 A30/CUDA 上的分阶段部署演示](assets/gifs/sharp-rocm-deployment-demo-preview.gif)

[完整双语 MP4 / Full bilingual MP4](assets/videos/sharp-rocm-deployment-demo-bilingual.mp4) · [字幕 / Subtitles](assets/code/sharp-rocm-deployment-demo-bilingual.srt)

---

## 中文

### 概要

我们把 Apple SHARP 的单图 3D Gaussian Splatting 预测路径放到 AMD Instinct MI210 / ROCm 上做了一次有边界的资格验证：MI210 完成 prediction 与 PLY generation，检查的杯子输出包含 **1,179,648** 个 splats。 <!-- claim: MI210_MUG_SPLATS -->

三条 inference-stage 记录分别是：A30/CUDA **5.250 s**，但卡上有并发训练负载且首次尝试 OOM，不能当作空闲卡 benchmark； <!-- claim: A30_INFERENCE_STAGE --> MI210/ROCm cold **110.407 s**，其中包含首次 AOTriton 编译； <!-- claim: MI210_COLD_INFERENCE_STAGE --> MI210/ROCm warm **1.523 s**，这只是 inference stage，不是完整 CLI wall time。 <!-- claim: MI210_WARM_INFERENCE_STAGE -->

这些数字用于解释部署过程，不构成 A30 与 MI210 的同条件性能比较。

### 为什么重要

资格验证的价值不只是“程序退出码为零”，而是把异构流程中的职责讲清楚：哪个设备做模型预测、哪个设备做后续渲染、时间测量覆盖哪一段。这样，ROCm 路径的可复现成果不会被扩大成“整条可视化链都已原生迁移”。

本帖附带的短片把职责直接写进画面。发布 MP4 有 **0** 条音轨，采用 silent-bilingual 形式，由中英文画面字幕完成叙事。 <!-- claim: VIDEO_AUDIO_STREAMS -->

### 边界

MI210/ROCm 的原生 trajectory renderer 在本次记录中是 **NOT_QUALIFIED**；MI210 的通过范围止于 prediction 与 PLY generation。 <!-- claim: MI210_RENDERER_STATUS --> 当前演示里的 RGB/depth trajectory rendering 在 A30/CUDA 上为 **PASS**。 <!-- claim: A30_RENDERER_STATUS -->

因此：

- 不把 cold、warm 与受并发负载影响的 A30 阶段时间包装成公平 benchmark；
- 不把 inference-stage timing 写成完整 CLI wall time；
- 不宣称 MI210 已完成完整原生 ROCm 可视化链；
- 不把单图 SHARP 输出描述为 BIM、激光扫描、RTK 或测绘级重建。

复现步骤、证据解释和失败边界见[技术详解](README-details.md)。

---

## English

### Overview

We ran a bounded qualification of Apple SHARP single-image 3D Gaussian Splatting prediction on AMD Instinct MI210 with ROCm. The MI210 completed prediction and PLY generation, and the checked mug output contains **1,179,648** splats. <!-- claim: MI210_MUG_SPLATS -->

The recorded inference stages were: **5.250 s** on A30/CUDA, where concurrent training load and an initial OOM make this unsuitable as an idle-card benchmark; <!-- claim: A30_INFERENCE_STAGE --> **110.407 s** for MI210/ROCm cold, including first-use AOTriton compilation; <!-- claim: MI210_COLD_INFERENCE_STAGE --> and **1.523 s** for MI210/ROCm warm, which is an inference-stage measurement rather than full CLI wall time. <!-- claim: MI210_WARM_INFERENCE_STAGE -->

These observations explain the deployment path. They are not a controlled A30-versus-MI210 performance comparison.

### Why it matters

Useful qualification means more than a zero exit code. In a heterogeneous path, it should state which device ran model prediction, which device ran downstream rendering, and exactly what a timer covered. That keeps a reproducible ROCm result from expanding into the unsupported claim that every visualization stage was ported natively.

The attached demo puts that attribution on screen. The release MP4 contains **0** audio streams and intentionally uses a silent-bilingual format, with visible English and Chinese captions carrying the narrative. <!-- claim: VIDEO_AUDIO_STREAMS -->

### Boundary

Native MI210/ROCm trajectory rendering was **NOT_QUALIFIED** in this record; the MI210 pass covers prediction and PLY generation. <!-- claim: MI210_RENDERER_STATUS --> RGB/depth trajectory rendering for the current demo was **PASS** on A30/CUDA. <!-- claim: A30_RENDERER_STATUS -->

Therefore, this post does not:

- turn cold, warm, and contention-affected A30 stage timings into a fair benchmark;
- present inference-stage timing as full CLI wall time;
- claim that MI210 completed the full native-ROCm visualization chain; or
- describe single-image SHARP output as BIM, laser scanning, RTK, or survey-grade reconstruction.

See the [deep dive](README-details.md) for reproduction, evidence interpretation, and failure boundaries.
