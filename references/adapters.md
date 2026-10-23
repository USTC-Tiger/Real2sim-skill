# 引擎适配器

## 先检查目标，后选择实现

从已安装包/项目示例和源码读取真实 API、数据路径、坐标及加载约定，记录引擎版本。本文包含 OpenUSD 和一个版本范围内的 Isaac/OmniGibson 接口示例，不代表所有版本通用，也不代表 Skill 自带完整引擎。

本 Skill 不捆绑引擎、官方数据集、机器人模型或许可证。新后端若缺实现，执行模型应按下面契约生成并实测，不能只改文件后缀。

## 后端无关契约

几何生成器输出可以归一到如下逻辑结构（具体存储可用 JSON + OBJ/PLY/NPZ）：

```text
MeshPart: id, link_id, vertices, faces, normals, uv?, material_id
CollisionPart: id, link_id, representation, geometry, local_transform
Link: id, rest_transform, mass?, center_of_mass?, inertia?
Joint: id, type, parent, child, axis, anchor_frames, limits, dynamics
Material: id, color_space, base_color/texture, roughness, optical_layers?
SemanticRegion: id, owner_link, type, local_geometry
Deformable: surface_id, material_parameters, solver_options, attachments?
```

外观、碰撞、语义共享同一个参数来源和坐标变换，避免各自维护容易漂移的尺寸。全局标识和局部 link 标识分开。

导出前将语义 ID 映射到目标格式的合法标识符，并检查归一化后重名。保留双向映射，供关节、材料、语义和任务绑定使用；不能只替换字符串的一部分。比如 USD prim 名可用 `Tf.MakeValidIdentifier` 规范化，连字符或空格未必能直接成为 prim 名。

适配器至少提供以下职责；函数名是建议接口，不是声称已安装的 API：

```python
def export_asset(spec, geometry, output_dir):
    """只写工程目录，返回运行文件与依赖清单。"""

def load_asset(runtime_context, artifact, pose):
    """用目标加载器创建对象；返回可查询实例。"""

def apply_physics(instance, spec):
    """处理加载器默认覆盖，随后读取实际参数确认。"""

def validate_runtime(instance, requirements, report_dir):
    """运行真实测试，输出分项事实与证据。"""

def capture_state(instance):
    """返回重置/重放所需状态及版本/拓扑身份。"""

def restore_state(instance, state):
    """供 reset/replay 使用；不冒充真实控制动作。"""
```

构建、安装和测试应分开。导出默认不写正式数据集。安装器只复制明确的新模型目录，预检所有冲突：同内容可跳过，异内容同名拒绝覆盖。已授权更新的模型按版本/回滚策略处理。

## OpenUSD

USD 的舞台单位可配置，不能假定默认是米。显式写单位、up axis、default prim，并检查组成后的引用与变换。[OpenUSD 物理单位和 schema](https://openusd.org/release/api/usd_physics_page_front.html)

```python
from pxr import Usd, UsdGeom, UsdPhysics
stage = Usd.Stage.CreateNew(output_path)
UsdGeom.SetStageMetersPerUnit(stage, 1.0)
UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
root = UsdGeom.Xform.Define(stage, "/Asset")
stage.SetDefaultPrim(root.GetPrim())
# 再创建 link、网格、材料、碰撞与关节；本片段不构成完整资产。
```

刚体使用相应 link 的 `RigidBodyAPI`、`MassAPI`；碰撞使用 `CollisionAPI` 和所选表示。关节的 body 引用、局部锚点、轴和限位必须一致。不要只移动可视网格却不变换碰撞/关节。

导出后重新打开舞台，检查依赖路径、拓扑、单位和关节，随后在实际物理后端测试。USD 文件能解析不等于目标物理求解器支持全部 schema。

## Isaac Sim / OmniGibson 分支

以下调用在 Isaac Sim 4.5 / OmniGibson 3.7 系列的实际环境中使用过，作为兼容性参考；换版本时读安装源码。禁止把这一组合视为所有新项目的固定依赖。

### 启动顺序

某些 `pxr` 扩展、PhysX schema 和 MDL 只有仿真应用启动后可用。不要在目标引擎的 Python 中另装通用 `usd-core` 来“补依赖”，以免覆盖内置运行时；普通网格处理/独立格式检查可用另一环境。

```python
import omnigibson as og
from omnigibson.macros import gm
gm.HEADLESS = True
gm.ENABLE_FLATCACHE = False
og.launch(physics_dt=1/240, rendering_dt=1/60, sim_step_dt=1/60)
# Environment 的频率必须与 launch 配置一致。
env = og.Environment(configs={
    "env": {"action_frequency": 60, "rendering_frequency": 60,
            "physics_frequency": 240},
    "scene": {"type": "Scene"}, "robots": [], "objects": []
})
```

频率是可运行示意，不是适用于所有尺度/材料的最佳值。用 `try/except/finally` 保存诊断和退出状态；不要因 shutdown 行为丢失原异常。

### 普通 USD 与数据集对象

`USDObject` 按 USD 路径加载；`DatasetObject` 按目标数据集约定加载，并可能应用类别默认属性。两条路径都要按最终实际使用方式验证。[官方对象说明](https://behavior.stanford.edu/omnigibson/objects.html)

```json
{
  "type": "DatasetObject",
  "name": "instance_name",
  "dataset_name": "custom_dataset",
  "category": "compatible_category",
  "model": "unique_model_id",
  "fixed_base": false
}
```

这些标识需根据项目填写，不是可直接运行的现成资产。所用安装版本是否支持自定义 dataset_name、模型命名规则及分类能力，应读当前 `DatasetObject` 源码确认。[官方 API 源码视图](https://behavior.stanford.edu/reference/objects/dataset_object.html)

适配内容通常包括根/base link、原生包围盒、base offset、材料、关节状态、可开合关节元数据及随 link 移动的语义容积。`ig:nativeBB`、`ig:offsetBaseLink` 等是特定加载器约定，按该版本的精确定义生成，不把它们当通用 USD 标准。

有些版本的包围盒/体积采样路径需要可读点的 Mesh。遇到 Cube 能渲染但语义失败时，检查该路径后再转换为等价闭合 Mesh，不盲目修改引擎。

材料若只含 `UsdPreviewSurface` 可能无法进入某版本的原生材质封装；在该版本需要时创建 `OmniPBR.mdl` / `OmniPBR` shader 并连接 MDL surface output。风格图与实际相机颜色仍需复验。

容器需验证 `Open.set_value/get_value`、真实落物、`Inside.get_value` 正反例、容积跟随和通孔探针。状态枚举出现不代表全部状态已验证；`Inside.get_value` 成功也不代表 `Inside.set_value` 自动采样器成功。

### 真实 FEM 分支

该版本路线使用 GPU dynamics、CUDA 设备并关闭 flatcache；在启动前设置。在独立进程内验证，不默认与现有 CPU 状态记录/序列化代码兼容。

```python
gm.USE_GPU_DYNAMICS = True
gm.ENABLE_FLATCACHE = False
og.launch(physics_dt=1/240, rendering_dt=1/60,
          sim_step_dt=1/60, device="cuda:0")
# 对应 Environment 也设置一致频率和设备。
```

在应用启动后，旧版接口包括：

```python
from omni.physx.scripts import deformableUtils
deformableUtils.add_deformable_body_material(
    stage, material_path, youngs_modulus=E, poissons_ratio=nu,
    density=rho, dynamic_friction=mu)
deformableUtils.add_physx_deformable_body(
    stage, surface_path,
    simulation_hexahedral_resolution=resolution,
    solver_position_iteration_count=iterations)
```

参数来自规格与实验，不使用这里未赋值符号作为默认数值。把 physics material 绑定到软体表面，检查实际 `PhysxDeformableBodyAPI`、体单元和节点。不能假定普通刚体 DatasetObject 可包装这种软体；必要时提供原生 stage loader 和单独状态适配。

运行后可用 `omni.physics.tensors.create_simulation_view("torch")`、`create_soft_body_view(path)`，读取 `get_sim_nodal_positions()`、`get_sim_nodal_velocities()`、`get_sim_kinematic_targets()`。恢复用对应 setter；确认设备、索引 dtype、拓扑和张量布局。

较新物理插件可能采用新的 deformable schema。迁移时检查新文档和本地示例，不混用旧版 authoring API 与新版 schema。[新版 Omni Physics authoring 入口](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/latest/dev_guide/deformables/deformable_authoring.html)

### 实际渲染

该版本可用 viewer camera 的 `set_position_orientation()`、`get_obs()[0]["rgb"]` 和 `og.sim.render()`。四元数顺序按 API 确认；常见相机 local -Z 为视线，不直接套机器人末端坐标。

timeline 停止时有的传感器返回空帧；视觉静止形态可在明确的零重力/冻结场景渲染，但不能把这种渲染当作物理稳定性证据。区域灯实体或 HDR 环境会污染外观，应记录并控制。

## 其他后端

MuJoCo/MJCF、URDF 配套仿真器或其他后端按同一适配契约实现。URDF 并不完整表达体积软体；glTF/GLB 主要用于外观与动画，不自动携带所需物理语义。

glTF 采用米制和 Y-up，导出时显式进行坐标变换，再用读取器检查变换后的尺寸。动画播放成功不能证明关节物理存在。[glTF 坐标与单位规范](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)

跨后端核对质量、惯量、单位、关节轴/限位、摩擦模型和父子碰撞过滤。一个后端通过不能自动证明另一个也通过。
