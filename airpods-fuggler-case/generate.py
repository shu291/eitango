#!/usr/bin/env python3
"""
AirPods Pro 3 ケースカバー — 「全体がファグラー」版

assets/relief_cutout_22x28mm.stl（Photo Relief Maker の Fuggler 切り抜き）を元に、
  - カバー全体の輪郭 : 丸い頭（角を大きく丸めた板）＋ 頭の上のツンツン毛（レリーフの毛のシルエットを拡大）
  - 顔            : レリーフの顔の細部（目・口・歯・ステッチ）だけを取り出し、横長に引き伸ばして
                    前面に浅く刻む（盛り上げない。残りは平ら）
  - 口の位置      : 口の中心をフタの継ぎ目に合わせる → フタを開けるとファグラーの口が開く
正面から見て、カバー全体が一匹のファグラーに見えることを目指す。

ケース実寸（Apple 公式）: 47.2(高) x 62.2(幅) x 21.8(奥行) mm。上あご(フタ側)/下あご(本体側)の2パーツ。
内側の空洞・継ぎ目・穴の位置は、実在する AirPods Pro 3 ケースカバーの 3MF（assets/case_profile.json に断面だけ抽出）の
実測値を使う。推定値は使わない（scripts/extract_case_profile.py）。
座標: x=左右 / y=奥行(手前=顔=-y, 背中=+y) / z=上下。原点=ケースの中心。
手法: 符号付き距離場(SDF) + marching cubes。

使い方:  python3 generate.py [解像度mm=0.25]      # 細部を出すなら 0.2（遅い・ファイル大）
"""
import json
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage
from scipy.ndimage import map_coordinates
from skimage import measure
from skimage.draw import polygon as draw_polygon

RES = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
HERE = Path(__file__).parent
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

# ---------------------------------------------------------------- ケースと隙間
CASE_W, CASE_H, CASE_D = 62.2, 47.2, 21.8   # 公式寸法（参考。空洞そのものは下の実測断面を使う）
# 空洞は 3MF の実測断面を、「公式寸法 + FIT_CLEAR」になるよう縮尺して使う（既定では縮尺 1.0 = 3MF そのまま）。
# 3MF に +0.1 ずつ足した版は実機でカパカパ、そこから 0.2 詰めた値が既定。
FIT_CLEAR = (0.235, 0.035, 0.0)  # 隙間（幅・奥行き・高さ それぞれ片側 mm）。この値で 3MF の実測そのまま（62.67 x 21.87、高さ 47.2）。実機で前の版（+0.1 ずつ）から 0.2 詰めてちょうどよいとのこと
MEAS_W, MEAS_D = 62.67, 21.87    # 3MF の空洞の最大寸法（実測）
KX = (CASE_W + 2 * FIT_CLEAR[0]) / MEAS_W
KY = (CASE_D + 2 * FIT_CLEAR[1]) / MEAS_D
HZ = CASE_H / 2 + FIT_CLEAR[2]   # 空洞の天井（上下の閉じた端の内側）の z。USB-C 端が -HZ、フタの天面側が +HZ
GAP = 0.6         # 継ぎ目の隙間の半分（前面側。上下を別パーツに分けるぶん）

# 実測（3MF の下側ボディ。端の内側の天井からの距離 d で測った値を、USB-C 端が -HZ になるよう z に直す）
SEAM = 8.3        # フタの継ぎ目 z。3MF のフタ内寸 16.18 mm と本体内寸 32.87 mm は合計が 49.05 mm で、公式の高さ 47.2 mm より
                  # 1.65 mm 余る。余りを両端に半分ずつ（約 0.8 mm）と見て、フタ側から 15.38 mm の所を継ぎ目にした
LED_Z = -HZ + 26.75          # LED の穴の高さ（前面の壁を貫く直径約 3.0 mm の丸穴）
LED_R = 1.6
USBC = (6.7, 3.7)            # 下面の充電口 (x 半幅, y 半幅)。3MF: 13.1x7.1（内側）〜13.7x7.6（外側）の長丸
SLOT = (13.6, 3.65, 1.4)     # 下面のストラップ用の長穴 (x 中心, x 半幅, y 半幅)。3MF: 7.3 x 2.8
SPK = (-11.3, 1.4)           # 下面の小さな丸穴 (x 中心, 半径)。3MF: 直径 2.5〜3.1
WIN_Z, WIN_HALF = -HZ + 24.0, (2.4, 4.65)   # 側面の窓 (z 中心, (y 半幅, z 半幅))。3MF: 幅 4.8 x 高さ 9.3。側面 x=+33 側
NOTCH_X, NOTCH_Y = 28.8, 5.5          # 背面ヒンジの切り欠き: |x| < 28.8 かつ y > 5.5
NOTCH_Z = (SEAM - 2.6, SEAM + 4.6)    # 3MF: 本体の背面の壁は継ぎ目の 2.6 mm 下まで、フタは 4.6 mm 上から。計 7.2 mm 開く

# ---------------------------------------------------------------- 頭（カバー外形）
OUT_X = 38.6                # 外形の半幅（左右）。角を大きく丸めるぶん大きめ
OUT_Z = 31.6                # 外形の半高（上下）
OUT_Y = 14.15               # 外形の半奥行（空洞の半奥行 11.04 + 壁 3.1）
HEAD_R = 24.0               # 正面から見た角の丸め（大きいほど丸い頭）
EDGE_R = 5.0                # 前後の面の縁の丸め

# ---------------------------------------------------------------- 顔（レリーフの高さをそのまま前面に写す）
RELIEF_STL = HERE / "assets" / "relief_cutout_22x28mm.stl"
FACE_SX = 2.9                   # 横の拡大率
FACE_SZ_UP, FACE_SZ_DN = 2.1, 2.8   # 縦の拡大率（口より上 / 下）。口の中心を継ぎ目に合わせたまま、あごを前面いっぱいに伸ばす
FACE_SY = 2.4                   # 高さ（前への盛り上がり）の倍率。元のレリーフ（ドーム3〜5mm＋歯・目 最大6.95mm）の高さに掛ける
FACE_HREF = 2.0                 # 元の高さ(mm)のうち、ここを前面の平らな面とする（これより高い所が前に出る）
EXT_FADE = 8.0                  # レリーフの外側へ延ばすとき、元の輪郭から何mmで平らに戻すか（レリーフ上の mm）
V_MOUTH, U_FACE = 9.0, 11.4     # レリーフ内の口の中心（下端・左端からの mm）。口を継ぎ目に合わせる
# 毛（頭の上端より上のシルエットを拡大して頭の上に立てる）
HAIR_CUT = 20.6               # この高さ(mm, レリーフ下端から)より上が毛
HAIR_SX, HAIR_SZ = 3.0, 2.3
HAIR_HALF_T, HAIR_ROUND = 6.0, 1.5   # 毛の厚み(半分)と丸め
HAIR_EMBED = 3.0                     # 頭に埋める量

COL = dict(body=(236, 222, 178))

# ---------------------------------------------------------------- グリッド
def axis(lo, hi):
    return np.arange(lo, hi + RES / 2, RES, dtype=np.float32)

xs, ys, zs = axis(-42, 42), axis(-34, 21), axis(-34, 52)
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


def sd_roundbox(x, y, z, c, h, r):
    q = [np.abs(a - ci) - (hi - r) for a, ci, hi in zip((x, y, z), c, h)]
    out = np.sqrt(sum(np.maximum(v, 0) ** 2 for v in q))
    ins = np.minimum(np.maximum(np.maximum(q[0], q[1]), q[2]), 0)
    return out + ins - r


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


# ---------------------------------------------------------------- レリーフの読み込み（顔の高さマップ・毛のシルエット）
PITCH = 0.15
_m = trimesh.load(RELIEF_STL)
_vg = _m.voxelized(PITCH).fill()
_occ = _vg.matrix
_has = _occ.any(axis=2)
_top = _occ.shape[2] - 1 - np.argmax(_occ[:, :, ::-1], axis=2)
_h = np.where(_has, (_top + 0.5) * PITCH, 0.0)          # 各位置の高さ（mm）
_vrel = (np.arange(_has.shape[1]) + 0.5) * PITCH

# 毛のシルエット
_hair = _has & (_vrel >= HAIR_CUT)[None, :]
HAIR_SDF = (ndimage.distance_transform_edt(~_hair) - ndimage.distance_transform_edt(_hair)) * PITCH
HAIR_SDF = ndimage.gaussian_filter(HAIR_SDF, 2.2)           # 毛の輪郭を滑らかに
_hu = np.where(_hair.any(axis=1))[0]
U_HAIR = ((_hu.min() + _hu.max() + 1) / 2) * PITCH            # 毛の左右の中心（レリーフ左端から）

# 顔の高さマップ：頭の部分（毛を除く）の実際の高さ。前面全体を覆えるよう、輪郭の外側へ延長する
_head = _has & (_vrel < HAIR_CUT - 0.2)[None, :]
_P = int(round(22.0 / PITCH))                                 # 外側に足す余白
_hp = np.pad(np.where(_head, _h, 0.0), _P)
_mp = np.pad(_head, _P)
_hs = ndimage.gaussian_filter(_hp * _mp, 0.9) / np.maximum(ndimage.gaussian_filter(_mp.astype(float), 0.9), 1e-6)  # 元のピクセルの階段をならす
_dist, (_iu, _iv) = ndimage.distance_transform_edt(~_mp, return_indices=True)
_ext = FACE_HREF + (_hs[_iu, _iv] - FACE_HREF) * np.clip(1 - _dist * PITCH / EXT_FADE, 0, 1)
_ext = ndimage.gaussian_filter(_ext, 1.5 / PITCH)
HEIGHT = np.where(_mp, _hs, _ext)
_dd = np.where(_mp, ndimage.distance_transform_edt(_mp), _dist) * PITCH          # 輪郭からの距離(mm)
_w = np.clip(1 - _dd / 1.5, 0, 1)                                              # 輪郭ぎわだけ強めにぼかす（歯・目などの細部は残す）
HEIGHT = (1 - _w) * HEIGHT + _w * ndimage.gaussian_filter(HEIGHT, 1.3 / PITCH)
print(f"relief: face height {_h[_head].min():.2f}..{_h[_head].max():.2f} mm (平面基準 {FACE_HREF}), hair width {(_hu.max()-_hu.min()+1)*PITCH:.1f} mm")


def samp(arr, u_rel, v_rel, pad=0):
    return map_coordinates(arr, [u_rel / PITCH - 0.5 + pad, v_rel / PITCH - 0.5 + pad], order=1, mode="nearest")


# ---------------------------------------------------------------- 外形：丸い頭（正面の輪郭が主役。背面は平ら）
def head_d2(x, z):
    q2x = np.abs(x) - (OUT_X - HEAD_R)
    q2z = np.abs(z) - (OUT_Z - HEAD_R)
    return np.sqrt(np.maximum(q2x, 0) ** 2 + np.maximum(q2z, 0) ** 2) + np.minimum(np.maximum(q2x, q2z), 0) - HEAD_R


d2 = head_d2(X, Z)
w1 = d2 + EDGE_R
w2 = np.abs(Y) - (OUT_Y - EDGE_R)
outer = np.sqrt(np.maximum(w1, 0) ** 2 + np.maximum(w2, 0) ** 2) + np.minimum(np.maximum(w1, w2), 0) - EDGE_R
del d2, w1, w2

# 前面にレリーフの高さをそのまま写す。口の中心 = (x=0, z=SEAM)。凸（ドーム・目・歯）は前へ出る
sl, x, y, z = sub((-OUT_X, OUT_X), (-OUT_Y - 18, -OUT_Y + 6), (-OUT_Z, OUT_Z))
xx, zz = x[:, 0, 0][:, None], z[0, 0, :][None, :]
vv = V_MOUTH + np.where(zz >= SEAM, (zz - SEAM) / FACE_SZ_UP, (zz - SEAM) / FACE_SZ_DN)
hh = samp(HEIGHT, U_FACE + xx / FACE_SX + 0 * zz, vv + 0 * xx, pad=_P)
disp = (hh - FACE_HREF) * FACE_SY                                     # 正 = 前へ出る
disp *= np.clip((-head_d2(xx, zz) - 0.5) / 5.5, 0, 1)                # 輪郭ぎわ(側面)は元のまま。ドームは縁へなだらかにつなぐ
outer[sl] -= disp[:, None, :].astype(np.float32)                      # SDF は内側が負。前へ出す＝値を下げる
print(f"face: 前面からの盛り上がり {disp.max():.1f} mm / へこみ {disp.min():.1f} mm")
del disp, hh, vv

# 頭の上のツンツン毛
hair_w = HAIR_SX * (_hu.max() - _hu.min() + 1) * PITCH / 2
z0 = OUT_Z - HAIR_EMBED
hair_h = (_m.extents[1] - HAIR_CUT) * HAIR_SZ
sl, x, y, z = sub((-hair_w - 4, hair_w + 4), (-HAIR_HALF_T - 3, HAIR_HALF_T + 3), (z0 - 2, z0 + hair_h + 4))
x, y, z = np.broadcast_arrays(x, y, z)
hd = samp_hair = map_coordinates(HAIR_SDF, [U_HAIR / PITCH - 0.5 + x / HAIR_SX / PITCH, (HAIR_CUT + (z - z0) / HAIR_SZ) / PITCH - 0.5],
                                 order=1, mode="nearest") * min(HAIR_SX, HAIR_SZ)
a1 = hd + HAIR_ROUND
a2 = np.abs(y) - (HAIR_HALF_T - HAIR_ROUND)
hair = np.sqrt(np.maximum(a1, 0) ** 2 + np.maximum(a2, 0) ** 2) + np.minimum(np.maximum(a1, a2), 0) - HAIR_ROUND
outer[sl] = smin(outer[sl], hair, 2.0)
print(f"hair: {2*hair_w:.1f} wide, top z = {z0 + hair_h:.1f}")
del hair, hd, a1, a2

# ---------------------------------------------------------------- 空洞（実測断面から作る）
PROFILE = json.load(open(HERE / "assets" / "case_profile.json"))
PX = 0.1
FX = np.arange(-34, 34 + PX / 2, PX)
FY = np.arange(-13, 13 + PX / 2, PX)


def slice_sdf(poly):
    """断面の輪郭 → 格子 (xs, ys) 上の符号付き距離（内側が負）。細かいラスターで距離変換してから格子へ写す。"""
    pts = np.array(poly) * [KX, KY]
    m = np.zeros((len(FX), len(FY)), bool)
    rr, cc = draw_polygon((pts[:, 0] - FX[0]) / PX, (pts[:, 1] - FY[0]) / PX, m.shape)
    m[rr, cc] = True
    sd = np.where(m, -(ndimage.distance_transform_edt(m) - 0.5), ndimage.distance_transform_edt(~m) - 0.5) * PX
    gx, gy = np.meshgrid((xs - FX[0]) / PX, (ys - FY[0]) / PX, indexing="ij")
    return map_coordinates(sd, [gx, gy], order=1, mode="nearest").astype(np.float32)


def stack(key):
    return [s_["d"] for s_ in PROFILE[key]], [slice_sdf(s_["poly"]) for s_ in PROFILE[key]]


def at(st, dist):
    """天井からの距離 dist での断面（スライス間は線形。端より外は端のまま）"""
    ds, sds = st
    if dist <= ds[0]:
        return sds[0]
    if dist >= ds[-1]:
        return sds[-1]
    k = int(np.searchsorted(ds, dist)) - 1
    t = (dist - ds[k]) / (ds[k + 1] - ds[k])
    return sds[k] * (1 - t) + sds[k + 1] * t


print("cavity from measured profile...")
ST_B, ST_T = stack("bottom"), stack("top")
cavity = np.empty(SHAPE, np.float32)
for k, zk in enumerate(zs):
    if zk <= 0:                       # 下半分: USB-C 端の実測断面（天井からの距離 d）
        c2 = at(ST_B, zk + HZ)
    else:                             # 上半分: フタ側の実測断面。継ぎ目に近い所は本体側の断面になめらかにつなぐ
        e = HZ - zk
        w = float(np.clip((e - 11.5) / 2.5, 0, 1)); w = w * w * (3 - 2 * w)
        c2 = at(ST_T, e) * (1 - w) + at(ST_B, e) * w if w < 1 else at(ST_B, e)
    cavity[:, :, k] = c2
cavity = np.maximum(cavity, np.maximum(-HZ - Z, Z - HZ))          # 上下の天井（平ら）
shell = np.maximum(outer, -cavity)

# 最小肉厚の確認（顔の刻み・毛は除いた外形そのもの。cavity 表面での外形までの距離）
band = np.abs(cavity) < RES
print(f"  最小肉厚（概算）: {-outer[band].max():.2f} mm" if band.any() else "")
del outer, band

# 継ぎ目: 全周に薄い隙間（前面＝口を通る）。背面はヒンジのために大きく切り欠く（3MF の実測どおり 7.2 mm）
shell = np.maximum(shell, GAP - np.abs(Z - SEAM))
sl, x, y, z = sub((-NOTCH_X - 1, NOTCH_X + 1), (NOTCH_Y - 1, 21), (NOTCH_Z[0] - 1, NOTCH_Z[1] + 1))
notch = np.maximum(np.maximum(np.abs(x) - NOTCH_X, NOTCH_Y - y), np.maximum(NOTCH_Z[0] - z, z - NOTCH_Z[1]))
shell[sl] = np.maximum(shell[sl], -notch)


def sd_capsule2(u, v, cu, hu, hv):
    """(u,v) 面の長丸。u 方向の半長 hu、v 方向の半幅 hv（hu>=hv）。"""
    return np.hypot(np.maximum(np.abs(u - cu) - (hu - hv), 0), v) - hv


# 下面の穴（USB-C・ストラップ・スピーカー）。天井より内側へ 1mm はみ出して確実に貫通させる
Z_TOP = -HZ + 1.0
sl, x, y, z = sub((-20, 20), (-8, 8), (-34, Z_TOP))
cut = np.minimum(np.minimum(sd_capsule2(x, y, 0, USBC[0], USBC[1]),
                            sd_capsule2(x, y, SLOT[0], SLOT[1], SLOT[2])),
                 sd_capsule2(x, y, SPK[0], SPK[1], SPK[1]))
shell[sl] = np.maximum(shell[sl], -np.maximum(cut + 0 * z, z - Z_TOP))
# 前面の LED の穴（外へ向かってゆるく広げる。顔の盛り上がりで穴が長くなるため）
sl, x, y, z = sub((-8, 8), (-34, -8), (LED_Z - 8, LED_Z + 8))
shell[sl] = np.maximum(shell[sl], -(np.hypot(x, z - LED_Z) - (LED_R + np.maximum(-y - 11.2, 0) * 0.12)))
# 側面（x=+）のボタンの窓。外へ向かってゆるく広げる
sl, x, y, z = sub((24, 42), (-8, 8), (WIN_Z - 9, WIN_Z + 9))
fl = np.maximum(x - 31.5, 0) * 0.12
hw, hh = WIN_HALF[0] + fl, WIN_HALF[1] + fl
rw = np.minimum(hw, hh)
q1, q2 = np.abs(y) - (hw - rw), np.abs(z - WIN_Z) - (hh - rw)
win = np.hypot(np.maximum(q1, 0), np.maximum(q2, 0)) + np.minimum(np.maximum(q1, q2), 0) - rw
shell[sl] = np.maximum(shell[sl], -win)

S_up = np.maximum(shell, SEAM - Z)   # 上あご（フタ側）
S_lo = np.maximum(shell, Z - SEAM)   # 下あご（本体側）
del shell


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
upper, lower = to_mesh(S_up, "upper_lid"), to_mesh(S_lo, "lower_body")
upper.export(OUT / "fuggler_case_upper_lid.stl")
lower.export(OUT / "fuggler_case_lower_body.stl")
scene = trimesh.Scene()
for name, m in (("upper_lid", upper), ("lower_body", lower)):
    mm = m.copy()
    mm.visual.vertex_colors = np.tile(np.array(COL["body"] + (255,), np.uint8), (len(mm.vertices), 1))
    scene.add_geometry(mm, node_name=name)
scene.export(OUT / "fuggler_case_preview.glb")

# ---------------------------------------------------------------- 検証
print("verify...")
overlap = int(np.count_nonzero(((S_up < 0) | (S_lo < 0)) & (cavity < -0.05)))
print(f"  ケース空洞とカバーの干渉ボクセル数: {overlap}  (0 なら食い込みなし)")
assert overlap == 0
if not (upper.is_watertight and lower.is_watertight):
    import trimesh.repair as R
    for n, m in (("upper", upper), ("lower", lower)):
        bf = R.broken_faces(m)
        print("  broken faces", n, len(bf), (np.round(m.triangles_center[bf].min(0),1), np.round(m.triangles_center[bf].max(0),1)) if len(bf) else "")
    raise SystemExit("not watertight")


def expect(st, dist):
    ds = [p_["d"] for p_ in PROFILE[st]]
    dims = [(np.ptp(np.array(p_["poly"])[:, 0]), np.ptp(np.array(p_["poly"])[:, 1])) for p_ in PROFILE[st]]
    return (np.interp(dist, ds, [d_[0] for d_ in dims]) * KX, np.interp(dist, ds, [d_[1] for d_ in dims]) * KY)


def cav_dims(mesh, zc):
    """出来上がったメッシュを zc で切って、空洞（内側の輪郭）の幅・奥行きを測る（実測断面との独立した照合）"""
    sec = mesh.section(plane_origin=[0, 0, zc], plane_normal=[0, 0, 1])
    p2, _ = sec.to_2D()
    pl = max(p2.polygons_full, key=lambda q: q.area)
    inner = max(pl.interiors, key=lambda r: abs(np.ptp(np.array(r.coords)[:, 0])))
    c = np.array(inner.coords)
    return np.ptp(c[:, 0]), np.ptp(c[:, 1])


print("  空洞の寸法（出力メッシュを切って測定 / 実測断面からの期待値）  幅 x 奥行き mm")
for name, mesh, zc, ref in (("下 z=-18", lower, -18.0, expect("bottom", -18.0 + HZ)),
                            ("下 z=-10", lower, -10.0, expect("bottom", -10.0 + HZ)),
                            ("下 z= -6", lower, -6.0, expect("bottom", -6.0 + HZ)),
                            ("上 z=+14", upper, 14.0, expect("top", HZ - 14.0))):
    w_, d_ = cav_dims(mesh, zc)
    ok = abs(w_ - ref[0]) < 0.15 and abs(d_ - ref[1]) < 0.15
    print(f"    {name}: {w_:6.2f} x {d_:5.2f}   期待 {ref[0]:6.2f} x {ref[1]:5.2f}   {'OK' if ok else 'ずれ'}")
    assert ok
both = trimesh.util.concatenate([upper, lower])
print(f"  全体サイズ: {np.round(both.extents, 1)} mm (x,y,z)   上あご {np.round(upper.extents,1)}  下あご {np.round(lower.extents,1)}")
print("done ->", OUT)
