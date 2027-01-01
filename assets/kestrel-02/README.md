# 二号机「隼 / Kestrel」Kestrel-02 · 混元 3D 拆件实机化交付

基于上传的源模型 [`二号机.fbx`](../../二号机.fbx)（保留原样未改）通过 Blender 4.0.2 无损拆件、关节轴心校准与四通道 PBR 贴图优化生成。完整保留原始 11,480 个干净四边面（0 个 n-gon）、UV 与法线细节。

## 交付文件

- **脚本**：`process_kestrel_02.py`（依赖共用工具 [`../mech_rig_utils.py`](../mech_rig_utils.py)）
- **模型资产**：
  - `kestrel-02.blend` — Blender 源文件（含完整 PBR 节点、节点层级与灯光/相机）
  - `kestrel-02.glb` — WebGL / Three.js 实机可用 glTF 2.0 模型（**3.17 MB** / `3,323,220` bytes）
- **优化贴图（已内嵌打包进 `.blend` 与 `.glb`）**：
  - `textures/kestrel_basecolor.jpg` — 2048×2048 漫反射贴图
  - `textures/kestrel_normal.jpg` — 2048×2048 法线贴图
  - `textures/kestrel_orm.png` — 1024×1024 金属/粗糙度通道图（G=Roughness, B=Metallic）
  - `textures/kestrel_emissive.png` — 1024×1024 青色目镜/感应器自发光贴图
- **验收渲染图**：
  - `renders/kestrel-02-rig-exploded.png` — 左：分色关节拆件校验图；右：展翼抬枪动作摆姿测试图
  - `renders/kestrel-02-orthographic-sheet.png` — 正/侧/背正交三视图拼图（附单图 `front` / `side` / `back`）
  - `renders/kestrel-02-front-3q.png` / `renders/kestrel-02-rear-launch.png` — 3/4 主视角与背后出击视角

## 模型规格（兼容 `index.html` `f0` 加载器）

- **坐标系与包围盒**：
  - Blender `+Z` 上 / `-Y` 前 / `+X` 左；glTF 导出 `export_yup=True`（Three.js `+Y` 上 / `+Z` 前）。
  - 统一烘焙缩放 `6.5000x`，前脚尖贴合 `Z = 0.000 m`，**`Pelvis` 轴心高度 `Z = 3.38 m`**（直接对齐 `index.html` `f0` 实机高度）。
  - 实测包围盒：`X[-2.278, 2.278]`, `Y[-1.488, 1.637]`, `Z[0.000, 6.403]`（含翼尖总高 `6.403 m`）。
- **网格与材质**：`25,958` 三角面、`51` 个节点、`22` 个子网格；单一合并材质 **`Kestrel Alloy`**（完整保留 `baseColorTexture`、`normalTexture`、`metallicRoughnessTexture`、`emissiveTexture`）。
- **全部 103 个原始子部件无损归类 + 3 处封口切割**（中央躯干按腰线/背缝切出 `Pelvis`/`Torso`/`Backpack`；左右手枪与小臂沿腕部斜平面切开并封口）：
  ```
  Kestrel_Root
    Pelvis (Z=3.38 m)
      Leg_L_Hip / Leg_R_Hip -> Leg_L_Knee / Leg_R_Knee (+ CalfJet_L / CalfJet_R)
        -> Leg_L_Foot / Leg_R_Foot
      Torso
        Head
        Backpack (+ Thruster_L / Thruster_R)
          -> Wing_L / Wing_R -> Wing_*_Upper & Wing_*_Lower (四片背翼独立可动)
        Arm_L_Shoulder / Arm_R_Shoulder -> Arm_L_Elbow / Arm_R_Elbow
          -> Weapon_Gun_L / Weapon_Gun_R (+ Muzzle_L / Muzzle_R)
  ```

## 复现命令

```bash
blender --background --python assets/kestrel-02/process_kestrel_02.py
```

## 备注

- 手腕/枪体交界处在极大角度弯折时可见平直封口切面（已做封闭暗色 UV 盖板，无破面或拉伸）；若接入时希望保留整体前倾悬浮感，可直接使用现有姿态并单独微调 `Leg_L_Foot`/`Leg_R_Foot`。
