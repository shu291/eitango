#!/usr/bin/env python3
"""
AirPods Pro 3 ケースカバー — Fuggler レリーフ版

assets/relief_cutout_22x28mm.stl（Photo Relief Maker の Fuggler 切り抜き 21.75 x 28.35 x 6.95mm）を
**原寸のまま**ケース前面の主役にする。レリーフの「口」の高さをケースのフタの継ぎ目に合わせてあるので、
フタを開けるとレリーフの口が開く。

構成: 上あご(フタ側) と 下あご(本体側) の2パーツ。カバー本体はなめらかな面（レリーフを見せるため）。
ケース実寸（Apple 公式）: 47.2(高) x 62.2(幅) x 21.8(奥行) mm

座標: x=左右 / y=奥行(手前=顔=-y, 背中=+y) / z=上下。原点=ケースの中心。
手法: 符号付き距離場(SDF) + marching cubes。

使い方:  python3 generate.py [解像度mm=0.25]      # 細部を出すなら 0.2（遅い・ファイル大）
"""
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage
from scipy.ndimage import map_coordinates
from skimage import measure

RES = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
HERE = Path(__file__).parent
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------------- パラメータ
CASE_W, CASE_H, CASE_D = 62.2, 47.2, 21.8   # 公式寸法
HX, HY, HZ = CASE_W / 2, CASE_D / 2, CASE_H / 2
CASE_R = 9.0      # ケースの角丸（推定。要調整）
CLEAR = 0.25      # ケースとの隙間。きつければ 0.35、ゆるければ 0.15
WALL = 3.0        # 前後左右の肉厚
SEAM = 8.0        # フタの継ぎ目の高さ z（推定。要調整）
GAP = 0.6         # 継ぎ目の隙間の半分（手前側）
HINGE_OPEN = 5.0  # 背中側でフタが回るために広げる量
OUT_R = 8.0       # カバー外形の角丸（小さいほど前面が広く平ら）
TOP_EXTRA = 3.5   # フタ側を高くする量。レリーフの毛の先端まで平らな面に収めるため
USBC_HALF = (9.0, 5.0)   # 下面の充電口の穴 (x半幅, y半幅)
LED_Z = SEAM - 11.5      # LED の窓の高さ（推定。レリーフの下端より下）
BTN_Z = -6.0             # 背面ボタンの穴の高さ（推定）

# レリーフ
RELIEF_STL = HERE / "assets" / "relief_cutout_22x28mm.stl"
RELIEF_SCALE = 1.0       # 平面方向（1.0 = 原寸 21.75 x 28.35mm）
RELIEF_ZSCALE = 0.8      # 盛り上がり方向。元の土台3〜5mm＋細部が最大6.95mm
RELIEF_W0 = 1.6          # 元データの高さ w=1.6mm の所をカバー表面に合わせる（輪郭が約1mm立つ）
RELIEF_MOUTH_V = 8.85    # レリーフ下端から口の中心までの距離(mm)。ここを継ぎ目に合わせる

COL = dict(body=(236, 222, 178), relief=(236, 222, 178))

# ---------------------------------------------------------------- グリッド
def axis(lo, hi):
    return np.arange(lo, hi + RES / 2, RES, dtype=np.float32)

xs, ys, zs = axis(-40, 40), axis(-23, 21), axis(-33, 42)
SHAPE = (len(xs), len(ys), len(zs))
X, Y, Z = xs[:, None, None], ys[None, :, None], zs[None, None, :]
print(f"grid {SHAPE}  ({np.prod(SHAPE)/1e6:.1f}M voxels, res {RES} mm)")


def sub(xr, yr, zr):
    def sl(a, lo, hi):
        i0 = max(int(np.floor((lo - a[0]) / RES)), 0)
        i1 = min(int(np.ceil((hi - a[0]) / RES)) + 1, len(a))
        return slice(i0, i1)
    sx, sy, sz = sl(xs, *xr), sl(ys, *yr), sl(zs, *zr)
    return (sx, sy, sz), xs[sx][:, None, None], ys[sy][None, :, None], zs[sz][None, None, :]


def new_field():
    return np.full(SHAPE, 50.0, np.float32)


def sd_roundbox(x, y, z, c, h, r):
    q = [np.abs(a - ci) - (hi - r) for a, ci, hi in zip((x, y, z), c, h)]
    out = np.sqrt(sum(np.maximum(v, 0) ** 2 for v in q))
    ins = np.minimum(np.maximum(np.maximum(q[0], q[1]), q[2]), 0)
    return out + ins - r


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def put(field, sl, val):
    field[sl] = np.minimum(field[sl], val)


# ---------------------------------------------------------------- カバー外形
OUT_H = (HX + CLEAR + WALL, HY + CLEAR + WALL, HZ + CLEAR + WALL + TOP_EXTRA / 2)
FRONT_Y, BACK_Y = -OUT_H[1], OUT_H[1]

outer = sd_roundbox(X, Y, Z, (0, 0, TOP_EXTRA / 2), OUT_H, OUT_R)
cavity = sd_roundbox(X, Y, Z, (0, 0, 0), (HX + CLEAR, HY + CLEAR, HZ + CLEAR), CASE_R + CLEAR)
shell = np.maximum(outer, -cavity)
del outer

# 継ぎ目（手前は細く、背中側は広げてフタが回れるように）
t = np.clip(Y / BACK_Y, 0, 1)
shell = np.maximum(shell, (GAP + HINGE_OPEN * t * t * (3 - 2 * t)) - np.abs(Z - SEAM))
del t

# 穴
sl, x, y, z = sub((-12, 12), (-8, 8), (-33, -18))
shell[sl] = np.maximum(shell[sl], -sd_roundbox(x, y, z, (0, 0, -26), (USBC_HALF[0], USBC_HALF[1], 6.0), 3.0))
sl, x, y, z = sub((-4, 4), (-20, -6), (LED_Z - 4, LED_Z + 4))
shell[sl] = np.maximum(shell[sl], -(np.sqrt(x ** 2 + (z - LED_Z) ** 2) - 1.6) + 0 * y)
sl, x, y, z = sub((-6, 6), (6, 20), (BTN_Z - 6, BTN_Z + 6))
shell[sl] = np.maximum(shell[sl], -(np.sqrt(x ** 2 + (z - BTN_Z) ** 2) - 4.2) + 0 * y)

S_up = np.maximum(shell, SEAM - Z)   # 上あご（フタ側）
S_lo = np.maximum(shell, Z - SEAM)   # 下あご（本体側）
del shell

# ---------------------------------------------------------------- レリーフ（原寸・口を継ぎ目に合わせる）
RELIEF, BACKING = new_field(), new_field()


def build_relief():
    m = trimesh.load(RELIEF_STL)
    pitch, pad = 0.15, 12
    vg = m.voxelized(pitch).fill()
    occ = np.pad(vg.matrix, pad)
    sdf3 = (ndimage.distance_transform_edt(~occ) - ndimage.distance_transform_edt(occ)) * pitch
    fp = occ.any(axis=2)
    sdf2 = (ndimage.distance_transform_edt(~fp) - ndimage.distance_transform_edt(fp)) * pitch
    origin = vg.transform[:3, 3] - pad * pitch
    s, zs_ = RELIEF_SCALE, RELIEF_ZSCALE
    uc, vb, H = m.bounds[:, 0].mean(), m.bounds[0, 1], m.extents[1]
    vc = vb + H / 2
    bottom_z = SEAM - RELIEF_MOUTH_V * s
    cz = bottom_z + H * s / 2
    hw = m.extents[0] * s / 2
    sl, x, y, z = sub((-hw - 3, hw + 3), (-22, -10), (bottom_z - 3, bottom_z + H * s + 3))
    x, y, z = np.broadcast_arrays(x, y, z)
    u = x / s + uc
    v = (z - cz) / s + vc
    w = RELIEF_W0 - (y - FRONT_Y) / zs_
    idx = lambda val, o: (val - o) / pitch
    d3 = map_coordinates(sdf3, [idx(u, origin[0]), idx(v, origin[1]), idx(w, origin[2])], order=1, mode="nearest")
    d2 = map_coordinates(sdf2, [idx(u, origin[0]), idx(v, origin[1])], order=1, mode="nearest")
    slit = GAP - np.abs(z - SEAM)                       # 継ぎ目の隙間はレリーフも貫通させる（口が開く）
    y_back = FRONT_Y + RELIEF_W0 * zs_                  # レリーフ裏面(w=0)の位置
    back = np.maximum(d2 * s, np.maximum((y_back - 0.15) - y, y - (-11.4)))   # 輪郭を壁の中まで押し出す裏打ち
    put(RELIEF, sl, np.maximum(d3 * min(s, zs_), slit).astype(np.float32))
    put(BACKING, sl, np.maximum(back, slit).astype(np.float32))
    print(f"  relief: {m.extents[0]*s:.1f} x {H*s:.1f} mm, z {bottom_z:.1f} .. {bottom_z + H*s:.1f} (継ぎ目 z={SEAM}), "
          f"surface-raise 輪郭 {RELIEF_W0*zs_:.1f}→最大 {(m.extents[2]-RELIEF_W0)*zs_:.1f} mm")
    return bottom_z + H * s


relief_top = build_relief()
assert relief_top < HZ + CLEAR + WALL + TOP_EXTRA, "レリーフの先端がカバーの天面を超えている"

# ---------------------------------------------------------------- 合成してメッシュ化
FEAT = np.minimum(RELIEF, BACKING)
fused = np.minimum(smin(S_up, np.maximum(FEAT, SEAM - Z), 0.4), smin(S_lo, np.maximum(FEAT, Z - SEAM), 0.4))
fused = np.maximum(fused, -cavity)          # ケースの空洞には入れない


def to_mesh(field, name):
    v, f, _, _ = measure.marching_cubes(field, 0.0, spacing=(RES, RES, RES))
    v = v + np.array([xs[0], ys[0], zs[0]])
    m = trimesh.Trimesh(v, f, process=True)
    keep = [c for c in m.split(only_watertight=False) if len(c.faces) >= 50]
    m = trimesh.util.concatenate(keep) if len(keep) > 1 else keep[0]
    m.fix_normals()
    print(f"  {name:12s} faces={len(m.faces):>8,}  watertight={m.is_watertight}  vol={m.volume/1000:.1f} cm3")
    return m


print("meshing...")
mesh_all = to_mesh(fused, "fused")
comps = sorted(mesh_all.split(only_watertight=False), key=lambda m: -len(m.faces))
print(f"  components: {[len(c.faces) for c in comps]}")
assert len(comps) == 2, "上あごと下あごが分離していない／余計な破片がある"
upper = max(comps, key=lambda m: m.centroid[2])
lower = min(comps, key=lambda m: m.centroid[2])
upper.export(OUT / "fuggler_case_upper_lid.stl")
lower.export(OUT / "fuggler_case_lower_body.stl")

# 色分け用パーツ（多色プリント / Blender 用）
parts = {
    "body_upper": (np.minimum(S_up, BACKING), "body"),
    "body_lower": (np.minimum(S_lo, BACKING), "body"),
    "relief": (np.maximum(RELIEF, -cavity), "relief"),
}
scene = trimesh.Scene()
(OUT / "parts").mkdir(exist_ok=True)
for name, (fld, ck) in parts.items():
    m = to_mesh(fld, name)
    m.export(OUT / "parts" / f"{name}.stl")
    m.visual.vertex_colors = np.tile(np.array(COL[ck] + (255,), np.uint8), (len(m.vertices), 1))
    scene.add_geometry(m, node_name=name)
scene.export(OUT / "fuggler_case_preview.glb")

# ---------------------------------------------------------------- 検証
print("verify...")
case_sdf = sd_roundbox(X, Y, Z, (0, 0, 0), (HX, HY, HZ), CASE_R)
overlap = int(np.count_nonzero((fused < 0) & (case_sdf < 0)))
print(f"  ケース本体とカバーの干渉ボクセル数: {overlap}  (0 なら食い込みなし)")
assert overlap == 0
for n, m in (("upper", upper), ("lower", lower)):
    assert m.is_watertight, f"{n} is not watertight"
    print(f"  {n}: size {np.round(m.extents, 1)} mm")
print("done ->", OUT)
