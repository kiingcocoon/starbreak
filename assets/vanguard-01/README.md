# 一号机「先锋」Vanguard-01 · 混元 3D 拆件实机化交付

基于上传的源模型 [`一号机.fbx`](../../一号机.fbx)（保留原样未改）通过 Blender 4.0.2 无损拆件、关节轴心校准与 PBR 贴图修复生成。保留原始干净四边面（11,229 quads，仅三角化 10 个 n-gon）与 UV，替换此前纯代码捏制的 v4 废弃稿。

## 交付文件

- **脚本**：`process_vanguard_01.py`（依赖共用工具 [`../mech_rig_utils.py`](../mech_rig_utils.py)）
- **模型资产**：
  - `vanguard-01.blend` — Blender 源文件（含修复后材质、完整节点层级与灯光/相机）
  - `vanguard-01.glb` — WebGL / Three.js 实机可用 glTF 2.0 模型（**2.00 MB** / `2,100,984` bytes，较原 14.4 MB FBX 压缩约 86%）
- **修复贴图（已内嵌打包进 `.blend` 与 `.glb`）**：
  - `textures/vanguard_basecolor.jpg` — 2048×2048 伽马提亮修复漫反射（解决 C4D 导出暗部发黑问题，橙色与深炭枪灰还原 [`vanguard-01.png`](../../docs/icarus/art/vanguard-01.png)）
  - `textures/vanguard_orm.png` — 1024×1024 金属/粗糙度通道图（G=Roughness, B=Metallic，修复原 `shininess` 错接与无效 `Alpha`/空法线）
  - `textures/vanguard_emissive.png` — 1024×1024 青色目镜自发光贴图
- **验收渲染图**：
  - `renders/vanguard-01-comparison.png` — 与原设 [`vanguard-01.png`](../../docs/icarus/art/vanguard-01.png) 上下对比图
  - `renders/vanguard-01-rig-exploded.png` — 左：分色关节拆件校验图；右：动作摆姿测试图（验证旋转轴心与切面封口）
  - `renders/vanguard-01-orthographic-sheet.png` — 正/侧/背正交三视图拼图（附单图 `front` / `side` / `back`）
  - `renders/vanguard-01-front-3q.png` / `renders/vanguard-01-rear-launch.png` — 3/4 主视角与背后出击视角

## 模型规格（兼容 `index.html` `uK` 加载器）

- **坐标系与包围盒**：
  - Blender `+Z` 上 / `-Y` 前 / `+X` 左；glTF 导出 `export_yup=True`（Three.js `+Y` 上 / `+Z` 前）。
  - 统一烘焙缩放 `5.2593x`，脚底严格贴合 `Z = 0.000 m`，**`Pelvis` 轴心高度 `Z = 2.84 m`**（直接对齐 `index.html` 实机高度）。
  - 实测包围盒：`X[-1.959, 1.959]`, `Y[-2.067, 1.328]`, `Z[0.000, 5.320]`（含双天线总高 `5.320 m`）。
- **网格与材质**：`24,759` 三角面、`41` 个节点、`18` 个子网格；单一合并材质 **`Vanguard Alloy`**（含 `baseColorTexture`、`metallicRoughnessTexture`、`emissiveTexture`）。
- **全部 76 个原始子部件无损归类 + 3 处封口切割**（中央躯干按腰线/背缝切出 `Pelvis`/`Torso`/`Backpack`；左右长腿甲在膝缝切出 `Hip`/`Knee`）：
  ```
  Vanguard
    Pelvis (Z=2.84 m)
      Hip_L / Hip_R -> Knee_L / Knee_R -> Ankle_L / Ankle_R
      Torso
        Head
        Backpack -> Thruster_L / Thruster_R
        Shoulder_L / Shoulder_R -> Elbow_L / Elbow_R -> Gun_L / Gun_R
          -> Barrel_L / Barrel_R (局部 +Z 轴对齐炮管中轴，并微调 X/Y×1.08、Z×0.86)
          -> Muzzle_L / Muzzle_R
  ```

## 复现命令

```bash
blender --background --python assets/vanguard-01/process_vanguard_01.py
```

## 备注

- 侧视图腿部保留了 `一号机.fbx` 原始略微前倾的战斗站姿。
