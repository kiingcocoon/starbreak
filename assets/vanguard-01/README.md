# 一号机「先锋」Vanguard-01 · Blender 硬表面多边形模型交付 (v4)

依据三视图原图 [`docs/icarus/art/vanguard-01.png`](../../docs/icarus/art/vanguard-01.png) 使用 Blender 4.0.2 **硬表面多边形建模流程**重建（替代早期 v2 方块堆叠版本）：采用多截面四边面放样（Loft）、回转车削机械件（Revolve）、倒角多边形装甲板与真实面内凹槽/百叶格栅、`BEVEL` + `WEIGHTED_NORMAL` 法线权重着色，以及直贴 UV 喷漆肩标贴图。

## 交付文件

- **建模与贴图管线**
  - `hs_mesh.py` — Blender 4.0+ 硬表面多边形建模工具集（`create_loft` 含 `crease_edge`、`create_revolved`、`create_extruded_plate` 含面内凹槽 `recess_front`、`create_slotted_housing`、`add_bolt_ring`、`build_curved_strip`、`assign_planar_uv`）
  - `gen_textures.py` — 基于 `numpy` 生成并打包的 1024×1024 UV 贴花贴图脚本
  - `textures/shoulder_07_orange.png` — 旧化军用喷漆 `07` 肩标贴图（与 `Mat_Armor_Orange` 底色一致，已打包嵌入 `.blend` 与 `.glb`）
  - `build_vanguard_01.py` — 一键重建模型、双材质导出（Cycles 渲染材质 + glTF 原生 PBR 材质自动切换）与全套验收渲染脚本
- **模型资产**
  - `vanguard-01.blend` — Blender 源文件（含丰富 Cycles 节点材质：`AO` 缝隙压暗、`Pointiness` 边缘磨损、双尺度微凹凸，以及完整灯光与相机集合）
  - `vanguard-01.glb` — WebGL / Three.js 可用 glTF 2.0 二进制模型（仅导出 `Vanguard_01` 集合，**1.85 MB**）
- **验收渲染图**
  - `renders/vanguard-01-comparison.png` — 上下对比图（上：设定原图，下：v4 同尺度正/侧/背正交渲染）
  - `renders/vanguard-01-clay-wireframe.png` — 白模 + 四边面线框并排检验图（左：倒角 AO 白模，右：关闭 Bevel 修改器后的真实拓扑线框）
  - `renders/vanguard-01-orthographic-sheet.png` — 同尺度正、侧、背正交三视图拼图（附单图 `front` / `side` / `back`）
  - `renders/vanguard-01-front-3q.png` — 3/4 前侧主视角
  - `renders/vanguard-01-rear-launch.png` — 背后出击机位（3/4 背后斜上方全身视角）

## 模型规格（供 Codex 验收与实机联调）

- **坐标系与包围盒**：
  - Blender 场景：`+Z` 朝上，`-Y` 朝前，`+X` 为机体左侧；双脚脚底严格贴合 `Z = 0.000 m`。
  - `.glb` 导出：`export_yup=True`（Three.js 标准 Y-up，`+Z` 朝前，脚底 `Y = 0.000 m`）。
  - 实测尺寸：`W = 1.510 m`（`X: [-0.755, 0.755]`），`D = 0.911 m`（`Y: [-0.495, 0.416]`），`H = 2.105 m`（`Z: [0.000, 2.105]`，含左背双天线；头盔顶约 `2.00 m`）。
- **拓扑与面数**：
  - `32,640` 顶点 / **`64,160` 三角面**（`BEVEL` 单段倒角 + `WEIGHTED_NORMAL`，兼顾近景高光切边与移动端 WebGL 性能）。
  - 穹顶头盔保留 `SUBSURF` 级别 1 与折痕；肩甲、大腿、小腿护胫已移除膨化细分，改为锐利硬朗的倒角平面装甲。
- **材质与 GLB 校验（已通过脚本验证）**：
  - 导出 `.glb` 前自动将 Cycles 程序节点切换为干净的 glTF 原生 `Principled BSDF`（解决节点直连导致材质变白的问题）。
  - 所有材质均包含显式 `baseColorFactor`（或 `baseColorTexture`）、`metallicFactor` 与 `roughnessFactor`：
    - `Mat_Armor_Orange` / `Mat_Armor_OrangeDark` — 深烧工业锈橙（线性 `(0.360, 0.092, 0.018)` / `(0.220, 0.055, 0.011)`）
    - `Mat_Armor_Orange_07` — 嵌入 `shoulder_07_orange` PNG 贴图（直贴 `Shoulder_Pauldron_L` 正面，无悬浮双贴或接缝）
    - `Mat_Frame_Gunmetal` / `Mat_Mech_DarkSteel` / `Mat_Mech_SteelMid` — 深炭枪灰骨架与机械钢
    - `Mat_Accent_Tan` — 低饱和卡其战术副板（膝上护板、背包副仓）
    - `Mat_Visor_Cyan` — 青色发光弧形目镜（含 `emissiveFactor`）
    - `Mat_Thruster_Core` — 喷口内芯暖橙微光（含 `emissiveFactor`）
- **节点层级与可动轴心**：
  - `Vanguard_01_Root`
    - `Head`（弧形目镜、顶部脊条、额前微气口、耳部圆鼓、波纹颈套与颈部液压杆）
    - `Torso`（两段式倒角胸舱甲与接缝条、带百叶格栅的内凹胸进气口、三段弧形腹甲与腰部液压杆、U 型装甲领）
    - `Backpack`（八角倒角 9 片散热百叶主舱、带细 `X` 标记的左右卡其副仓、双倾角回转喷口、左背双天线）
    - `Pelvis`（六棱渐缩护裆、后裙甲脊条、斜向围腰裙甲）
    - `Arm_L` / `Arm_R` → `Elbow_L` / `Elbow_R`（前屈 32°）→ `Gatling_L` / `Gatling_R` → `Gatling_Barrels_L` / `Gatling_Barrels_R`（独立旋转轴心，六管加粗中空回转炮管）
    - `Leg_L` / `Leg_R`（外八大腿、回转带螺栓膝鼓、卡其护膝、硬朗小腿护胫、外露后侧机械脊与双液压杆、回转踝鼓、分趾重装靴）

## 复现与快速预览

```bash
# 完整重建 + 导出 .blend/.glb + 全套验收渲染
blender --background --python assets/vanguard-01/build_vanguard_01.py

# 快速预览渲染 / 仅重建与导出
blender --background --python assets/vanguard-01/build_vanguard_01.py -- --fast
blender --background --python assets/vanguard-01/build_vanguard_01.py -- --skip-renders
```

## 已知微小备注（供 Codex 核对）

- 左肩 `Shoulder_Pauldron_L` 正面 `07` 喷漆直贴的底边略微与下沿裙边饰条 `Shoulder_SkirtLip_L_F` 重叠（约底部 8%），正面与 3/4 视角识别清晰、无拉伸或双贴；如希望 `07` 完整露在饰条上方，可将 `assign_planar_uv` 的 `center_filter` 下界从 `-0.08` 收至 `-0.06` 并微调 `pad`。
