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

# ---------------------------------------------------------------- ケースと隙間
CASE_W, CASE_H, CASE_D = 62.2, 47.2, 21.8   # 公式寸法
HX, HY, HZ = CASE_W / 2, CASE_D / 2, CASE_H / 2
CASE_R = 9.0      # ケースの角丸（推定。要調整）
CLEAR = 0.25      # ケースとの隙間。きつければ 0.35、ゆるければ 0.15
SEAM = 8.0        # フタの継ぎ目の高さ z（推定。要調整）
GAP = 0.6         # 継ぎ目の隙間の半分（手前側）
HINGE_OPEN = 5.0  # 背中側でフタが回れるように広げる量
USBC_HALF = (9.0, 5.0)   # 下面の充電口の穴 (x半幅, y半幅)
LED_Z = SEAM - 11.0      # LED の窓の高さ（推定。口の下）
BTN_Z = -6.0             # 背面ボタンの穴の高さ（推定）

# ---------------------------------------------------------------- 頭（カバー外形）
OUT_X = 38.6                # 外形の半幅（左右）。角を大きく丸めるぶん大きめ
OUT_Z = 31.6                # 外形の半高（上下）
OUT_Y = HY + CLEAR + 3.0    # 外形の半奥行
HEAD_R = 24.0               # 正面から見た角の丸め（大きいほど丸い頭）
EDGE_R = 5.0                # 前後の面の縁の丸め

# ---------------------------------------------------------------- 顔（レリーフの高さをそのまま前面に写す）
RELIEF_STL = HERE / "assets" / "relief_cutout_22x28mm.stl"
FACE_SX = 2.9                   # 横の拡大率
FACE_SZ_UP, FACE_SZ_DN = 2.1, 2.8   # 縦の拡大率（口より上 / 下）。口の中心を継ぎ目に合わせたまま、あごを前面いっぱいに伸ばす
FACE_SY = 1.2                   # 高さ（前への盛り上がり）の倍率。元のレリーフ（ドーム3〜5mm＋歯・目 最大6.95mm）の高さに掛ける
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

xs, ys, zs = axis(-42, 42), axis(-27, 21), axis(-34, 52)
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
sl, x, y, z = sub((-OUT_X, OUT_X), (-OUT_Y - 12, -OUT_Y + 6), (-OUT_Z, OUT_Z))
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

# ---------------------------------------------------------------- 殻・継ぎ目・穴
cavity = sd_roundbox(X, Y, Z, (0, 0, 0), (HX + CLEAR, HY + CLEAR, HZ + CLEAR), CASE_R + CLEAR)
shell = np.maximum(outer, -cavity)

# 最小肉厚の確認（顔の刻み・毛は除いた外形そのもの。cavity 表面での外形までの距離）
band = np.abs(cavity) < RES
print(f"  最小肉厚（概算）: {-outer[band].max():.2f} mm" if band.any() else "")
del outer, band

t = np.clip(Y / OUT_Y, 0, 1)
shell = np.maximum(shell, (GAP + HINGE_OPEN * t * t * (3 - 2 * t)) - np.abs(Z - SEAM))   # 継ぎ目（背中側は広く）
del t

sl, x, y, z = sub((-12, 12), (-8, 8), (-34, -18))
shell[sl] = np.maximum(shell[sl], -sd_roundbox(x, y, z, (0, 0, -26), (USBC_HALF[0], USBC_HALF[1], 6.0), 3.0))
sl, x, y, z = sub((-4, 4), (-22, -6), (LED_Z - 4, LED_Z + 4))
shell[sl] = np.maximum(shell[sl], -(np.sqrt(x ** 2 + (z - LED_Z) ** 2) - 1.6) + 0 * y)
sl, x, y, z = sub((-6, 6), (6, 20), (BTN_Z - 6, BTN_Z + 6))
shell[sl] = np.maximum(shell[sl], -(np.sqrt(x ** 2 + (z - BTN_Z) ** 2) - 4.2) + 0 * y)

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
case_sdf = sd_roundbox(X, Y, Z, (0, 0, 0), (HX, HY, HZ), CASE_R)
overlap = int(np.count_nonzero(((S_up < 0) | (S_lo < 0)) & (case_sdf < 0)))
print(f"  ケース本体とカバーの干渉ボクセル数: {overlap}  (0 なら食い込みなし)")
assert overlap == 0
if not (upper.is_watertight and lower.is_watertight):
    import trimesh.repair as R
    for n, m in (("upper", upper), ("lower", lower)):
        bf = R.broken_faces(m)
        print("  broken faces", n, len(bf), (np.round(m.triangles_center[bf].min(0),1), np.round(m.triangles_center[bf].max(0),1)) if len(bf) else "")
    raise SystemExit("not watertight")
both = trimesh.util.concatenate([upper, lower])
print(f"  全体サイズ: {np.round(both.extents, 1)} mm (x,y,z)   上あご {np.round(upper.extents,1)}  下あご {np.round(lower.extents,1)}")
print("done ->", OUT)
