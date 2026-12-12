# ABot-Recon 在单张 MI300X 上达到 50 FPS（技术详解）
> ABot-Recon at 50 FPS on one MI300X — Deep Dive

**语言 / Language** [中文](#中文) · [English](#english)

→ 精简版 / Concise digest [README.md](README.md)

![ABot-Recon KITTI-02 全程吞吐里程碑](assets/images/abot-recon-kitti02-throughput.png)

## 中文

### 摘要

在同一张 AMD Instinct MI300X 上，ABot-Recon 的 KITTI-02 在线吞吐从原版 SDPA 的 **15.44 FPS** 走到约 50.39 FPS。<!-- claim: EARLY_FPS --> 最后一轮优化的可比基线是 **40.3662 / 40.3948 FPS**，两轮平均吞吐提高 **24.79%**。<!-- claim: FPS40_1, FPS40_2, FPS_GAIN --> 直接影响应用体验的是每帧到达后多久能在 CPU 上拿到位姿和局部点图，所以我们同时记录了全程吞吐、尾延迟和逐位结果。

### 问题与测试范围

车载 RGB 流可以用来在线估计局部三维几何和相机运动。ABot-Recon 预测当前相机坐标下的点图和相邻帧的相对位姿，再把这些估计沿时间串起来。固定局部上下文给推理提供了明确的缓存规模。 [ABot-Recon 论文](https://arxiv.org/abs/2608.27529)

本次使用 KITTI Odometry 02 左彩，按原始顺序处理全部 **4,661 帧**，输入 **504×280**、**12 帧窗口**，BF16 稠密 SDPA，单序列、关闭回环。<!-- claim: FRAME_COUNT, WIDTH, HEIGHT, WINDOW --> 逐帧同步位姿、局部 XYZ 和原始置信度到 CPU 后再进入下一帧。标准复测每轮启动独立进程，预热 **16 帧**后重置流状态。稳态取原始帧索引 **1000** 至 4660。首次图捕获纳入循环耗时，离线评分单独计算。<!-- claim: PREWARM, STEADY_FROM --> 15.44 FPS 是较早的工程里程碑，当时热身检查在单独进程完成。24.79% 的收益来自口径一致的 40 FPS 与 50 FPS 冻结版之间的比较。

环境为 MI300X `gfx942`、PyTorch `2.10.0+rocm7.0` 和 Triton `3.6.0`。<!-- claim: TORCH, TRITON --> 前后使用同一模型代码快照与检查点版本。 [模型代码](https://github.com/amap-cvlab/ABot-Recon) · [公开权重入口](https://huggingface.co/acvlab/ABot-Recon) · [KITTI Odometry](https://www.cvlibs.net/datasets/kitti/eval_odometry.php)

### 从 40 FPS 开始改了什么

1. **配对 HIP Graph**。固定形状的局部块与后续全局块在同一张图中回放，省去两者之间单独的发射和 hidden 暂存复制。全局注意力使用两组原布局 BF16 K/V 缓冲交替写入，承接原先的历史旋转 K 复用。在每帧输出汇合后，下一帧按同一流顺序推进。点图、置信度和相机 decoder 也使用同帧图回放。
2. **定长 LayerNorm 和残差归一化**。围绕发布模型使用的固定宽度专门化 Welford 归约。残差保留原 FP32 舍入，归一化直接生成 BF16 GEMM 输入。全局 Q/K 的归一化、BF16 舍入和 RoPE3D 在一个 HIP kernel 中完成，位值检查覆盖中间结果和最终 Q/K。
3. **保留精度的稠密注意力数据路径**。K/V 历史仍按稠密窗口更新。V 有供内核使用的私有 tile 布局。当前 K/V 直接读取 QKV 投影视图，两次临时连续化复制因此省掉。实测还使用以真实激活逐位核对过的 BF16 GEMM 和短序列 SDPA 配置。
4. **按整帧筛选改动**。固定尺寸的 V 分块候选在真实输入上暴露了一个软最大分母更新的舍入差异。显式 FMA 恢复了原来的一次舍入。通用的残差归一化融合曾在微基准逐位通过而使整帧变慢，定长实现和图内回放结合后才纳入最终路径。

### 端到端结果

| 完整 KITTI-02 复验 | 全程 FPS | 稳态 FPS | 全程 P95 |
| --- | ---: | ---: | ---: |
| 50 FPS 版第一轮 | **50.3954** | 50.7181 | **19.8893 ms** |
| 50 FPS 版第二轮 | **50.3881** | 50.7063 | **19.8876 ms** |

<!-- claim: FPS50_1, FPS50_2, STEADY_1, STEADY_2, P95_1, P95_2 -->

两轮各 **4,661 帧位姿**均与 40 FPS 冻结版逐位一致。<!-- claim: POSE_MATCH --> 另用 **48 帧**核对局部 XYZ、置信度和位姿，并审计 **666 次**满窗 SDPA 输出及 **846 个**层帧的 Q/K/V 与缓存。<!-- claim: DENSE_FRAMES, SDPA_AUDIT, CACHE_AUDIT --> 在本序列的全局 Umeyama Sim(3) 对齐和相邻帧口径下，ATE 为 **70.347619 m**，平移与旋转 RPE 为 **0.135894 m** 和 **0.119397°**。<!-- claim: ATE, RPE_TRANS, RPE_ROT -->

### 复现与适用范围

从公开模型仓库的固定源码快照 `1d78dc04f39dcf4d44cb2851619db540778af6c8` 出发，获取 `acvlab/ABot-Recon` 的检查点修订 `c69c26ca1853afc9c9212014459e729d7339ecdf` 与 KITTI-02 左彩图像。使用 `attention_backend="sdpa"`、`amp_dtype="bf16"`、`loop_closure=False` 建立基线。按帧号预处理并同步输出，以接受帧数除以完整循环墙钟时间计算吞吐，对逐帧计时取 P95。记录每帧位姿并与冻结对照按字节比较。 [公开模型用法](https://github.com/amap-cvlab/ABot-Recon) · [KITTI 数据与评估协议](https://www.cvlibs.net/datasets/kitti/eval_odometry.php)

50 FPS 考察的是上述冻结的 ROCm 路径，精确复刻它需要相同的 HIP/Triton 实现、图分组和内核配置。公开模型入口可用于搭建基线。位姿逐位结论覆盖 KITTI-02 全序列，稠密输出逐位结论覆盖 48 帧。跨 GPU 性能、KITTI 全套序列精度和部署可靠性各需要独立验证。

---

## English

### TL;DR

On one AMD Instinct MI300X, ABot-Recon reached about 50.39 FPS on KITTI-02, compared with **15.44 FPS** for our original SDPA run.<!-- claim: EARLY_FPS --> The controlled comparison for the final round starts at **40.3662 / 40.3948 FPS**, with a **24.79%** gain in mean full-run throughput.<!-- claim: FPS40_1, FPS40_2, FPS_GAIN --> We measured how soon the CPU receives each pose and local point map, then checked tail latency and output bits alongside throughput.

### Workload and measurement

ABot-Recon estimates local geometry and camera motion as RGB frames arrive. It predicts a point map in the current camera frame and an adjacent relative pose, then composes those estimates along the route. Its fixed local context gives inference a bounded history to manage. [ABot-Recon paper](https://arxiv.org/abs/2608.27529)

We processed all **4,661 frames** of KITTI Odometry 02 left RGB in order, at **504×280** with a **12-frame window**, BF16 dense SDPA, one sequence, and loop closure disabled.<!-- claim: FRAME_COUNT, WIDTH, HEIGHT, WINDOW --> Each iteration synchronized camera pose, local XYZ, and raw confidence to the CPU. For the controlled repeats, each process warmed up on **16 frames**, then reset streaming state. The steady segment starts at raw index **1000** and ends at 4660. Initial graph capture counts toward the loop time. Offline scoring runs separately.<!-- claim: PREWARM, STEADY_FROM --> The 15.44 FPS figure is an earlier milestone with its warm-up check in a separate process. The 24.79% figure compares the matched 40 FPS and 50 FPS freezes.

The software stack was PyTorch `2.10.0+rocm7.0` and Triton `3.6.0` on MI300X `gfx942`.<!-- claim: TORCH, TRITON --> The compared paths used the same model source snapshot and checkpoint revision. [Model code](https://github.com/amap-cvlab/ABot-Recon) · [Public checkpoint entry](https://huggingface.co/acvlab/ABot-Recon) · [KITTI Odometry](https://www.cvlibs.net/datasets/kitti/eval_odometry.php)

### The changes after 40 FPS

1. **Paired HIP Graphs.** A local decoder block and the following global block replay in one graph for the fixed shapes. This eliminates the separate launch and hidden-state staging copy between them. Global attention alternates two canonical BF16 K/V buffers and keeps the history of already rotated keys. The next frame proceeds in stream order after the current outputs join. The point, confidence, and camera decoders also use same-frame graph replay.
2. **Fixed-width LayerNorm and residual normalization.** We specialize the Welford reduction to the model width. The residual keeps its FP32 rounding while normalization writes BF16 directly for the GEMM. One HIP kernel handles global Q/K normalization, BF16 rounding, and RoPE3D. Bit checks cover intermediates and final Q/K values.
3. **Dense attention with a cheaper data path.** History follows the same dense-window update. V has a private tiled layout for the kernel. Reading the current K/V from views of the QKV projection avoids two temporary contiguous copies. We also use BF16 GEMM and short-context SDPA configurations tested bit for bit with real activations.
4. **Full-frame checks for each candidate.** A fixed-shape V-tiling candidate exposed a one-ULP difference in a softmax denominator update on real inputs. An explicit FMA restored the original rounding. A generic residual-normalization fusion matched the microbenchmark outputs but slowed the complete frame. The selected fixed-width implementation gained time inside graph replay.

### End-to-end results

| Full KITTI-02 replay | Full-run FPS | Steady FPS | Full-run P95 |
| --- | ---: | ---: | ---: |
| 50 FPS freeze, run 1 | **50.3954** | 50.7181 | **19.8893 ms** |
| 50 FPS freeze, run 2 | **50.3881** | 50.7063 | **19.8876 ms** |

<!-- claim: FPS50_1, FPS50_2, STEADY_1, STEADY_2, P95_1, P95_2 -->

All **4,661 poses** in each run matched the 40 FPS freeze bit for bit.<!-- claim: POSE_MATCH --> A separate **48-frame** check covered local XYZ, confidence, and pose bits, with **666** full-window SDPA output comparisons and **846** layer-frame Q/K/V and cache checks.<!-- claim: DENSE_FRAMES, SDPA_AUDIT, CACHE_AUDIT --> Under global Umeyama Sim(3) alignment and adjacent-frame RPE scoring on this sequence, ATE was **70.347619 m** and translational and rotational RPE were **0.135894 m** and **0.119397°**.<!-- claim: ATE, RPE_TRANS, RPE_ROT -->

### Reproduce and apply the result

Start with source snapshot `1d78dc04f39dcf4d44cb2851619db540778af6c8`, checkpoint revision `c69c26ca1853afc9c9212014459e729d7339ecdf` from `acvlab/ABot-Recon`, and the KITTI-02 left RGB sequence. Use `attention_backend="sdpa"`, `amp_dtype="bf16"`, and `loop_closure=False` to set up the baseline. Preprocess in frame order, synchronize outputs at each iteration, divide the number of accepted frames by loop wall time, and take P95 across the per-frame timings. Keep the pose arrays for bytewise comparison. [Public model usage](https://github.com/amap-cvlab/ABot-Recon) · [KITTI data and evaluation](https://www.cvlibs.net/datasets/kitti/eval_odometry.php)

Exact reproduction of the 50 FPS result requires the frozen ROCm implementation, graph grouping, and kernel configuration. The public model entry point provides the baseline. Pose parity covers the full KITTI-02 sequence, and dense-output parity covers the 48-frame audit. Cross-GPU performance, accuracy across the KITTI suite, and deployment reliability each require separate validation.
