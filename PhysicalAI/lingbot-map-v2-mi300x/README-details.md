# LingBot-Map v2 在单张 MI300X 上从约 25 FPS 到约 48 FPS · 技术详解
> LingBot-Map v2 on one MI300X, from about 25 to about 48 FPS · Technical deep-dive

**语言 / Language** [中文](#中文) · [English](#english)

→ [精简版 / Concise digest](README.md)

---

## 中文

### 概要

LingBot-Map v2 在持续接收图像时同时估计相机位姿和更新场景。我们在单张 AMD Instinct MI300X 上优化这条流式路径。早期实现约为 25 FPS，最终源码方案达到约 48 FPS，并在三段完整序列上各验证两轮。输入固定为 **512 × 288 RGB**，注意力窗口为 **64 帧**。

### 测量结果和口径

| 阶段与计时起点 | 场景 | FPS |
| --- | --- | ---: |
| 早期，原始帧 16 起 | Courthouse | **25.00** <!-- claim: EARLY_COURT --> |
| 早期，原始帧 16 起 | University | **24.79** <!-- claim: EARLY_UNI --> |
| 源码复验，满窗口原始帧 80 起 | Courthouse | **48.222 / 48.466** <!-- claim: LATE_COURT_1, LATE_COURT_2 --> |
| 源码复验，满窗口原始帧 80 起 | University | **48.415 / 48.421** <!-- claim: LATE_UNI_1, LATE_UNI_2 --> |
| 源码复验，满窗口原始帧 80 起 | Bund | **47.571 / 47.465** <!-- claim: LATE_BUND_1, LATE_BUND_2 --> |

早期测试用同步墙钟记录帧准备、推理和 CPU 预测输出，保留热身后出现的尖峰。最终测试在满窗口段统计性能。两阶段采用不同的计时起点，以上数字记录各自的工程里程碑。最终六轮的满窗口 P95 帧时为 **20.883–21.430 ms**。<!-- claim: LATE_P95_MIN, LATE_P95_MAX --> [固定提交的验证记录](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### 从分页内核到整帧调度

1. **直接读取分页历史。** 在 gfx942 的可选 BF16 Triton 路径中，通过页表按头读取 K/V，省去 gather 后再交给 SDPA 的显式拼接。逐 tile 的掩码、softmax 顺序与 BF16 舍入沿用原实现。提交边界保留历史页、当前帧、尾页与 KV 回滚的语义。
2. **在 PV 阶段调度 wave。** 用 rocprof ATT 和反汇编追踪 QK、softmax、PV 的等待。将 wave priority 提示限制到 QK→PV 转场和 PV 阶段，最后一条 PV MFMA 后恢复。评价每个候选时看整段 attention 和整帧墙钟。一处等待缩短后，下一条 MFMA 和页内切 tile 仍可能承担同一段依赖。
3. **让 encoder 与当前帧重叠。** 复用 HIP Graph，将下一帧 encoder 放到独立 GPU 流，用事件对齐主图对特征的读取。搬流后曾出现逐层差异。恢复 encoder 原始输入 stride 和 BF16 舍入后，再按满窗口帧时验证重叠是否有效。
4. **稳定并行相机分支。** 双空缓存重建暴露了偶发的位姿和深度离群。固定相机输入、帧号和历史 KV 后，University 的第一处偏差出现在 pose modulation 的线性投影，Bund 的第一处偏差出现在 pose MLP 的输入投影。我们把这些及同一路径上的相关 conditioning 和 pose 投影改用 FP32 Triton GEMV，保留相机分支和主图的并行。BF16 指 encoder、backbone 和分页 attention，FP32 指此处锁定的投影算术。 [逐算子定位与修复记录](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### 数值验证

此次源码重建从空 Triton 和 Inductor 缓存开始。各场景的重复运行沿用本次重建的缓存，六轮都核对了运行时加载的 gfx942 代码对象，输出均有限。Courthouse 和 University 完整输出与已接受的下游冻结版对照，最大相对深度差为 **0.2807%**，<!-- claim: DIFF_DEPTH --> 历史离群位置的最大差为 **0.0258%**，<!-- claim: OUTLIER_DEPTH --> 相机到世界矩阵最大绝对差为 **9.54e-7**。<!-- claim: POSE_DIFF -->

Bund 的两轮都提交完整序列。对这两轮直接比较，相机到世界矩阵、编码位姿和内参逐位一致。<!-- claim: BUND_CAMERA_BITS --> 最大相对深度差为 **0.2134%**。<!-- claim: BUND_DEPTH --> Courthouse 和 University 的数字衡量与冻结版的一致性，Bund 的数字衡量重复性。 [完整验证表](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### 复现

检出下方固定源码，按公开说明准备已校验 SHA-256 的 checkpoint、序列归档与 ROCm 工具链。验收环境为 PyTorch `2.10.0+rocm7.0`、构建时 HIP `7.0.51831` 和 ROCm Triton `3.6.0`。把资源按说明放进 `mi300x-inputs`，并使用尚不存在的结果目录。

```bash
python experiments/mi300x_priority/run.py \
  --output ./mi300x-validation \
  --checkpoint-dir ./mi300x-inputs/model \
  --input-root ./mi300x-inputs \
  --capture-all
```

脚本先建立双空缓存并用 Courthouse 前缀编译 priority 特化，再运行 Courthouse 和 University 的完整复验和输出捕获。Bund 按说明沿用本次重建的缓存与代码对象清单。源码方案以可选 MI300X streaming profile 提交上游审阅。 [固定源码](https://github.com/alexhegit/lingbot-map-v2/tree/3234d491106af0cd3a2add7aa0d04a95e83de754) · [复现步骤](https://github.com/alexhegit/lingbot-map-v2/blob/upstream-mi300x-source-profile/experiments/mi300x_priority/README.md) · [上游 PR #9](https://github.com/Robbyant/lingbot-map-v2/pull/9)

---

## English

### Overview

LingBot-Map v2 estimates camera poses and updates a scene as images arrive. We optimized this streaming path on a single AMD Instinct MI300X. An earlier implementation ran at about 25 FPS. The final source profile ran at about 48 FPS, with two complete replays of each of three sequences. The workload used **512 × 288 RGB** inputs and a **64-frame** attention window.

### Measurements and timing

| Milestone and timing start | Sequence | FPS |
| --- | --- | ---: |
| Earlier, raw frame 16 onward | Courthouse | **25.00** <!-- claim: EARLY_COURT --> |
| Earlier, raw frame 16 onward | University | **24.79** <!-- claim: EARLY_UNI --> |
| Source validation, full window from raw frame 80 | Courthouse | **48.222 / 48.466** <!-- claim: LATE_COURT_1, LATE_COURT_2 --> |
| Source validation, full window from raw frame 80 | University | **48.415 / 48.421** <!-- claim: LATE_UNI_1, LATE_UNI_2 --> |
| Source validation, full window from raw frame 80 | Bund | **47.571 / 47.465** <!-- claim: LATE_BUND_1, LATE_BUND_2 --> |

The earlier synchronized wall-clock measurement included frame preparation, inference, and delivery of predictions to the CPU. Post-warmup spikes were retained. The final runs measure the full-window segment. The start indices differ, so the figures describe two engineering milestones. Full-window P95 frame time in the six final runs ranged from **20.883 to 21.430 ms**. <!-- claim: LATE_P95_MIN, LATE_P95_MAX --> [Pinned validation](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### From paged attention to frame scheduling

1. **Read paged history directly.** The opt-in gfx942 BF16 Triton path reads K/V by head through the page table, removing the explicit concatenation before gather-plus-SDPA. Per-tile masking, softmax order, and BF16 rounding follow the existing path. The commit boundary retains the semantics of history, the current frame, the tail page, and KV rollback.
2. **Schedule waves during PV.** We tracked QK, softmax, and PV stalls with rocprof ATT and disassembly. The wave-priority hint is scoped to the QK-to-PV transition and PV stage and is restored after the final PV MFMA. We evaluated whole-attention and frame wall time because a shorter wait can reappear at a later MFMA or inside the next tile.
3. **Overlap the encoder with the current frame.** HIP Graph replay reuses the main GPU schedule. A separate stream starts the next frame's encoder and uses events to make its features ready for the main graph. Moving the encoder to another stream initially produced layer-level differences. Restoring the original input stride and BF16 rounding preceded the full-window timing comparison.
4. **Stabilize the parallel camera branch.** Empty-cache rebuilds exposed occasional pose and depth outliers. With camera input, frame index, and historical KV held fixed, the first University divergence appeared in pose modulation. The first Bund divergence appeared in the pose MLP input projection. The profile now uses FP32 Triton GEMV for these and related conditioning and pose projections while retaining parallel camera execution. BF16 covers the encoder, backbone, and paged attention. FP32 here describes those specific projections. [Operator-level diagnosis and validation](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### Numerical validation

Triton and Inductor caches started empty for the source rebuild. The repeats reused those rebuilt caches. All six runs checked the loaded gfx942 code object and produced finite outputs. In the full Courthouse and University comparison against the accepted downstream freeze, the largest relative depth difference was **0.2807%**, <!-- claim: DIFF_DEPTH --> the largest difference at a prior outlier position was **0.0258%**, <!-- claim: OUTLIER_DEPTH --> and the maximum absolute camera-to-world matrix difference was **9.54e-7**. <!-- claim: POSE_DIFF -->

Both Bund repeats committed the entire sequence. Camera-to-world matrices, encoded poses, and intrinsics matched bit for bit across the two runs. <!-- claim: BUND_CAMERA_BITS --> The maximum relative depth difference was **0.2134%**. <!-- claim: BUND_DEPTH --> The Courthouse and University results measure agreement with the freeze. The Bund results measure repeatability. [Complete validation table](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### Reproduce

Check out the pinned source below and follow the public instructions for the SHA-256-verified checkpoint and frame archives and the ROCm toolchain. The validation environment used PyTorch `2.10.0+rocm7.0`, build-time HIP `7.0.51831`, and ROCm Triton `3.6.0`. Place the inputs under `mi300x-inputs` as described and select a new output directory.

```bash
python experiments/mi300x_priority/run.py \
  --output ./mi300x-validation \
  --checkpoint-dir ./mi300x-inputs/model \
  --input-root ./mi300x-inputs \
  --capture-all
```

The runner creates two empty caches and compiles the priority specialization using the Courthouse prefix, then captures the complete Courthouse and University replays. Follow the Bund instructions to reuse that rebuild's caches and code-object manifest. The source profile is proposed as an opt-in MI300X streaming path. [Pinned source](https://github.com/alexhegit/lingbot-map-v2/tree/3234d491106af0cd3a2add7aa0d04a95e83de754) · [Reproduction instructions](https://github.com/alexhegit/lingbot-map-v2/blob/upstream-mi300x-source-profile/experiments/mi300x_priority/README.md) · [Upstream PR #9](https://github.com/Robbyant/lingbot-map-v2/pull/9)
