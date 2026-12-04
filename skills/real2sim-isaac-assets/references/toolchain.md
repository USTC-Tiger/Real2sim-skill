# 资产工具链

## USD 建模与检查

- 层、引用、材质、碰撞或资产语义参考 NVIDIA OpenUSD Exchange 的 [USD Authoring Skill](https://github.com/NVIDIA-Omniverse/usd-exchange/tree/main/.agents/skills/usd-authoring)。项目采用 OpenUSD Exchange SDK 时复用其专用帮助函数，已有 pxr 管线时采用可兼容的资产结构和校验步骤。分别检查真实尺度、支撑面、法线、UV 接缝和贴图方向。
- 资产放置、缩放和合成参考 [Isaac Sim USD Pipeline Skill](https://github.com/isaac-sim/IsaacSim/tree/main/skills/usd-pipeline)。简单体块沿用项目参数化建模，有网格清理或 UV 问题时使用项目支持的网格编辑工具。使用相对引用在临时场景加载，再从交付目录重新检查 `defaultPrim`、纹理资源、单位及碰撞。以项目对应的 USD 版本为准。
- 使用本 Skill 的结构检查，环境已有 `usdchecker` 时补充合规性检查。已放置的场景实例和独立资产按各自的任务范围处理。
- 已有兼容 Blender 环境且需要做复杂网格修复、UV 展开或烘焙时，按需读取 [Blender Skills](https://github.com/EL4CTEO/blender-skills/tree/main/skills) 中对应主题。导出后仍由目标 USD 和 Isaac Sim 运行环境验收。

## Isaac Sim 验收

- 优先采用项目的启动脚本、版本和验证入口。参考 NVIDIA [Physics Simulation Skill](https://github.com/isaac-sim/IsaacSim/tree/main/skills/physics-simulation) 和 [Validator Skill](https://github.com/isaac-sim/IsaacSim/tree/main/skills/isaac-sim-validator) 选择刚体落地、开口通过或关节行程等测试。采用目标版本支持的 API，记录版本、初始条件、测试时长、读数和容差。
- 参考 [Isaac Sim Rendering Skill](https://github.com/isaac-sim/IsaacSim/tree/main/skills/isaac-sim-rendering) 的布光和取帧方法。从实拍近似机位和互补机位检查贴图、遮挡、透明材质和支撑关系。多相机取帧遇到空图时改按单相机重试。文件结构、真实渲染和物理运行各用对应证据。
