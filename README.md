# Real2sim-skill

从实物照片制作可编辑、可验证的机器人仿真资产的通用 Skill。支持刚体、关节体和弹性体的流程路由，提供尺寸与来源契约、外观校准、形状碰撞、后端适配和分级验收。

- **使用入口：[SKILL.md](SKILL.md)**；宿主调用名为 `$real2sim-skill`。
- [完整工作流](references/workflow.md)、[物理验收](references/physics-and-validation.md)、[后端适配](references/adapters.md)。
- [开发、安装和扩展](references/development.md)。
- [公开网络图片试验](benchmarks/README.md)：实例仅用于回归测试，不作为 Skill 的尺寸、造型或后端默认值。

把本目录作为 Skill 安装到宿主的 skills 路径；需要小写目录名的宿主可将目录命名为 `real2sim-skill`。自动选择保持开启，也可显式调用。安装时保留 scripts、assets、references 和 agents 的相对关系。

辅助脚本：创建新工程、只读环境探测、网格检查、真实渲染对比、验收记录与哈希检查、带清单打包。它们不包含能从任意照片自动生成精确三维物体的预训练模型；具体几何由执行型大模型按参考图生成、运行和校正。

软件依赖根据目标后端配置，核心文件操作使用 Python 3.10+ 标准库；几何/图片助手的可选依赖见 `scripts/requirements-geometry.txt`。通用流程不绑定某台主机、数据集、机器人或私有资产。

```bash
python tests/test_helpers.py
python scripts/init_project.py --asset-id example-item --kind rigid --output /absolute/new-project --reference /absolute/photo.jpg
```

“外观相似”“可运行物理”和“机器人任务成功”分别验收。少量照片无法唯一确定隐藏几何、尺度与物性；估计项与未通过检查必须保留。
