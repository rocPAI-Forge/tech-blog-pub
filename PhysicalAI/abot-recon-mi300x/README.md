# ABot-Recon 在单张 MI300X 上达到 50 FPS
> ABot-Recon at 50 FPS on one MI300X

**语言 / Language** [中文](#中文) · [English](#english)

→ 技术详解版 / Deep dive [README-details.md](README-details.md)

![ABot-Recon KITTI-02 全程吞吐里程碑](assets/images/abot-recon-kitti02-throughput.png)

---

## 中文

### 从车载 RGB 到局部地图

车辆行进时，ABot-Recon 根据连续 RGB 帧估计当前视野的三维点图和相机运动。对在线应用来说，重要的是每帧输出何时能交给下游。我们在单张 AMD Instinct MI300X 上跑同一条 KITTI-02 序列，从原版 SDPA 的 **15.44 FPS** 推进到约 50.39 FPS。<!-- claim: EARLY_FPS --> 最后一轮的对照基线为 **40.3662 / 40.3948 FPS**，平均全程吞吐提升 **24.79%**。<!-- claim: FPS40_1, FPS40_2, FPS_GAIN -->

### 三处改动

- **把局部与全局块放进配对 HIP Graph**，减少图发射和块间 hidden 暂存。历史旋转 K 继续复用，稠密 K/V 在两组固定地址之间轮转。
- **融合归一化**。定长 HIP LayerNorm 直接输出 BF16。全局 Q/K 的归一化、BF16 舍入和 RoPE3D 放进同一个内核。
- **缩短注意力数据路径**。当前 K/V 从 QKV 投影视图直接读取，省去两次临时复制。V 的私有 tile 布局保留稠密 SDPA 的窗口更新语义。

### 两轮完整运行

输入为 **504×280**、**12 帧窗口**、BF16 稠密 SDPA。两轮各处理 KITTI-02 左彩 **4,661 帧**，位姿、局部 XYZ 和原始置信度在每帧结束时同步到 CPU。<!-- claim: WIDTH, HEIGHT, WINDOW, FRAME_COUNT -->

| 完整复验 | 全程 FPS | P95 帧时 |
| --- | ---: | ---: |
| 第一轮 | **50.3954** | **19.8893 ms** |
| 第二轮 | **50.3881** | **19.8876 ms** |

<!-- claim: FPS50_1, P95_1, FPS50_2, P95_2 -->

两轮各 **4,661 帧位姿**均与 40 FPS 冻结版逐位一致。<!-- claim: POSE_MATCH --> **48 帧**稠密输出逐位核对通过，另有 **666 次**满窗 SDPA 和 **846 个**层帧的缓存检查。<!-- claim: DENSE_FRAMES, SDPA_AUDIT, CACHE_AUDIT --> 这组吞吐和精度证据对应一张 MI300X 与一段 KITTI-02。15.44 FPS 是早期里程碑，24.79% 来自口径一致的两版冻结结果。

[ABot-Recon 上游](https://github.com/amap-cvlab/ABot-Recon) · [模型论文](https://arxiv.org/abs/2608.27529) · [KITTI Odometry](https://www.cvlibs.net/datasets/kitti/eval_odometry.php)

---

## English

### Local mapping from vehicle-mounted RGB

ABot-Recon estimates a local 3D point map and camera motion as RGB frames arrive. In an online application, the useful question is when each frame's output is ready for the next stage. We ran the same KITTI-02 route on one AMD Instinct MI300X and moved from **15.44 FPS** on the original SDPA path to about 50.39 FPS.<!-- claim: EARLY_FPS --> The controlled baseline for the final step was **40.3662 / 40.3948 FPS**, for a **24.79%** gain in mean full-run throughput.<!-- claim: FPS40_1, FPS40_2, FPS_GAIN -->

### Three changes

- **Pair local and global blocks in HIP Graphs** to cut launches and intermediate hidden-state staging. The runner reuses rotated history keys and alternates two fixed-address dense K/V buffers.
- **Fuse normalization.** Fixed-width HIP LayerNorm writes BF16 directly. One kernel handles global Q/K normalization, BF16 rounding, and RoPE3D.
- **Shorten the attention data path.** Read the current K/V from views of the QKV projection and eliminate two temporary copies. A private tiled V layout preserves the dense-window update semantics.

### Two complete runs

The configuration used **504×280** input, a **12-frame window**, and BF16 dense SDPA. Each run processed all **4,661 frames** of KITTI-02 left RGB and synchronized pose, local XYZ, and raw confidence to the CPU at each frame.<!-- claim: WIDTH, HEIGHT, WINDOW, FRAME_COUNT -->

| Complete replay | Full-run FPS | P95 frame time |
| --- | ---: | ---: |
| Run 1 | **50.3954** | **19.8893 ms** |
| Run 2 | **50.3881** | **19.8876 ms** |

<!-- claim: FPS50_1, P95_1, FPS50_2, P95_2 -->

All **4,661 poses** in each run matched the 40 FPS freeze bit for bit.<!-- claim: POSE_MATCH --> Dense-output bit checks cover **48 frames**, with **666** full-window SDPA comparisons and **846** layer-frame cache checks.<!-- claim: DENSE_FRAMES, SDPA_AUDIT, CACHE_AUDIT --> The throughput and precision evidence covers one MI300X and one KITTI-02 sequence. The 15.44 FPS result is an early milestone, and the 24.79% gain uses the two matched freezes.

[ABot-Recon upstream](https://github.com/amap-cvlab/ABot-Recon) · [Model paper](https://arxiv.org/abs/2608.27529) · [KITTI Odometry](https://www.cvlibs.net/datasets/kitti/eval_odometry.php)
