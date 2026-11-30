# LingBot Map 2.0：MI210 上的可部署优化实践（技术详解）
> LingBot Map 2.0: Deployable Optimization on MI210 — Deep Dive

**语言 / Language:** [中文](#中文) · [English](#english)

→ 精简版 / Concise digest: [README.md](README.md)

![LingBot Map 2.0 MI210 optimization preview](assets/gifs/lingbot-mi210-optimization-demo-preview.gif)

## 中文

### TL;DR

我们把 LingBot Map 2.0 在单张 AMD Instinct MI210（`gfx90a`）上的关键路径，从通用 ROCm fallback 改造成显式、fail-closed 的 vLLM 路径。原始 vLLM ROCm 的 post-prefix 平均延迟为 **246.75 ms/frame，约 4.05 FPS**。<!-- claim: BASELINE_MS, BASELINE_FPS -->

在绑定源码、镜像、运行时、GPU 架构与两棵编译缓存后，重复的第二进程复测得到 pooled post-warm 中位数 **101.722 ms/frame，约 9.831 FPS**。<!-- claim: POOLED_MEDIAN_MS, POOLED_MEDIAN_FPS --> 但保留全部尖峰后的 pooled mean 是 **115.341 ms/frame，约 8.670 FPS**，其中有 **16 个 >200 ms spike**。<!-- claim: POOLED_MEAN_MS, POOLED_MEAN_FPS, POOLED_SPIKES --> 所以典型表现接近 10 FPS，而 P1–P5 部署稳定性结论是：**部署稳定 10 FPS：REJECTED**。<!-- claim: DEPLOYMENT_VERDICT -->

<video controls preload="metadata" poster="assets/gifs/lingbot-mi210-optimization-demo-preview.gif">
  <source src="assets/videos/lingbot-mi210-optimization-demo.mp4" type="video/mp4">
</video>

### 问题与范围

LingBot Map 2.0 的长上下文 paged attention 在 MI210 上落到了不适合该 exact-shape 工作负载的通用路径。目标不是做一张“哪张 GPU 更快”的榜单，而是在固定的单卡、单流、BF16 工作负载里，找到可审查、可回退、可部署的 ROCm 实现，同时保留 SLAM 的数值语义和逐帧事务语义。

这次工作的职责边界很重要：

- **MI210 / `gfx90a`** 是被资格验证的硬件与 ISA 目标；结论不自动外推到其他 AMD GPU。
- **vLLM backend** 在项目里负责 paged K/V cache、attention backend 选择以及 `write → run → commit` 的事务边界；这里不是把整套 SLAM 变成 LLM serving。
- **Triton** 实现项目自有的 ROCm partitioned-attention kernel 和 reducer；它只优化 attention，不代表完整流延迟。
- **`torch.compile`** 用于固定形状 DPT 与动态 tensor-only CameraBlock 等非 attention 区域；cache publication 和 Python 事务仍保持 eager。

### 方法：从 fallback 到显式 fast path

#### 1. 精确契约，而不是全局替换

fast path 只有在调用方显式请求 `attention_backend="vllm"`，且 Q/K/V、dtype、page、partition、层数与 causal 属性满足资格验证契约时才进入。其他合法输入回到 installed-vLLM fallback；CUDA 的 FlashInfer 路径与 ROCm 的其他 backend 保持隔离。这样做让不满足契约的输入 fail closed，而不是悄悄跑一个未经验证的 kernel。

#### 2. partition-v3 Triton attention

最终 kernel 把完整 partition 走 vector page lookup，把 tail 与 current K/V 做精确 scalar 处理，再由独立 reducer 用 FP32 softmax statistics 合并 partial output。current K/V 只在 tail 中融合一次，workspace 由 cache 预分配并复用。优化目标是减少 page-lookup 和空 partition 开销，但仍保留 SDPA 对照与有限值检查。

必须强调：isolated attention kernel 的 per-layer 时间不是端到端 FPS。SLAM 流里还有 Camera、DPT、主机提交、同步、缓存与输出发布；把 kernel microbenchmark 直接倒数成完整流 FPS 是本项目明确拒绝的结论。

#### 3. 非 attention 编译与事务语义

DPT 采用固定形状编译，CameraBlock 只编译完整 tensor path。`write()` 暂存当前帧 K/V，`run()` 读取 committed prefix 与 current K/V，只有 `commit()` 才发布 physical paged cache。中途失败不能改变逻辑 committed state，必须允许 rollback/retry。我们拒绝用更激进但造成输出漂移或 aliasing 风险的全局编译模式换取表面延迟。

#### 4. 绑定部署制品

动态 shape autotuner 产生的周期性停顿不是普通的 TorchDynamo recompile。部署因此同时冻结并验证源码快照、容器镜像、Inductor cache、Triton cache、运行时版本、backend 和 `gfx90a` 身份。wrapper 以非 root、只读 root、最小设备暴露运行，cache miss 直接失败；输出先进入私有 staging/quarantine，经 receipt、覆盖范围、数组键、shape、dtype、有限值与索引连续性检查后再原子发布。

### 结果：快了，但没有“稳定 10 FPS”

基线口径是 post-prefix mean，不包含把编译时间混入首轮 wall time 的比较：**246.75 ms/frame ≈ 4.05 FPS**。<!-- claim: BASELINE_MS, BASELINE_FPS --> 最可信的复测口径是多次独立第二进程的 pooled post-warm 数据：中位数 **101.722 ms/frame ≈ 9.831 FPS**。<!-- claim: POOLED_MEDIAN_MS, POOLED_MEDIAN_FPS -->

中位数描述典型帧，却不能吞掉尾部。保留尖峰后，mean 为 **115.341 ms/frame ≈ 8.670 FPS**，并记录到 **16 个 >200 ms spike**。<!-- claim: POOLED_MEAN_MS, POOLED_MEAN_FPS, POOLED_SPIKES --> 这就是为何本文可以说“典型约 10 FPS”，却必须同时写明 **deployment-stable 10 FPS: REJECTED**。<!-- claim: DEPLOYMENT_VERDICT -->

P1–P5 继续追踪 host/runtime jitter：CPU/NUMA pinning 没有改善总体结果；输入预加载只改善典型准备延迟；trace 显示尾部既有更长 GPU busy work，也有 GPU-idle/submission gap；单次与双次完整预热仍未通过 measured-stream gate。功能正确、输出有限且 commit 完整，不等于实时稳定性合格。

### 失败路线与我们保留的教训

- AITER CK 对这组 MI210 exact shape 没有匹配 kernel，因此不能只靠切换 backend。
- 把外部分页重排成更小的内部分页，比直接处理原分页更慢。
- 固定 Camera K/V buffer、完整 RoPE cache 与 synthetic in-process prewarm 没有稳定收益，或无法触发真实 runtime tuner。
- 全局/整帧的激进编译导致输出漂移，超过数值容差，因此即使更快也被否决。
- FlyDSL 原型通过 exact-shape correctness，但没有胜过 Triton partition-v3，未进入生产集成。
- 排除 spike 后的单次漂亮数字不能替代包含全部 post-warm 样本的重复复测。
- affinity、input preload 和更多 full prewarm 都没有消除剩余尾延迟，不能包装成部署闭环。

### 质量资格的严格边界

官方 KITTI odometry 只完成了 scene 04 的部分资格：**1/11 scenes**。<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES --> 该检查的 backend requested/resolved 都是 vLLM，但报告明确未完成。它不是 KITTI aggregate，更不是完整七数据集协议；本文因此不把单 scene 的 ATE/RPE/AUC 扩展成整体质量结论。

同理，这不是公平的跨运行时或跨 GPU benchmark。基线和优化结果来自同一项目的固定 MI210 路径，用于工程收口，而不是比较 MI210、A30、不同 backend 或不同缓存策略的普适优劣。

### 工程状态与复现

完整参考候选保留在公开 fork；原来过宽的 upstream PR 已关闭，替代为仍处于 open、尚未 merged 的线性拆分栈。入口如下：

- [LingBot Map 2.0 upstream](https://github.com/Robbyant/lingbot-map-v2)
- [完整参考 fork](https://github.com/alexhegit/lingbot-map-v2)
- [upstream generic runtime PR](https://github.com/Robbyant/lingbot-map-v2/pull/4)
- [MI210 specialization PR](https://github.com/alexhegit/lingbot-map-v2/pull/1)
- [benchmark runtime identity PR](https://github.com/alexhegit/lingbot-map-v2/pull/2)
- [fail-closed deployment PR](https://github.com/alexhegit/lingbot-map-v2/pull/3)

可审阅完整参考实现：

```bash
git clone https://github.com/alexhegit/lingbot-map-v2.git
cd lingbot-map-v2
git checkout fa60ef888225f6dce65fe977859ab3beae3edd7d
```

运行前必须按仓库部署文档重新验证容器镜像、ROCm/PyTorch/HIP 版本、单张 physical GPU、`gfx90a` 身份、源码与双 cache 哈希；任何一项变化都要重新 prime 并重跑实机 wrapper 验收。数据集许可与获取也以公开项目说明为准，不要把本文的数字当作无配置复现承诺。

### 限制与拒绝的结论

- **边界：** 单 MI210、单流、固定工作负载；不是跨运行时或跨 GPU 的公平 benchmark。
- **拒绝：** “LingBot Map 2.0 在 MI210 上部署稳定 10 FPS”。最终 verdict 是 **REJECTED**。<!-- claim: DEPLOYMENT_VERDICT -->
- **拒绝：** 用 isolated Triton attention kernel 延迟代表端到端 streaming FPS。
- **拒绝：** 把 KITTI scene 04 的 **1/11 scenes** 写成 KITTI aggregate 或完整七数据集协议。<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES -->
- **拒绝：** 把仍 open 的拆分 PR 栈写成 upstream 已合并支持。

---

## English

### TL;DR

We replaced LingBot Map 2.0's generic ROCm fallback on one AMD Instinct MI210 (`gfx90a`) with an explicit, fail-closed vLLM path. The original vLLM ROCm post-prefix mean was **246.75 ms/frame, or about 4.05 FPS**.<!-- claim: BASELINE_MS, BASELINE_FPS -->

With source, image, runtime, GPU architecture, and both compile-cache trees bound by a manifest, repeated second-process measurements produced a pooled post-warm median of **101.722 ms/frame, or about 9.831 FPS**.<!-- claim: POOLED_MEDIAN_MS, POOLED_MEDIAN_FPS --> The spike-inclusive pooled mean was **115.341 ms/frame, or about 8.670 FPS**, with **16 spikes over 200 ms** retained.<!-- claim: POOLED_MEAN_MS, POOLED_MEAN_FPS, POOLED_SPIKES --> Typical behavior approached 10 FPS, but the P1–P5 stability verdict was **deployment-stable 10 FPS: REJECTED**.<!-- claim: DEPLOYMENT_VERDICT -->

<video controls preload="metadata" poster="assets/gifs/lingbot-mi210-optimization-demo-preview.gif">
  <source src="assets/videos/lingbot-mi210-optimization-demo-en-titled.mp4" type="video/mp4">
</video>

[English subtitles](assets/videos/lingbot-mi210-optimization-demo-en-titled.srt)

### Problem and scope

LingBot Map 2.0's long-context paged attention fell through to a generic path that did not fit this exact-shape MI210 workload. The objective was not a “which GPU is faster” chart. It was a reviewable, fallback-safe ROCm implementation for a fixed single-GPU, single-stream BF16 workload, without changing SLAM numerical semantics or per-frame transaction semantics.

The responsibility boundaries matter:

- **MI210 / `gfx90a`** is the qualified hardware and ISA target; the result does not automatically extend to other AMD GPUs.
- The **vLLM backend** owns paged K/V cache use, backend selection, and the `write → run → commit` transaction boundary inside the project. This does not turn the whole SLAM pipeline into LLM serving.
- **Triton** implements the project-owned ROCm partitioned-attention kernel and reducer. It optimizes attention only and cannot stand in for full-stream latency.
- **`torch.compile`** covers non-attention regions such as fixed-shape DPT and the dynamic tensor-only CameraBlock; cache publication and Python transactions remain eager.

### Method: from fallback to explicit fast path

#### 1. An exact contract, not a global replacement

The fast path is entered only when the caller explicitly requests `attention_backend="vllm"` and Q/K/V, dtype, page, partition, layer, and causal properties match the qualification contract. Other valid inputs return to the installed-vLLM fallback; CUDA FlashInfer and other ROCm backends remain isolated. Inputs outside the contract fail closed instead of silently using an unqualified kernel.

#### 2. partition-v3 Triton attention

The final kernel uses vector page lookup for full partitions, exact scalar handling for the tail and current K/V, and a separate reducer that merges partial outputs with FP32 softmax statistics. Current K/V is fused exactly once in the tail, while cache-owned workspace is preallocated and reused. The optimization removes page-lookup and empty-partition overhead while preserving SDPA comparison and finite-output checks.

An isolated attention kernel's per-layer time is not end-to-end FPS. The stream still includes Camera, DPT, host submission, synchronization, cache work, and output publication. Inverting a kernel microbenchmark into full-stream FPS is explicitly rejected here.

#### 3. Non-attention compilation and transactions

DPT uses fixed-shape compilation; CameraBlock compiles only its complete tensor path. `write()` stages current-frame K/V, `run()` sees the committed prefix plus current K/V, and only `commit()` publishes the physical paged cache. A mid-operation failure must leave logical committed state unchanged and permit rollback/retry. More aggressive whole-frame compilation modes were rejected when they introduced output drift or aliasing risk.

#### 4. Bound deployment artifacts

Periodic dynamic-shape autotuner stalls were not ordinary TorchDynamo recompiles. The deployment therefore freezes and verifies the source snapshot, container image, Inductor cache, Triton cache, runtime versions, backend, and `gfx90a` identity together. The wrapper runs non-root with a read-only root and minimal device exposure; a cache miss fails closed. Output moves through private staging and quarantine, then receipt, coverage, array-key, shape, dtype, finiteness, and index-continuity checks before atomic publication.

### Results: faster, but not “stable 10 FPS”

The baseline is a post-prefix mean, not compile-inclusive first-run wall time: **246.75 ms/frame ≈ 4.05 FPS**.<!-- claim: BASELINE_MS, BASELINE_FPS --> The strongest repeatability record is pooled post-warm data from independent second processes: median **101.722 ms/frame ≈ 9.831 FPS**.<!-- claim: POOLED_MEDIAN_MS, POOLED_MEDIAN_FPS -->

The median describes a typical frame but cannot erase the tail. With every spike retained, the mean was **115.341 ms/frame ≈ 8.670 FPS**, and the pool contained **16 spikes over 200 ms**.<!-- claim: POOLED_MEAN_MS, POOLED_MEAN_FPS, POOLED_SPIKES --> That supports “typical behavior near 10 FPS,” while still requiring **deployment-stable 10 FPS: REJECTED**.<!-- claim: DEPLOYMENT_VERDICT -->

P1–P5 then investigated host/runtime jitter. CPU/NUMA pinning did not improve the aggregate result; input preload improved typical preparation latency only; tracing found both longer GPU busy work and GPU-idle/submission gaps in the tail; and neither single nor double full prewarm passed the measured-stream gate. Functional correctness, finite output, and complete commits do not imply real-time stability.

### Failed routes and retained lessons

- AITER CK had no matching kernel for this MI210 exact shape, so a backend toggle was insufficient.
- Repacking the external paging layout into smaller internal pages was slower than operating on it directly.
- Fixed Camera K/V buffers, a full RoPE cache, and synthetic in-process prewarm either lacked stable benefit or failed to trigger the real runtime tuner.
- Aggressive whole-frame compilation changed outputs beyond tolerance, so latency could not justify it.
- The FlyDSL prototype passed exact-shape correctness but did not beat Triton partition-v3 and was not integrated.
- A spike-filtered, attractive single-run number cannot replace repeated measurements containing all post-warm samples.
- Affinity, input preload, and additional full prewarm did not remove the remaining tail and cannot close deployment qualification.

### Strict quality boundary

Official KITTI odometry qualification covered only scene 04: **1/11 scenes**.<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES --> The requested and resolved backend was vLLM, but the report is explicitly incomplete. This is not a KITTI aggregate and not the full seven-dataset protocol, so this article does not generalize the single-scene ATE/RPE/AUC record into an overall quality claim.

This is also not a fair cross-runtime or cross-GPU benchmark. Baseline and optimized measurements belong to one fixed MI210 project path and support engineering closure, not a general ranking among MI210, A30, backends, or cache strategies.

### Engineering status and reproduction

The complete reference candidate remains in a public fork. The original wide upstream PR was closed and replaced by a linear split stack that remains open and unmerged:

- [LingBot Map 2.0 upstream](https://github.com/Robbyant/lingbot-map-v2)
- [Complete reference fork](https://github.com/alexhegit/lingbot-map-v2)
- [Upstream generic runtime PR](https://github.com/Robbyant/lingbot-map-v2/pull/4)
- [MI210 specialization PR](https://github.com/alexhegit/lingbot-map-v2/pull/1)
- [Benchmark runtime identity PR](https://github.com/alexhegit/lingbot-map-v2/pull/2)
- [Fail-closed deployment PR](https://github.com/alexhegit/lingbot-map-v2/pull/3)

To inspect the complete reference implementation:

```bash
git clone https://github.com/alexhegit/lingbot-map-v2.git
cd lingbot-map-v2
git checkout fa60ef888225f6dce65fe977859ab3beae3edd7d
```

Before running it, follow the repository deployment documentation to revalidate the container image, ROCm/PyTorch/HIP versions, one physical GPU, `gfx90a` identity, source hash, and both cache hashes. Any change requires re-priming and a new physical-wrapper acceptance run. Dataset licensing and acquisition follow the public project instructions; the numbers here are not a configuration-free reproduction promise.

### Limitations and rejected claims

- **Boundary:** one MI210, one stream, and a fixed workload; not a fair cross-runtime or cross-GPU benchmark.
- **Rejected:** “LingBot Map 2.0 sustains deployment-stable 10 FPS on MI210.” The final verdict is **REJECTED**.<!-- claim: DEPLOYMENT_VERDICT -->
- **Rejected:** isolated Triton attention latency represents end-to-end streaming FPS.
- **Rejected:** KITTI scene 04's **1/11 scenes** establishes aggregate KITTI quality or the full seven-dataset protocol.<!-- claim: QUALITY_EVALUATED_SCENES, QUALITY_EXPECTED_SCENES -->
- **Rejected:** the still-open split PR stack is already merged upstream.
