#!/usr/bin/env python3
"""
AirPods Pro 3 ケースカバー — Fuggler オマージュ

ケース実寸（Apple 公式）: 47.2(高) x 62.2(幅) x 21.8(奥行) mm
フタが開くので、カバーは「上あご(フタ側)」と「下あご(本体側)」の2パーツ。
2つの継ぎ目がそのまま Fuggler の口になる。歯はガタガタ、目は大きさも向きもちぐはぐ。

座標: x=左右(幅) / y=奥行(手前=顔=-y, 背中=+y) / z=上下(高さ)。原点=ケースの中心。
手法: 符号付き距離場(SDF)で形を作って marching cubes でメッシュ化。

使い方:  python3 generate.py [解像度mm=0.3]
出力  :  out/ に STL / GLB
"""
import sys
from pathlib import Path

import numpy as np
import trimesh
from skimage import measure

RES = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3
OUT = Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------------- パラメータ
CASE_W, CASE_H, CASE_D = 62.2, 47.2, 21.8   # 公式寸法
HX, HY, HZ = CASE_W / 2, CASE_D / 2, CASE_H / 2
CASE_R = 9.0      # ケースの角丸（実測ではなく推定。要調整）
CLEAR = 0.25      # ケースとの隙間。きつければ 0.35、ゆるければ 0.15
WALL = 3.0        # カバーの肉厚
SEAM = 8.0        # フタの継ぎ目の高さ z（推定。要調整）
GAP = 0.6         # 継ぎ目の隙間の半分（手前側）
HINGE_OPEN = 5.0  # 背中側でフタが回るために広げる量
USBC_HALF = (9.0, 5.0)   # 下面の充電口の穴 (x半幅, y半幅)
LED_Z = SEAM - 9.0       # LED の窓の高さ（推定）
BTN_Z = -6.0             # 背面ボタンの高さ（推定）

# 色（GLB プレビュー用）
COL = dict(body=(242, 154, 46), teeth=(246, 238, 214), eyes=(255, 255, 255),
           pupils=(25, 20, 20), ring=(140, 88, 52))

# ---------------------------------------------------------------- グリッド
def axis(lo, hi):
    return np.arange(lo, hi + RES / 2, RES, dtype=np.float32)

xs, ys, zs = axis(-40, 40), axis(-23, 21), axis(-33, 35)
SHAPE = (len(xs), len(ys), len(zs))
X, Y, Z = xs[:, None, None], ys[None, :, None], zs[None, None, :]
print(f"grid {SHAPE}  ({np.prod(SHAPE)/1e6:.1f}M voxels, res {RES} mm)")


def sub(xr, yr, zr):
    """ワールド座標の範囲 → グリッドのスライスと局所座標"""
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


# ---------------------------------------------------------------- 外形（ぷにっとした塊）
OUT_H = (HX + CLEAR + WALL, HY + CLEAR + WALL, HZ + CLEAR + WALL)
OUT_R = CASE_R + CLEAR + WALL
FRONT_Y = -OUT_H[1]          # 顔の面
BACK_Y = OUT_H[1]

outer = sd_roundbox(X, Y, Z, (0, 0, 0), OUT_H, OUT_R)
# ぬいぐるみっぽい緩い凹凸 + 細かい毛足
lump = 0.45 * np.sin(0.35 * X + 1.3) * np.sin(0.42 * Z + 0.4 * Y + 0.7)
lump += 0.25 * np.sin(0.23 * Y + 0.5 * X) * np.sin(0.31 * Z + 2.0)
fur = 0.18 * np.sin(2.1 * X + 0.7 * Z) * np.sin(1.9 * Y + 1.3 * X) * np.sin(2.3 * Z + 0.4 * Y)
outer = outer + lump + fur
del lump, fur

# 頭のてっぺんのちょろ毛（上あごに付く）
for (tx, tz, tr) in [(-9, 27.3, 3.0), (-1.5, 28.0, 3.6), (7, 27.2, 2.7)]:
    sl, x, y, z = sub((tx - 8, tx + 8), (-8, 8), (tz - 8, tz + 8))
    ball = np.sqrt((x - tx) ** 2 + (y - 0) ** 2 + ((z - tz) / 1.25) ** 2) - tr
    outer[sl] = smin(outer[sl], ball, 2.5)

cavity = sd_roundbox(X, Y, Z, (0, 0, 0), (HX + CLEAR, HY + CLEAR, HZ + CLEAR), CASE_R + CLEAR)
shell = np.maximum(outer, -cavity)
del outer

# 継ぎ目の口（手前は細く、背中側は広げてフタが回れるように）
t = np.clip(Y / BACK_Y, 0, 1)
gap_h = GAP + HINGE_OPEN * t * t * (3 - 2 * t)
shell = np.maximum(shell, gap_h - np.abs(Z - SEAM))
del t, gap_h

# ---------------------------------------------------------------- 穴
# 充電口（下面）
sl, x, y, z = sub((-12, 12), (-8, 8), (-33, -18))
hole = sd_roundbox(x, y, z, (0, 0, -26), (USBC_HALF[0], USBC_HALF[1], 6.0), 3.0)
shell[sl] = np.maximum(shell[sl], -hole)
# LED の窓（手前）
sl, x, y, z = sub((-4, 4), (-20, -6), (LED_Z - 4, LED_Z + 4))
hole = np.sqrt(x ** 2 + (z - LED_Z) ** 2) - 1.6
shell[sl] = np.maximum(shell[sl], -hole + 0 * y)
# 背面ボタンの穴（Fuggler の「BUTT-on」）
sl, x, y, z = sub((-6, 6), (6, 20), (BTN_Z - 6, BTN_Z + 6))
hole = np.sqrt(x ** 2 + (z - BTN_Z) ** 2) - 4.2
shell[sl] = np.maximum(shell[sl], -hole + 0 * y)

S_up = np.maximum(shell, SEAM - Z)   # 上あご
S_lo = np.maximum(shell, Z - SEAM)   # 下あご
del shell

# ---------------------------------------------------------------- 歯
TOOTH_T = 1.6                  # 歯の厚みの半分
TOOTH_Y = (-18.6, -15.4)       # 歯の前後位置。壁の手前に浮かせ、根もとだけ壁に刺す
ROOT_Y = (-16.8, -12.6)
UP_END, LO_END = SEAM + 5.0, SEAM - 5.0   # 歯が顎に繋がる側の端

# x, 幅, 上の歯の先端(継ぎ目からの相対z), 下の歯の先端, 傾き(度)
# 先端 +0.4 / -0.4 の組は「食いしばり」。長い歯・欠けた歯でガタガタに。
COLUMNS = [
    (-21.5, 5.2, +0.4, -0.4, -4),
    (-14.5, 5.8, -5.0, None, 3),     # 上の出っ歯
    (-7.5, 5.0, +0.4, -0.4, 2),
    (0.0, 5.6, None, +4.5, -3),      # 上が欠けて、下が1本せり出す
    (7.0, 5.4, +0.4, None, 5),       # 下が欠けてる
    (14.0, 5.0, +0.4, -0.4, 4),
    (21.0, 4.8, -3.5, None, -5),
]

T_up, T_lo = new_field(), new_field()


def tooth(field, x0, w, z_tip, z_end, tilt, root_z):
    zc = (z_tip + z_end) / 2
    hh = abs(z_end - z_tip) / 2
    sl, x, y, z = sub((x0 - 9, x0 + 9), (-21, -10), (min(z_tip, z_end) - 4, max(z_tip, z_end) + 4))
    a = np.deg2rad(tilt)
    lx = np.cos(a) * (x - x0) - np.sin(a) * (z - zc)
    lz = np.sin(a) * (x - x0) + np.cos(a) * (z - zc)
    body = sd_roundbox(lx, y, lz, (0, sum(TOOTH_Y) / 2, 0), (w / 2, TOOTH_T, hh), 1.1)
    # 根もと（顎の壁に刺さる部分）
    rc = (root_z[0] + root_z[1]) / 2
    root = sd_roundbox(x - x0, y, z, (0, sum(ROOT_Y) / 2, rc),
                       (w / 2 - 0.7, (ROOT_Y[1] - ROOT_Y[0]) / 2, (root_z[1] - root_z[0]) / 2), 0.8)
    put(field, sl, np.minimum(body, root))


for x0, w, up, lo, tilt in COLUMNS:
    if up is not None:
        tooth(T_up, x0, w, SEAM + up, UP_END, tilt, (SEAM + 1.0, UP_END))
    if lo is not None:
        tooth(T_lo, x0, w, SEAM + lo, LO_END, tilt, (LO_END, SEAM - 1.0))

# ---------------------------------------------------------------- 目（大きさも向きもちぐはぐ）
EYES = [  # 中心, 半径, 黒目の向き
    ((-11.5, -11.6, SEAM + 11.6), 5.8, (0.30, -0.92, 0.25)),
    ((11.0, -11.8, SEAM + 11.2), 4.5, (-0.42, -0.88, -0.22)),
]
E_white, E_pupil = new_field(), new_field()
for c, r, d in EYES:
    d = np.array(d) / np.linalg.norm(d)
    sl, x, y, z = sub((c[0] - r - 2, c[0] + r + 2), (c[1] - r - 2, c[1] + r + 2), (c[2] - r - 2, c[2] + r + 2))
    put(E_white, sl, np.sqrt((x - c[0]) ** 2 + (y - c[1]) ** 2 + (z - c[2]) ** 2) - r)
    pc = np.array(c) + d * (r - 1.2)
    pr = 0.5 * r if r > 5 else 0.55 * r
    pr = max(pr, 2.4)
    put(E_pupil, sl, np.sqrt((x - pc[0]) ** 2 + (y - pc[1]) ** 2 + (z - pc[2]) ** 2) - pr)

# ---------------------------------------------------------------- 背面ボタン周りの縁（ボタン風）
RING = new_field()
sl, x, y, z = sub((-9, 9), (8, 20), (BTN_Z - 9, BTN_Z + 9))
rho = np.sqrt(x ** 2 + (z - BTN_Z) ** 2)
put(RING, sl, np.sqrt((rho - 6.0) ** 2 + (y - (BACK_Y - 0.2)) ** 2) - 1.3)

# ---------------------------------------------------------------- 合成してメッシュ化
BLEND = 0.9
up_feats = np.minimum(np.minimum(T_up, E_white), E_pupil)
lo_feats = np.minimum(T_lo, RING)
fused = np.minimum(smin(S_up, up_feats, BLEND), smin(S_lo, lo_feats, BLEND))
# 目の球などがケースの空洞に食い込まないよう、最後に空洞でくり抜く
fused = np.maximum(fused, -cavity)
E_white = np.maximum(E_white, -cavity)
E_pupil = np.maximum(E_pupil, -cavity)


def to_mesh(field, name):
    v, f, _, _ = measure.marching_cubes(field, 0.0, spacing=(RES, RES, RES))
    v = v + np.array([xs[0], ys[0], zs[0]])
    m = trimesh.Trimesh(v, f, process=True)
    m.fix_normals()
    print(f"  {name:12s} faces={len(m.faces):>8,}  watertight={m.is_watertight}  vol={m.volume/1000:.1f} cm3")
    return m


print("meshing...")
mesh_all = to_mesh(fused, "fused")
comps = mesh_all.split(only_watertight=False)
comps = sorted(comps, key=lambda m: -len(m.faces))
print(f"  components: {[len(c.faces) for c in comps]}")
assert len(comps) == 2, "上あごと下あごが分離していない／余計な破片がある"
upper = max(comps, key=lambda m: m.centroid[2])
lower = min(comps, key=lambda m: m.centroid[2])
upper.export(OUT / "fuggler_case_upper_lid.stl")
lower.export(OUT / "fuggler_case_lower_body.stl")

# 色分けパーツ（多色プリント / Blender 用）
parts = {
    "body_upper": (S_up, "body"), "body_lower": (S_lo, "body"),
    "teeth": (np.minimum(T_up, T_lo), "teeth"), "eyes": (E_white, "eyes"),
    "pupils": (E_pupil, "pupils"), "button_ring": (RING, "ring"),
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
bb = trimesh.util.concatenate([upper, lower]).bounds
print(f"  全体サイズ: {np.round(bb[1]-bb[0], 1)} mm (x,y,z)")
print(f"  上あご {np.round(upper.bounds[1]-upper.bounds[0],1)}  下あご {np.round(lower.bounds[1]-lower.bounds[0],1)}")
for n, m in (("upper", upper), ("lower", lower)):
    assert m.is_watertight, f"{n} is not watertight"
print("done ->", OUT)
