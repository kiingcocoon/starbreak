# 一号机「先锋」Vanguard-01 · Blender 模型与验收交付

依据三视图原图 [`docs/icarus/art/vanguard-01.png`](../../docs/icarus/art/vanguard-01.png) 使用 Blender 4.0.2 程序化重建的重装橙黑双转管机炮机型。

## 交付文件

- `build_vanguard_01.py` — 可复现 Blender 4.0+ 建模、材质、导出与渲染脚本
- `vanguard-01.blend` — Blender 源文件（含 `Vanguard_01` 模型集合与 `Studio` 灯光/相机集合）
- `vanguard-01.glb` — Three.js / WebGL 实机可用 glTF 2.0 二进制模型（仅导出 `Vanguard_01`，不含灯光与地板）
- `renders/vanguard-01-orthographic-sheet.png` — 同尺度正、侧、背正交三视图拼图
- `renders/vanguard-01-front.png` / `vanguard-01-side.png` / `renders/vanguard-01-back.png` — 独立正交单视图
- `renders/vanguard-01-rear-launch.png` — 背后出击机位（3/4 背后斜上方透视视角）

## 模型规格（供 Codex 核对与实机联调）

- **坐标系与尺度**：
  - Blender 场景：`+Z` 朝上，`-Y` 朝前，`+X` 为机体左侧；双脚脚底严格贴合 `Z = 0.0`。
  - `.glb` 导出：`export_yup=True`（Three.js 标准 Y-up，`+Z` 朝前，脚底 `Y = 0.0`）。
  - 机身高度：头顶约 `1.95 m`（含左侧双天线总高约 `2.09 m`），宽肩厚胸重装比例。
- **面数**：约 7.7k 顶点 / 14.8k 三角面（移动端友好，已含倒角与独立关节）。
- **核心识别特征**：
  - 宽肩厚胸橙黑涂装、青色横向发光目镜（`Mat_Visor_Cyan`）
  - 左肩甲前/外双面 `07` 白色喷漆肩标（`Stencil_07_Front` / `Stencil_07_Side`）
  - 左背双天线（外高内低，橙色尖端）
  - 双臂前倾六管转管机炮（`Gatling_Barrels_L` / `Gatling_Barrels_R` 独立空物体轴心，可直接绕局部 Z 轴旋转）
  - 背部重装推进器包：中央 7 片横向散热格栅 + 左右卡其色副仓面板 + 下方双倾角圆形喷口（内嵌暖橙色核心发光 `Mat_Thruster_Core`）
  - 膝部上方卡其色护板 + 深灰重装甲护膝 + 宽厚双趾重装靴
- **节点层级（便于程序动画）**：
  - `Vanguard_01_Root`
    - `Head`
    - `Torso`
    - `Backpack`（含 `Pack_Thruster_L` / `Pack_Thruster_R`、`Pack_Antennas_L`）
    - `Pelvis`
    - `Arm_L` / `Arm_R` → `Elbow_L` / `Elbow_R` → `Gatling_L` / `Gatling_R` → `Gatling_Barrels_L` / `Gatling_Barrels_R`
    - `Leg_L` / `Leg_R`

## 复现与微调命令

```bash
blender --background --python assets/vanguard-01/build_vanguard_01.py
```
