# SHARP 单图 3DGS：在 MI210/ROCm 上完成预测资格验证（技术详解）
> SHARP Single-Image 3DGS: Qualifying Prediction on MI210/ROCm — Deep Dive

**语言 / Language:** [中文](#中文) · [English](#english)

→ 精简版 / Concise digest: [README.md](README.md)

![SHARP 在 MI210/ROCm 与 A30/CUDA 上的分阶段部署演示](assets/gifs/sharp-rocm-deployment-demo-preview.gif)

- [完整 MP4 / Full MP4](assets/videos/sharp-rocm-deployment-demo-bilingual.mp4)
- [双语字幕 / Bilingual subtitles (SRT)](assets/code/sharp-rocm-deployment-demo-bilingual.srt)

---

## 中文

### TL;DR

这次实践验证的是一条清楚但有限的路径：Apple SHARP 的单图 3D Gaussian Splatting（3DGS）预测与 PLY 生成可以在 AMD Instinct MI210 / ROCm 上完成。MI210 负责预测，当前演示所用的 RGB/depth 轨迹渲染则由 NVIDIA A30 / CUDA 完成。这里记录的是功能资格与阶段观测，不是同条件性能对比，也不把 inference stage 当作完整 CLI wall time。

### 问题与范围

SHARP 从单张 RGB 图像预测可渲染的 3D Gaussian 表示。我们的目标不是改写模型，也不是证明某个平台更快，而是回答三个工程问题：

1. SHARP 的预测路径能否在 MI210/ROCm 上跑通并写出结构有效的 PLY？
2. 首次运行与缓存就绪后的 inference stage 有什么现象？
3. 当现有轨迹渲染器仍依赖 CUDA 时，如何准确标注 MI210 与 A30 各自承担的阶段？

资格验证固定在 SHARP commit `aed6527499ef91cba3b54c18d49a870f25947190`。 <!-- claim: TESTED_COMMIT -->

### 方法与证据

我们保留 CUDA 与 ROCm 两套隔离环境，对相同类型的单图预测入口做功能检查，并验证生成的 PLY 可读取、属性数量符合记录且浮点字段为有限值。计时只引用程序报告的 **inference stage**；它不等同于进程启动、加载、写盘和后处理都包含在内的完整命令耗时。

| 路径 | 本次记录的 inference stage | 解释边界 |
| --- | ---: | --- |
| A30 / CUDA | **5.250 s** | 卡上有并发训练负载，且首次尝试遇到 OOM；仅作功能通过记录，不是空闲卡 benchmark。 | <!-- claim: A30_INFERENCE_STAGE -->
| MI210 / ROCm cold | **110.407 s** | 包含首次 AOTriton 编译。 | <!-- claim: MI210_COLD_INFERENCE_STAGE -->
| MI210 / ROCm warm | **1.523 s** | 只表示 warm inference stage，不是完整 CLI wall time。 | <!-- claim: MI210_WARM_INFERENCE_STAGE -->

这三项数字来自不同状态与不同负载条件，不能排列成公平的 A30–MI210 性能榜。尤其是 cold 与 warm 的差异包含首次编译效应；A30 记录还受到并发负载影响。

### 结果与诊断

MI210 预测路径成功生成了演示 PLY。检查的 MI210 杯子输出含 **1,179,648** 个 splats；这个计数说明输出结构符合本次记录，不代表几何精度或视觉质量。 <!-- claim: MI210_MUG_SPLATS -->

硬件职责必须分开描述：

- MI210/ROCm 原生 trajectory renderer 在本次资格中的状态为 **NOT_QUALIFIED**；MI210 完成的是 prediction 与 PLY generation。 <!-- claim: MI210_RENDERER_STATUS -->
- 当前演示的 RGB/depth trajectory rendering 在 A30/CUDA 上为 **PASS**，因此视频中的轨迹画面应归因于 A30/CUDA。 <!-- claim: A30_RENDERER_STATUS -->

最终演示采用画面内中英双语说明。发布 MP4 含 **0** 条音轨：这是刻意选择的 silent-bilingual 版本，不是缺失音频；此前带英文解说的候选因重复噪音被拒绝。 <!-- claim: VIDEO_AUDIO_STREAMS -->

这也解释了为什么“MI210 上跑通 SHARP”需要限定词：单图预测与 PLY 生成已经通过，但当前 RGB/depth 轨迹渲染没有被证明可在 MI210 上原生运行。

### 复现 / Reproduce

从公开上游取回本次固定版本：

```bash
git clone https://github.com/apple-aiml-research/ml-sharp.git
cd ml-sharp
git checkout aed6527499ef91cba3b54c18d49a870f25947190
```

随后按 [SHARP 上游 README](https://github.com/apple-aiml-research/ml-sharp) 获取官方 checkpoint、准备输入并运行预测。复现时应分别记录：设备与 runtime、cold/warm 状态、程序报告的 inference stage、完整命令 wall time，以及 PLY 检查结果。不要把上表数字当成新机器的期望基线；ROCm 依赖组合、首次编译缓存和 GPU 负载都会改变观测。

本帖没有分发 checkpoint 或 PLY；只发布经过声明与哈希核验的演示 MP4、预览 GIF 和双语 SRT。

### 限制与拒绝的结论

- **没有证明完整原生 ROCm 可视化链。** MI210 完成 prediction/PLY；当前 RGB/depth trajectory rendering 使用 A30/CUDA。
- **没有建立公平 benchmark。** A30 有并发负载，MI210 cold 包含首次编译，三项只用于描述各自记录的 inference stage。
- **没有把 inference stage 当作完整 CLI wall time。** 本文刻意不以完整命令耗时作为性能结论。
- **没有证明测绘级精度。** 单图 SHARP 输出不是 BIM、激光扫描、RTK 或 survey-grade reconstruction；演示仍保留边缘软化与背景不确定性。
- 媒体哈希只能证明发布文件与已批准文件逐字节一致，不能替代许可、可访问性或视觉质量审查。

---

## English

### TL;DR

This practice qualifies a deliberately narrow path: Apple SHARP single-image 3D Gaussian Splatting (3DGS) prediction and PLY generation completed on AMD Instinct MI210 with ROCm. The MI210 performed prediction, while NVIDIA A30/CUDA produced the RGB/depth trajectory rendering used in the current demo. These are functional qualification records and stage observations—not a controlled benchmark, and not full CLI wall-time measurements.

### Problem and scope

SHARP predicts a renderable 3D Gaussian representation from one RGB image. The goal was not to modify the model or prove that one platform is faster. We asked three engineering questions:

1. Can the prediction path run on MI210/ROCm and write a structurally valid PLY?
2. What happens to the inference stage on first use versus a warm run?
3. How should hardware responsibility be reported when the current trajectory renderer still depends on CUDA?

The qualification was fixed at SHARP commit `aed6527499ef91cba3b54c18d49a870f25947190`. <!-- claim: TESTED_COMMIT -->

### Method and evidence

We kept CUDA and ROCm environments isolated, exercised the same kind of single-image prediction entry point, and checked that the generated PLY files were readable, had the recorded property structure, and contained finite floating-point fields. The timing below is the program-reported **inference stage** only. It is distinct from complete command time, which also includes startup, loading, file output, and post-processing.

| Path | Recorded inference stage | Interpretation boundary |
| --- | ---: | --- |
| A30 / CUDA | **5.250 s** | The card had concurrent training load and an initial OOM; this records a functional pass, not an idle-card benchmark. | <!-- claim: A30_INFERENCE_STAGE -->
| MI210 / ROCm cold | **110.407 s** | Includes first-use AOTriton compilation. | <!-- claim: MI210_COLD_INFERENCE_STAGE -->
| MI210 / ROCm warm | **1.523 s** | A warm inference stage, not full CLI wall time. | <!-- claim: MI210_WARM_INFERENCE_STAGE -->

The three values come from different runtime states and load conditions, so they do not form a fair A30-versus-MI210 ranking. In particular, cold versus warm includes the first-compilation effect, while the A30 observation was affected by contention.

### Results and diagnostics

The MI210 prediction path wrote the demonstration PLY successfully. The checked MI210 mug output contains **1,179,648** splats. That count establishes the recorded output structure; it does not establish geometric accuracy or visual quality. <!-- claim: MI210_MUG_SPLATS -->

Hardware responsibility remains explicit:

- Native MI210/ROCm trajectory rendering was **NOT_QUALIFIED** in this qualification; the MI210 performed prediction and PLY generation. <!-- claim: MI210_RENDERER_STATUS -->
- RGB/depth trajectory rendering for the current demo was **PASS** on A30/CUDA, so the trajectory frames are attributed to A30/CUDA. <!-- claim: A30_RENDERER_STATUS -->

The accepted demo tells the story with visible Chinese and English captions. Its MP4 has **0** audio streams: this is an intentional silent-bilingual release, not missing audio. An earlier English-narrated candidate was rejected after repeated noise was reported. <!-- claim: VIDEO_AUDIO_STREAMS -->

That split is the key qualification boundary. “SHARP runs on MI210” is accurate here only for single-image prediction and PLY generation; native MI210 execution of the current RGB/depth trajectory renderer was not established.

### Reproduce

Fetch the exact public upstream revision used for this qualification:

```bash
git clone https://github.com/apple-aiml-research/ml-sharp.git
cd ml-sharp
git checkout aed6527499ef91cba3b54c18d49a870f25947190
```

Then follow the [upstream SHARP README](https://github.com/apple-aiml-research/ml-sharp) to obtain the official checkpoint, prepare an input, and run prediction. A useful reproduction record should separate device/runtime, cold or warm state, program-reported inference-stage timing, complete command wall time, and PLY validation. Do not treat the table as an expected baseline for another system: ROCm dependency combinations, first-use compilation caches, and GPU load can all change the observation.

This post does not distribute the checkpoint or PLY files. It publishes only the declared, hash-verified MP4, preview GIF, and bilingual SRT.

### Limitations and rejected claims

- **This does not establish a complete native-ROCm visualization chain.** MI210 handled prediction/PLY; A30/CUDA handled the current RGB/depth trajectory rendering.
- **This is not a fair benchmark.** The A30 had concurrent load, MI210 cold included first-use compilation, and the three values describe only their recorded inference stages.
- **Inference-stage timing is not full CLI wall time.** This article deliberately does not turn complete command duration into a performance claim.
- **This does not establish survey-grade accuracy.** Single-image SHARP output is not BIM, laser scanning, RTK, or survey-grade reconstruction; edge softness and background uncertainty remain visible.
- Matching hashes prove byte identity with approved media, not licensing, accessibility, or visual quality.
