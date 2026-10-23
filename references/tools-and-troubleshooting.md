# 工具与故障排查

## 接口选择

优先使用已连接服务/应用的专用 API 或当前项目 CLI；不足时再浏览器或编辑器操作。核心工作流不依赖 Codex 专有接口，可映射到其他执行型模型工具。

| 职责 | 通用接口 | Codex 环境中可用的映射示例 |
|---|---|---|
| 搜索/读取/修改源码 | 文件系统、rg、补丁 | exec_command、apply_patch |
| Python 几何和测试 | Python CLI / 引擎 Python | exec_command 调用已配置解释器 |
| 远程运行/取回结果 | SSH/SCP 或目标执行服务 | exec_command 启动 SSH/SCP |
| 看输入和真实渲染 | 图像读取/预览 | view_image、内联本地图片 |
| 查版本/API | 本地源码，官方文档 | 文件读取、web search/open |
| 浏览器三维预览 | HTML/Three.js、页面状态/截图 | 可用浏览器工具；按返回文档操作 |
| 长任务进度 | 进程句柄、日志和检查点 | exec session + write_stdin；异步 exec 的 wait |

`functions.exec` 是工具编排环境，不是有 Node 文件系统的普通进程；文件操作通过实际文件工具/解释器完成。不要假定其他宿主具有这些同名 API。

浏览器预览可以检查布局、旋转、关节滑块和加载错误，但不能证明物理。若使用 `cua_repl`，先按其文档选择浏览器/标签；不要假设有通用 CDP/evaluate 接口。

图片生成适合经授权的纹理/概念稿，不作为三维网格、碰撞、体网格或实际渲染的替代证据。

## Skill 自带脚本

| 脚本 | 依赖 | 功能与边界 |
|---|---|---|
| init_project.py | Python 标准库 | 新工程、复制输入、哈希、模板；拒绝覆盖 |
| probe_environment.py | 标准库；可选 nvidia-smi | 只读版本/设备，不启动引擎 |
| inspect_mesh.py | numpy、trimesh | 网格/变换/尺寸/体积检查；不做仿真 |
| compare_views.py | Pillow；显示中文需字体 | 真实照片/渲染并排，不拉伸 |
| validate_project.py | 标准库 | 分级记录与依赖哈希，不能制造通过证据 |
| package_project.py | 标准库 | 新 ZIP 和哈希清单；不提升验收状态 |

脚本使用 Python 3.10+，`--help` 给出完整参数。纯网格环境可用 `scripts/requirements-geometry.txt` 在独立虚拟环境安装，再锁定实际版本；Isaac 等运行环境使用其受支持依赖，不盲目升级。

`inspect_mesh.py --require-volume` 检查每个载入网格是否为有效闭合体积。检查 FEM 表面时传入未按材质拆开的整体闭合网格；按材质分件的 GLB 可能不适合这项检查。

```bash
python /path/to/skill/scripts/inspect_mesh.py /absolute/project/models/item.glb --up-axis Y --expected-size 0.1 0.06 0.15 --output /absolute/project/reports/mesh.json
python /path/to/skill/scripts/compare_views.py --pairs /absolute/project/comparison.json --output /absolute/project/renders/comparison.png --font /absolute/font.ttf
```

示例尺寸仅展示命令语法，必须替换为当前规格。glTF 是否正确 Y-up 由导出实现和读取验证确认，不能因后缀自行保证。

远程命令采用明确工作目录、解释器和本次输出目录；保留退出码与日志。长任务可后台写日志后轮询，保持能响应用户；不要反复并发启动多个占 GPU 的同一测试。

## 故障表

| 现象 | 优先检查 | 处理 |
|---|---|---|
| 模型看起来不像 | 相机、轮廓、大比例、关键点 | 先对齐投影，再改几何；重渲染 |
| 看起来过小/过大 | 单位、Y/Z-up、加载器归一化、场景 scale | 读实际 AABB，对照物理规格 |
| 材质过黑/发亮 | 色彩空间、曝光、HDR、粗糙度、MDL | 中性光和目标光双验 |
| 眼睛/图案分色锯齿 | 面分色密度、UV、插值 | 贴图/UV；确认几何未变 |
| 只有影子/空图 | 可见性、灯光实体、相机、timeline、空帧 | 最小相机示例并检查像素大小 |
| 导入 pxr/PhysxSchema 失败 | 是否使用目标解释器且已启动应用 | 按引擎启动顺序；不污染内置 USD |
| 环境频率断言失败 | launch 与 Environment 配置不一致 | 同时设置物理/渲染/控制频率 |
| 孔看着空但夹爪进不去 | 总凸包、接触偏移、指厚 | 局部凸体和负探针/扫掠 |
| 抽屉不能装物体 | 底板碰撞、容积、坐标、语义绑定 | 真落物和判定正反例 |
| 质量/摩擦不是导出值 | 加载器类别默认覆盖 | 加载后设置并读取确认 |
| 软体不变形 | GPU/设备、schema、体网格、接触 | 读实际节点和材料；真实压板 |
| 求解网格动但表面不动 | 表面映射、USD/Fabric 输出通路 | 检查当前版本视觉更新机制 |
| 回弹通过但落地倒下 | 零重力试验被误当全物理通过 | 独立重力试验，修支撑/重心/参数 |
| 报告通过但关键项失败 | 不完整 aggregate passed、旧报告 | 分 gate、哈希、单项失败优先 |
| 换目录纹理丢失 | 绝对引用、相对层级、漏打包 | 资源解析和干净重载 |
| 参数改了输出未变 | 硬编码、缓存、加载旧 native | 搜索所有输出入口并比哈希 |

遇到版本差异，先查安装版本源码，再查对应官方文档；最新文档可能已换 schema。把失败缩小到一个对象、一个测试，再修，不借机改整个项目架构。
