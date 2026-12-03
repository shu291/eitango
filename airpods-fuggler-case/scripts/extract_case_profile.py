"""AirPods Pro 3 ケースカバーの 3MF（第三者作成）から、内側の空洞の断面を高さごとに取り出して JSON にする。

使い方:  python3 -I scripts/extract_case_profile.py  <AirPodsPro3Case.3mf>  assets/case_profile.json

元データ: 「Flat-Edged AirPods Pro 3 Case」 by gimpelginster (Printables / MakerWorld, CC BY-NC)
  作者の注記: 実機の AirPods Pro 3 では未検証。ここで使うのは内側の寸法だけで、3MF 自体はリポジトリに入れない。

3MF の座標（実測して確認済み）:
  下側ボディ (object "1"): x=幅, y=奥行き(−y が前面=LED 側 / +y が背面=ヒンジ側), z=高さ
                            z=+17.22 が USB-C 側の閉じた端、z=−17.22 が継ぎ目側の開いた端
  上側フタ   (object "5"): x=幅, y=高さ(+8.63 が天面の閉じた端, −8.63 が継ぎ目側の開いた端), z=奥行き(+z が背面)
断面は「閉じた端の内側の天井からの距離」で持つ（下側 d、フタ側 e）。
"""
import json
import sys

import numpy as np
import trimesh
from shapely.geometry import Polygon

src, dst = sys.argv[1], sys.argv[2]
G = trimesh.load(src, file_type="3mf").geometry
bottom, top = G["1"], G["5"]

CEIL_B = 15.65   # 下側ボディの内側の天井 z（USB-C 端）
CEIL_T = 7.55    # 上側フタの内側の天井 y
D_LIST = [0.05, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19.05]
E_LIST = [0.05, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 7, 8, 9, 10, 11.0, 11.5]


def inner_loop(mesh, axis, val):
    n = np.zeros(3); n[axis] = 1
    o = np.zeros(3); o[axis] = val
    s = mesh.section(plane_origin=o, plane_normal=n)
    ax = [i for i in range(3) if i != axis]
    loops = sorted((Polygon(s.vertices[e.points][:, ax]) for e in s.entities if len(e.points) > 3), key=lambda p: -p.area)
    assert len(loops) == 2, (axis, val, len(loops))        # 外側の輪郭と、内側（空洞）の輪郭の 2 本だけのはず
    return loops[1].simplify(0.01)


def pack(p):
    return [[round(x, 3), round(y, 3)] for x, y in list(p.exterior.coords)[:-1]]


out = {
    "source": "Flat-Edged AirPods Pro 3 Case by gimpelginster (CC BY-NC). cavity cross-sections only.",
    "bottom": [{"d": d, "poly": pack(inner_loop(bottom, 2, CEIL_B - d))} for d in D_LIST],
    "top": [{"d": e, "poly": pack(inner_loop(top, 1, CEIL_T - e))} for e in E_LIST],
}
for k in ("bottom", "top"):
    for s in out[k]:
        a = np.array(s["poly"]); print(k, s["d"], "inner", round(np.ptp(a[:, 0]), 2), "x", round(np.ptp(a[:, 1]), 2), len(a), "pts")
json.dump(out, open(dst, "w"), separators=(",", ":"))
print("wrote", dst)
