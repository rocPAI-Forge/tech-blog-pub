# tech-blog-pub

技术实践笔记的**公开仓库（唯一来源）**。每个主题维护两个共存版本：**精简版**
（`README.md`，~3 分钟中英双语，面向 LinkedIn / X / 微信转发）与**技术详解版**
（`README-details.md`，完整工程细节与复现）。读者可快速了解，也可深入复现。

The public home (single source of truth) for my engineering practice notes. Each topic
keeps two coexisting versions: a **concise** `README.md` (~3-min bilingual digest for
LinkedIn / X / WeChat) and a **deep-dive** `README-details.md` (full engineering detail
and reproduction). **Authoring and publishing:** see [`AGENTS.md`](AGENTS.md) (single
source for agents — no other docs required).

## PhysicalAI

| 文章 / Post | 一句话 / One-liner |
| --- | --- |
| [openarm-rl-grasp](PhysicalAI/openarm-rl-grasp/) （[精简](PhysicalAI/openarm-rl-grasp/README.md) · [详解](PhysicalAI/openarm-rl-grasp/README-details.md)） | 我们教机械臂捡方块，它却自己发明了一种我们没教的抓法。 / We taught a robot arm to pick up a cube — and it invented a grip we never taught it. |
| [openarm-traj-gen-for-vla](PhysicalAI/openarm-traj-gen-for-vla/) （[精简](PhysicalAI/openarm-traj-gen-for-vla/README.md) · [详解](PhysicalAI/openarm-traj-gen-for-vla/README-details.md)） | 在 AMD ROCm 上把 OpenArm 的抓-放变成一台"专家轨迹数据引擎"，为 VLA 训练批量造数据。 / On AMD ROCm, turning OpenArm pick-and-place into an "expert trajectory data engine" that mass-produces data for VLA training. |
| [so101-simstudio](PhysicalAI/so101-simstudio/) （[精简](PhysicalAI/so101-simstudio/README.md) · [详解](PhysicalAI/so101-simstudio/README-details.md)） | 把 SO-101、MuJoCo 与 LeRobot 整合到 ROCm 仿真环境，用一台 Ryzen AI 笔记本就能开始机器人物理 AI。 / SO-101, MuJoCo, and LeRobot on ROCm — start robot physical AI from simulation on an AMD Ryzen AI laptop. |
| [so101-simstudio-lab01-pnp](PhysicalAI/so101-simstudio-lab01-pnp/) （[精简](PhysicalAI/so101-simstudio-lab01-pnp/README.md) · [详解](PhysicalAI/so101-simstudio-lab01-pnp/README-details.md)） | 闭环打通：Lab 01 抓取放置——仿真示范 → ACT/SmolVLA 训练 → MuJoCo 评估（ROCm / v0.1.3）。 / Closing the loop: Lab 01 pick-and-place — sim demos → ACT/SmolVLA train → MuJoCo eval on ROCm (v0.1.3). |
| [so101-simstudio-rax-drawer](PhysicalAI/so101-simstudio-rax-drawer/) （[精简](PhysicalAI/so101-simstudio-rax-drawer/README.md) · [详解](PhysicalAI/so101-simstudio-rax-drawer/README-details.md)） | 借鉴并部分实践 RAX：非特权 RGB-D 工作流完成开抽屉→放方块→关抽屉（main / 锁定 15/20）。 / Borrow & partially practice RAX: non-privileged RGB-D workflow for open→place→close (on main; locked 15/20). |
| [so101-simstudio-rax-act-depth](PhysicalAI/so101-simstudio-rax-act-depth/) （[精简](PhysicalAI/so101-simstudio-rax-act-depth/README.md)） | 用冻结的 RAX 程序滚出 place100d，同一套 ACT 上俯视深度把保密测试从 7/20 提高到 11/20。 / Roll the frozen RAX program into place100d; overhead depth lifts the same ACT from 7/20 to 11/20 on the locked test. |
| [amd-4dgs-series-01](PhysicalAI/amd-4dgs-series-01/) （[文章](PhysicalAI/amd-4dgs-series-01/README.md)） | 从单目视频构建 4DGS 动态世界表示，让 Physical AI 看懂正在变化的真实世界。 / Building a 4DGS dynamic-world representation from monocular video so Physical AI can understand a changing real world. |
| [sharp-rocm-mi210](PhysicalAI/sharp-rocm-mi210/) （[精简](PhysicalAI/sharp-rocm-mi210/README.md) · [详解](PhysicalAI/sharp-rocm-mi210/README-details.md)） | 在 MI210/ROCm 上完成 SHARP 单图 3DGS 预测与 PLY 生成，并明确 A30/CUDA 渲染边界。 / Qualifying SHARP single-image 3DGS prediction and PLY generation on MI210/ROCm while preserving the A30/CUDA rendering boundary. |
| [lingbot-map-v2-mi210](PhysicalAI/lingbot-map-v2-mi210/) （[精简](PhysicalAI/lingbot-map-v2-mi210/README.md) · [详解](PhysicalAI/lingbot-map-v2-mi210/README-details.md)） | 在 MI210 上把 LingBot Map 2.0 的典型性能推近 10 FPS，同时保留尾延迟证据并拒绝“部署稳定 10 FPS”。 / Push LingBot Map 2.0 near 10 FPS typically on MI210 while retaining tail evidence and rejecting a “deployment-stable 10 FPS” claim. |
| [abot-recon-mi300x](PhysicalAI/abot-recon-mi300x/) （[精简](PhysicalAI/abot-recon-mi300x/README.md) · [详解](PhysicalAI/abot-recon-mi300x/README-details.md)） | 单张 MI300X 上完成两轮 50 FPS 的 KITTI-02 在线局部建图复验。 / Two full KITTI-02 replays above 50 FPS for online local mapping on one MI300X. |
| [lingbot-map-v2-mi300x](PhysicalAI/lingbot-map-v2-mi300x/) （[精简](PhysicalAI/lingbot-map-v2-mi300x/README.md) · [详解](PhysicalAI/lingbot-map-v2-mi300x/README-details.md)） | 单张 MI300X 上约 48 FPS 的在线 3D 重建，经源码重建与六轮实测验证。 / About 48 FPS for online 3D reconstruction on one MI300X, with a source rebuild and six measured replays. |
