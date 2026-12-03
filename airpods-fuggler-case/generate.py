#!/usr/bin/env python3
"""
AirPods Pro 3 ケースカバー — Fuggler オマージュ（参考画像: クリーム色の毛玉＋赤い口にガタガタ歯）

ケース実寸（Apple 公式）: 47.2(高) x 62.2(幅) x 21.8(奥行) mm
フタが開くので、カバーは「上あご(フタ側)」と「下あご(本体側)」の2パーツ。
2つの継ぎ目が口の真ん中を通る。口の中は赤い"へこみ"で、上下にガタガタの歯。

座標: x=左右(幅) / y=奥行(手前=顔=-y, 背中=+y) / z=上下(高さ)。原点=ケースの中心。
手法: 符号付き距離場(SDF)で形を作って marching cubes でメッシュ化。

使い方:  python3 generate.py [解像度mm=0.3]
出力  :  out/ に STL / GLB
"""
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage
from skimage import measure

RES = float(sys.argv[1]) if len(sys.argv) > 1 else 0.3
OUT = Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------------- パラメータ
CASE_W, CASE_H, CASE_D = 62.2, 47.2, 21.8   # 公式寸法
HX, HY, HZ = CASE_W / 2, CASE_D / 2, CASE_H / 2
CASE_R = 9.0      # ケースの角丸（推定。要調整）
CLEAR = 0.25      # ケースとの隙間。きつければ 0.35、ゆるければ 0.15
WALL = 3.0        # カバーの肉厚
SEAM = 8.0        # フタの継ぎ目の高さ z（推定。要調整）
GAP = 0.6         # 継ぎ目の隙間の半分（手前側）
HINGE_OPEN = 5.0  # 背中側でフタが回るために広げる量
USBC_HALF = (9.0, 5.0)   # 下面の充電口の穴 (x半幅, y半幅)
LED_Z = SEAM - 12.5      # LED の窓の高さ（推定。おへそ位置）
BTN_Z = -6.0             # 背面ボタンの高さ（推定）

# 口（楕円）
MOUTH_A, MOUTH_B = 18.5, 7.2     # 半幅 x / 半高 z
MOUTH_DEPTH = 1.5                # 表面からのへこみ量（残る壁 = WALL-1.5 = 1.5mm）

# 下あご前面のレリーフ（Photo Relief Maker で作った Fuggler の切り抜き 21.75x28.35x6.95mm）
RELIEF_STL = Path(__file__).parent / "assets" / "relief_cutout_22x28mm.stl"
RELIEF_SCALE = 0.55          # 平面方向の縮尺（下あご前面の空きが約16mm。LED窓に当たらない上限）
RELIEF_ZSCALE = 0.55         # 盛り上がり方向の縮尺（元6.95mm → 約3.8mm）
RELIEF_CENTER = (0.0, -14.6) # バッジ中心 (x, z)。LED窓(z=-4.5)の下、充電口の上

# 色（GLB プレビュー用 / 参考画像に合わせたクリーム＋赤い口）
COL = dict(body=(236, 222, 178), hair=(214, 190, 142), mouth=(200, 72, 82),
           teeth=(246, 240, 218), eyes=(255, 255, 255), pupils=(24, 20, 20),
           ring=(140, 88, 52), badge=(236, 222, 178))

# ---------------------------------------------------------------- グリッド
def axis(lo, hi):
    return np.arange(lo, hi + RES / 2, RES, dtype=np.float32)

xs, ys, zs = axis(-40, 40), axis(-23, 21), axis(-33, 40)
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


def ellipse_d(x, z, scale=1.0):
    """口の楕円までのおおよその符号付き距離（内側が負）。scale で楕円を拡大縮小"""
    a, b = MOUTH_A * scale, MOUTH_B * scale
    e = np.sqrt((x / a) ** 2 + ((z - SEAM) / b) ** 2)
    g = np.sqrt((x / a ** 2) ** 2 + ((z - SEAM) / b ** 2) ** 2) / np.maximum(e, 1e-6)
    return (e - 1.0) / np.maximum(g, 1e-6)


# ---------------------------------------------------------------- 外形（まるっと毛玉）
OUT_H = (HX + CLEAR + WALL, HY + CLEAR + WALL, HZ + CLEAR + WALL)
OUT_R = 13.0                    # 角丸を大きめにして毛玉っぽく
FRONT_Y = -OUT_H[1]
BACK_Y = OUT_H[1]
FLOOR_Y = FRONT_Y + MOUTH_DEPTH  # 口の中の床（平ら）

outer = sd_roundbox(X, Y, Z, (0, 0, 0), OUT_H, OUT_R)
lump = 0.45 * np.sin(0.35 * X + 1.3) * np.sin(0.42 * Z + 0.4 * Y + 0.7)
lump += 0.25 * np.sin(0.23 * Y + 0.5 * X) * np.sin(0.31 * Z + 2.0)
fur = 0.18 * np.sin(2.1 * X + 0.7 * Z) * np.sin(1.9 * Y + 1.3 * X) * np.sin(2.3 * Z + 0.4 * Y)
outer = outer + lump + fur
del lump, fur

cavity = sd_roundbox(X, Y, Z, (0, 0, 0), (HX + CLEAR, HY + CLEAR, HZ + CLEAR), CASE_R + CLEAR)
shell = np.maximum(outer, -cavity)
del outer

# 継ぎ目の口（手前は細く、背中側は広げてフタが回れるように）
t = np.clip(Y / BACK_Y, 0, 1)
gap_h = GAP + HINGE_OPEN * t * t * (3 - 2 * t)
shell = np.maximum(shell, gap_h - np.abs(Z - SEAM))
del t, gap_h

# ---------------------------------------------------------------- 口のへこみ（赤い口の中）
sl, x, y, z = sub((-MOUTH_A - 3, MOUTH_A + 3), (-20, -10), (SEAM - MOUTH_B - 3, SEAM + MOUTH_B + 3))
recess = np.maximum(ellipse_d(x, z), y - FLOOR_Y)
shell[sl] = np.maximum(shell[sl], -recess)

# ---------------------------------------------------------------- 穴
sl, x, y, z = sub((-12, 12), (-8, 8), (-33, -18))
hole = sd_roundbox(x, y, z, (0, 0, -26), (USBC_HALF[0], USBC_HALF[1], 6.0), 3.0)
shell[sl] = np.maximum(shell[sl], -hole)
sl, x, y, z = sub((-4, 4), (-20, -6), (LED_Z - 4, LED_Z + 4))
hole = np.sqrt(x ** 2 + (z - LED_Z) ** 2) - 1.6
shell[sl] = np.maximum(shell[sl], -hole + 0 * y)
sl, x, y, z = sub((-6, 6), (6, 20), (BTN_Z - 6, BTN_Z + 6))
hole = np.sqrt(x ** 2 + (z - BTN_Z) ** 2) - 4.2
shell[sl] = np.maximum(shell[sl], -hole + 0 * y)

S_up = np.maximum(shell, SEAM - Z)   # 上あご
S_lo = np.maximum(shell, Z - SEAM)   # 下あご
del shell

# ---------------------------------------------------------------- 口のふち（縫い目っぽい盛り上がり）
RIDGE = new_field()
sl, x, y, z = sub((-MOUTH_A - 6, MOUTH_A + 6), (-20, -10), (SEAM - MOUTH_B - 6, SEAM + MOUTH_B + 6))
d_edge = ellipse_d(x, z, 1.10)
put(RIDGE, sl, np.sqrt(d_edge ** 2 + (y - (FRONT_Y + 0.1)) ** 2) - 0.95)
# 継ぎ目をまたいで上下がくっつかないよう、継ぎ目の近くは切る
RIDGE_UP = np.maximum(RIDGE, (SEAM + 1.2) - Z)
RIDGE_LO = np.maximum(RIDGE, Z - (SEAM - 1.2))
del RIDGE

# ---------------------------------------------------------------- 歯（口の中の床に生える。ガタガタ）
TOOTH_Y = (-15.3, -11.9)   # 前後。床(-12.65)に0.75mm刺さる
T_up, T_lo = new_field(), new_field()


def mouth_half_h(x_edge):
    return MOUTH_B * np.sqrt(max(1 - (x_edge / MOUTH_A) ** 2, 0.0))


def tooth(field, x0, w, z_tip, z_far, tilt):
    zc, hh = (z_tip + z_far) / 2, abs(z_far - z_tip) / 2
    sl, x, y, z = sub((x0 - 8, x0 + 8), (-20, -10), (min(z_tip, z_far) - 4, max(z_tip, z_far) + 4))
    a = np.deg2rad(tilt)
    lx = np.cos(a) * (x - x0) - np.sin(a) * (z - zc)
    lz = np.sin(a) * (x - x0) + np.cos(a) * (z - zc)
    put(field, sl, sd_roundbox(lx, y, lz, (0, sum(TOOTH_Y) / 2, 0), (w / 2, (TOOTH_Y[1] - TOOTH_Y[0]) / 2, hh), 1.1))


# (x, 幅, 継ぎ目からの先端距離, 傾き°)  上は4本、下は5本。大きさも向きもバラバラ。
UP_TEETH = [(-9.9, 5.4, 1.3, 5), (-3.3, 5.5, 1.9, -4), (3.3, 5.0, 1.2, 3), (9.9, 5.4, 2.2, -7)]
LO_TEETH = [(-12.0, 4.2, 1.6, -5), (-6.0, 4.6, 1.2, 4), (0.0, 4.3, 2.4, -3), (6.0, 4.5, 1.4, 6), (12.0, 4.0, 2.0, -4)]
for x0, w, tip, tilt in UP_TEETH:
    far = SEAM + 0.88 * mouth_half_h(abs(x0) + w / 2)
    tooth(T_up, x0, w, SEAM + tip, far, tilt)
for x0, w, tip, tilt in LO_TEETH:
    far = SEAM - 0.88 * mouth_half_h(abs(x0) + w / 2)
    tooth(T_lo, x0, w, SEAM - tip, far, tilt)

# ---------------------------------------------------------------- 目（離れ目・大きな黒目・ハイライト付き）
EYES = [  # 中心, 半径, 黒目の半径, 黒目の向き
    ((-11.5, -12.0, SEAM + 12.2), 5.4, 3.2, (0.38, -0.90, -0.18)),
    ((11.0, -12.0, SEAM + 11.8), 5.0, 3.0, (0.30, -0.92, -0.22)),
]
E_white, E_pupil = new_field(), new_field()
for c, r, pr, d in EYES:
    d = np.array(d) / np.linalg.norm(d)
    sl, x, y, z = sub((c[0] - r - 2, c[0] + r + 2), (c[1] - r - 2, c[1] + r + 2), (c[2] - r - 2, c[2] + r + 2))
    put(E_white, sl, np.sqrt((x - c[0]) ** 2 + (y - c[1]) ** 2 + (z - c[2]) ** 2) - r)
    pc = np.array(c) + d * (r - 1.4)
    put(E_pupil, sl, np.sqrt((x - pc[0]) ** 2 + (y - pc[1]) ** 2 + (z - pc[2]) ** 2) - pr)
    hl = pc + d * (pr * 0.72) + np.array([-1.0, 0.0, 1.2])     # きらっとハイライト
    put(E_white, sl, np.sqrt((x - hl[0]) ** 2 + (y - hl[1]) ** 2 + (z - hl[2]) ** 2) - 0.95)

# ---------------------------------------------------------------- 頭のツンツン毛
HAIR = new_field()
rng = np.random.default_rng(7)
TOP_Z = OUT_H[2] - 1.6      # 毛の根もと（壁の中に埋める）


def spike(bx, by, ang, lean, length, r0, r1, bend):
    a, l = np.deg2rad(ang), np.deg2rad(lean)
    dirv = np.array([np.sin(a) * np.cos(l), np.sin(l), np.cos(a) * np.cos(l)])
    sx = 1.0 if ang >= 0 else -1.0
    pts, rad = [], []
    for tt in np.linspace(0, 1, 6):
        p = np.array([bx, by, TOP_Z]) + dirv * length * tt + np.array([sx * bend * length * tt ** 2, 0, -0.8 * bend * length * tt ** 2])
        pts.append(p)
        rad.append(r0 + (r1 - r0) * tt)
    pts = np.array(pts)
    lo, hi = pts.min(0) - 3, pts.max(0) + 3
    sl, x, y, z = sub((lo[0], hi[0]), (lo[1], hi[1]), (lo[2], hi[2]))
    best = None
    for i in range(len(pts) - 1):
        a_, b_ = pts[i], pts[i + 1]
        ab = b_ - a_
        t_ = np.clip(((x - a_[0]) * ab[0] + (y - a_[1]) * ab[1] + (z - a_[2]) * ab[2]) / (ab @ ab), 0, 1)
        dist = np.sqrt((x - a_[0] - t_ * ab[0]) ** 2 + (y - a_[1] - t_ * ab[1]) ** 2 + (z - a_[2] - t_ * ab[2]) ** 2)
        dist = dist - (rad[i] + (rad[i + 1] - rad[i]) * t_)
        best = dist if best is None else np.minimum(best, dist)
    put(HAIR, sl, best)


for xi in np.linspace(-9, 9, 11):
    ang = xi / 9 * 42 + rng.uniform(-6, 6)
    spike(xi, rng.uniform(-2.5, 2.5), ang, rng.uniform(-10, 10),
          (8.5 + rng.uniform(0, 4.0)) * (1 - 0.25 * abs(xi) / 9), 1.5, 0.45, rng.uniform(0.18, 0.4))

# ---------------------------------------------------------------- 背面ボタン周りの縁（ボタン風）
RING = new_field()
sl, x, y, z = sub((-9, 9), (8, 20), (BTN_Z - 9, BTN_Z + 9))
rho = np.sqrt(x ** 2 + (z - BTN_Z) ** 2)
put(RING, sl, np.sqrt((rho - 6.0) ** 2 + (y - (BACK_Y - 0.2)) ** 2) - 1.3)


# ---------------------------------------------------------------- 下あご前面のレリーフバッジ
RELIEF = new_field()
BACKING = new_field()
BASE_Y = FRONT_Y + 0.3     # レリーフ裏面(w=0)の面。ここから手前(-y)へ盛り上がる


def build_relief():
    from scipy.ndimage import map_coordinates
    m = trimesh.load(RELIEF_STL)
    pitch, pad = 0.15, 12
    vg = m.voxelized(pitch).fill()
    occ = np.pad(vg.matrix, pad)
    sdf = (ndimage.distance_transform_edt(~occ) - ndimage.distance_transform_edt(occ)) * pitch
    fp = occ.any(axis=2)
    sdf2 = (ndimage.distance_transform_edt(~fp) - ndimage.distance_transform_edt(fp)) * pitch
    origin = vg.transform[:3, 3] - pad * pitch           # インデックス(0,0,0)の位置
    uc, vc = m.bounds[:, 0].mean(), m.bounds[:, 1].mean()
    hw, hh = m.extents[0] * RELIEF_SCALE / 2, m.extents[1] * RELIEF_SCALE / 2
    cx, cz = RELIEF_CENTER
    sl, x, y, z = sub((cx - hw - 3, cx + hw + 3), (-20, -10), (cz - hh - 3, cz + hh + 3))
    x, y, z = np.broadcast_arrays(x, y, z)
    u = (x - cx) / RELIEF_SCALE + uc
    v = (z - cz) / RELIEF_SCALE + vc
    w = (BASE_Y - y) / RELIEF_ZSCALE
    idx = lambda val, o: (val - o) / pitch
    d3 = map_coordinates(sdf, [idx(u, origin[0]), idx(v, origin[1]), idx(w, origin[2])], order=1, mode="nearest")
    d2 = map_coordinates(sdf2, [idx(u, origin[0]), idx(v, origin[1])], order=1, mode="nearest")
    put(RELIEF, sl, (d3 * min(RELIEF_SCALE, RELIEF_ZSCALE)).astype(np.float32))
    # 裏打ち: バッジの輪郭を壁の中まで押し出して、曲面でも浮かないようにする
    back = np.maximum(d2 * RELIEF_SCALE, np.maximum((BASE_Y - 0.15) - y, y - (-11.4)))
    put(BACKING, sl, back.astype(np.float32))
    print(f"  relief badge: {m.extents[0]*RELIEF_SCALE:.1f} x {m.extents[1]*RELIEF_SCALE:.1f} mm, raised {m.extents[2]*RELIEF_ZSCALE:.1f} mm")


build_relief()

# ---------------------------------------------------------------- 合成してメッシュ化
BLEND = 0.9
up_feats = np.minimum.reduce([T_up, E_white, E_pupil, HAIR, RIDGE_UP])
lo_feats = np.minimum.reduce([T_lo, RING, RIDGE_LO, RELIEF, BACKING])
fused = np.minimum(smin(S_up, up_feats, BLEND), smin(S_lo, lo_feats, BLEND))
# 目などがケースの空洞に食い込まないよう、最後に空洞でくり抜く
fused = np.maximum(fused, -cavity)
E_white = np.maximum(E_white, -cavity)
E_pupil = np.maximum(E_pupil, -cavity)
HAIR = np.maximum(HAIR, -cavity)

# 赤い口の中の"はめ込み"（多色プリント用。へこみを埋める薄板。継ぎ目は切る）
MOUTH = new_field()
sl, x, y, z = sub((-MOUTH_A - 3, MOUTH_A + 3), (-20, -10), (SEAM - MOUTH_B - 3, SEAM + MOUTH_B + 3))
inlay = np.maximum(ellipse_d(x, z), np.maximum((FRONT_Y + 0.4) - y, y - (FLOOR_Y + 0.05)))
put(MOUTH, sl, np.maximum(inlay, GAP - np.abs(z - SEAM)))


def to_mesh(field, name):
    v, f, _, _ = measure.marching_cubes(field, 0.0, spacing=(RES, RES, RES))
    v = v + np.array([xs[0], ys[0], zs[0]])
    m = trimesh.Trimesh(v, f, process=True)
    # グリッド由来の数面だけの微小な破片を捨てる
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

# 色分けパーツ（多色プリント / Blender 用）
parts = {
    "body_upper": (np.minimum(S_up, RIDGE_UP), "body"), "body_lower": (np.minimum.reduce([S_lo, RIDGE_LO, BACKING]), "body"),
    "relief_badge": (np.maximum(RELIEF, -cavity), "badge"),
    "hair": (HAIR, "hair"), "mouth_inlay": (MOUTH, "mouth"),
    "teeth": (np.minimum(T_up, T_lo), "teeth"), "eyes": (E_white, "eyes"),
    "pupils": (E_pupil, "pupils"), "button_ring": (RING, "ring"),
}
scene = trimesh.Scene()
(OUT / "parts").mkdir(exist_ok=True)
for old in (OUT / "parts").glob("*.stl"):
    old.unlink()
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
bb = trimesh.util.concatenate([upper, lower]).bounds
print(f"  全体サイズ: {np.round(bb[1]-bb[0], 1)} mm (x,y,z)")
for n, m in (("upper", upper), ("lower", lower)):
    assert m.is_watertight, f"{n} is not watertight"
print("done ->", OUT)
