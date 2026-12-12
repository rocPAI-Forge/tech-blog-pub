# LingBot-Map v2 在单张 MI300X 上从约 25 FPS 到约 48 FPS
> LingBot-Map v2 on one MI300X, from about 25 to about 48 FPS

**语言 / Language** [中文](#中文) · [English](#english)

→ [技术详解版 / Technical deep-dive](README-details.md)

---

## 中文

### 单卡流式重建的两个里程碑

我们让 LingBot-Map v2 在单张 AMD Instinct MI300X 上从早期约 25 FPS 提升到约 48 FPS。最终测试使用 **512 × 288 RGB** 输入和 **64 帧**注意力窗口。早期数据包含热身后全部帧与尖峰，最终数据统计满窗口段。

| 阶段与计时起点 | 场景 | FPS |
| --- | --- | ---: |
| 早期，原始帧 16 起 | Courthouse | **25.00** <!-- claim: EARLY_COURT --> |
| 早期，原始帧 16 起 | University | **24.79** <!-- claim: EARLY_UNI --> |
| 源码复验，满窗口原始帧 80 起 | Courthouse | **48.222 / 48.466** <!-- claim: LATE_COURT_1, LATE_COURT_2 --> |
| 源码复验，满窗口原始帧 80 起 | University | **48.415 / 48.421** <!-- claim: LATE_UNI_1, LATE_UNI_2 --> |
| 源码复验，满窗口原始帧 80 起 | Bund | **47.571 / 47.465** <!-- claim: LATE_BUND_1, LATE_BUND_2 --> |

最终六轮的满窗口 P95 帧时为 **20.883–21.430 ms**。<!-- claim: LATE_P95_MIN, LATE_P95_MAX --> [固定提交验证](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### 哪些改动生效

- BF16 Triton 分页 attention 直接读取页表中的 K/V，省去显式拼接。
- 把 wave priority 提示限定在 QK→PV 转场和 PV 阶段。
- 用 HIP Graph 重放主路径，并在独立流提前执行下一帧 encoder。
- 用 FP32 Triton 投影稳定并行相机分支，在空缓存源码重建时复查深度和位姿。

### 怎样检查结果

一次空 Triton、空 Inductor 缓存重建后，Courthouse、University 和 Bund 各完成两轮全长复验。Courthouse 和 University 相对已接受冻结版的最大相对深度差为 **0.2807%**。<!-- claim: DIFF_DEPTH --> 两轮 Bund 的相机外参、内参与编码位姿逐位一致。<!-- claim: BUND_CAMERA_BITS --> 轮间最大相对深度差为 **0.2134%**。<!-- claim: BUND_DEPTH --> 这两组对照分别衡量与冻结版的一致性和重复性。 [验证记录](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

实现作为可选 MI300X streaming profile 提交上游审阅。 [固定源码](https://github.com/alexhegit/lingbot-map-v2/tree/3234d491106af0cd3a2add7aa0d04a95e83de754) · [复现步骤](https://github.com/alexhegit/lingbot-map-v2/blob/upstream-mi300x-source-profile/experiments/mi300x_priority/README.md) · [上游 PR #9](https://github.com/Robbyant/lingbot-map-v2/pull/9)

---

## English

### Two single-GPU streaming milestones

We took LingBot-Map v2 from about 25 FPS in an early test to about 48 FPS on one AMD Instinct MI300X. The final test used **512 × 288 RGB** inputs and a **64-frame** attention window. The earlier measurement includes every post-warmup frame and its spikes. The final measurement uses the full-window segment.

| Milestone and timing start | Sequence | FPS |
| --- | --- | ---: |
| Earlier, raw frame 16 onward | Courthouse | **25.00** <!-- claim: EARLY_COURT --> |
| Earlier, raw frame 16 onward | University | **24.79** <!-- claim: EARLY_UNI --> |
| Source validation, full window from raw frame 80 | Courthouse | **48.222 / 48.466** <!-- claim: LATE_COURT_1, LATE_COURT_2 --> |
| Source validation, full window from raw frame 80 | University | **48.415 / 48.421** <!-- claim: LATE_UNI_1, LATE_UNI_2 --> |
| Source validation, full window from raw frame 80 | Bund | **47.571 / 47.465** <!-- claim: LATE_BUND_1, LATE_BUND_2 --> |

Full-window P95 frame time across the six final runs was **20.883–21.430 ms**. <!-- claim: LATE_P95_MIN, LATE_P95_MAX --> [Pinned validation](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

### What changed

- BF16 Triton paged attention reads K/V through the page table, removing explicit concatenation.
- A wave-priority hint is scoped to the QK-to-PV transition and PV stage.
- HIP Graph replay runs the main path while a separate stream starts the next frame's encoder.
- FP32 Triton projections stabilize the parallel camera branch, with depth and pose checked after a source rebuild from empty caches.

### How we checked the result

After one source rebuild starting with empty Triton and Inductor caches, Courthouse, University, and Bund each ran twice at full length. The largest relative depth difference versus the accepted freeze was **0.2807%** for Courthouse and University. <!-- claim: DIFF_DEPTH --> Bund's extrinsics, intrinsics, and encoded poses matched bit for bit across its own two runs. <!-- claim: BUND_CAMERA_BITS --> Its largest repeat-to-repeat relative depth difference was **0.2134%**. <!-- claim: BUND_DEPTH --> These checks measure agreement with the accepted freeze and repeatability respectively. [Validation record](https://raw.githubusercontent.com/alexhegit/lingbot-map-v2/3234d491106af0cd3a2add7aa0d04a95e83de754/experiments/mi300x_priority/VALIDATION.md)

The implementation is proposed as an opt-in MI300X streaming profile. [Pinned source](https://github.com/alexhegit/lingbot-map-v2/tree/3234d491106af0cd3a2add7aa0d04a95e83de754) · [Reproduction instructions](https://github.com/alexhegit/lingbot-map-v2/blob/upstream-mi300x-source-profile/experiments/mi300x_priority/README.md) · [Upstream PR #9](https://github.com/Robbyant/lingbot-map-v2/pull/9)
