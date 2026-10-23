# 工程数据契约

## 目录

`init_project.py` 创建的工程仅包含目录、规格和待验证记录，**不会自动生成具体三维物体**：

```text
asset-project/
  asset_spec.json
  parameters.json
  validation.json
  reference/       # 原始图片副本和哈希
  source/          # 可编辑重建/导出/加载/测试代码
  models/          # 运行文件；结构随后端
  meshes/
  textures/
  renders/
  reports/
```

允许后端专属子目录，但用规格中的 `deliverables` 指明入口。目录不是固定的官方数据集布局；适配器负责转换到该布局。

## asset_spec.json

| 字段 | 含义 |
|---|---|
| schema_version | 当前 `1.0` |
| asset_id / revision | 通用唯一标识、版本；不含机器路径 |
| kind | rigid / articulated / deformable |
| requested_level | geometry / visual / runtime / task |
| dimensions_m | 名义 width/depth/height；未知为 null |
| dimension_limits_m | 允许的轴上限，未知为 null |
| dimension_evidence | 来源类别、轴、依据、误差/不确定性 |
| coordinate | 长度单位、up、front、原点、四元数约定 |
| target | adapter、engine、engine_version、loader |
| geometry | 路线、空腔保留、外观/碰撞分离 |
| physics | 模型、估计与实测、质量和后端参数 |
| semantics | 所需功能状态与容积，不适用时空列表 |
| task | 是否要求机器人任务、成功判定 |
| references | 工程内相对路径、view、sha256 |
| deliverables | 视觉/运行/源码入口与依赖 |
| acceptance | 项目约定的具体阈值和必要检查 |

原始图片原样复制，不在输入上烘入修改。每张照片的相对路径和 SHA-256 由初始化工具填写；视角由执行者填写。

参数单独放 `parameters.json`，注明单位及来源。尺寸不要在多个文件中形成互相冲突的真值；规格为契约，参数为构建输入，构建报告核对二者。

未知值可以在早期保留，但达到 geometry 及以上等级需明确名义尺度及来源；runtime 及以上还需明确目标版本/加载器与物理路线。

geometry 级也需在 `deliverables.visual` 声明真实网格文件；这只要求几何存在，不代表照片外观已对齐。通过 geometry 时哈希源码入口与几何文件，通过 visual 时哈希外观文件，通过 runtime 时哈希运行文件，不能只哈希规格而省略实际模型。

## validation.json

标准 gate：`input`、`geometry`、`visual`、`physics`、`runtime`、`semantics`、`task`、`portability`。

每项结构：

```json
{
  "status": "pending",
  "summary": "",
  "checked_utc": null,
  "evidence": [],
  "artifact_sha256": {}
}
```

状态只能是 `pass`、`fail`、`pending`、`not_applicable`。pass 需要非空说明、带时区的 ISO 8601 测试时间、至少一个存在的证据文件及被测文件哈希；哈希必须包含 `asset_spec.json`，并应覆盖实际测试的模型与依赖。所有路径相对工程根且不能越界。`not_applicable` 需要理由，不能绕过所选等级的必需项。

例如实际测试之后填写：

```json
{
  "status": "pass",
  "summary": "独立进程加载、真实重力落地和开合正反例均通过",
  "checked_utc": "2026-01-01T00:00:00Z",
  "evidence": ["reports/runtime.json"],
  "artifact_sha256": {
    "asset_spec.json": "这里填写真实规格文件的64位十六进制SHA256",
    "models/item.usd": "这里填写真实文件的64位十六进制SHA256"
  }
}
```

示意日期和哈希文本不能原样当成实际证据。用 `hashlib.sha256(path.read_bytes()).hexdigest()` 或等价工具计算真实值。应包含所有相关依赖，如纹理、碰撞、规格和源码，而非只哈希一个无关文件。

`validate_project.py` 检查所选等级、字段、必需 gate、证据路径及哈希；它不运行引擎，也不裁决视觉相似度。执行者有责任运行正确测试并如实记录。对高置信自动化可扩展为可信测试运行器签发记录，而非手工状态字段。

命令退出码：0=所选等级的记录完整且文件一致，1=格式/内容/哈希无效，2=有效记录但所需检查尚未全部通过。

语义是否必需由 `semantics.required` 决定；task 等级要求 `task.required=true`。若任务需要开合/容纳，不能为了通过把语义要求关掉。

## 可移植性

源码入口接受可配置根目录，不依赖开发者用户名、远程主机别名或绝对数据盘。内部资源相对定位；引擎共享依赖列入 target/environment。

记录构建命令、依赖版本、随机种子（若有）、硬件与容差。GPU 仿真不承诺逐位确定性，复现以约定指标和容差为准。

打包器附清单，但不会替代“换目录解压后加载”的 portability 实验。清单不包含自身哈希，避免循环依赖。

发布通用 Skill 源码时不夹带客户照片、私有项目资产或机器目录；回归实例独立存放，记录网络来源和许可。用户资产交付包与通用 Skill 源码包是两种不同产物。
