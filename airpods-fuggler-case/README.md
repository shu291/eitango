# AirPods Pro 3 ケースカバー（Fuggler レリーフ版）

`assets/relief_cutout_22x28mm.stl`（Photo Relief Maker の Fuggler 切り抜き 21.75 × 28.35 × 6.95mm）を
**原寸のまま**ケース前面の主役にしたカバー。

- レリーフの「口」の高さをフタの継ぎ目に合わせてあり、継ぎ目の隙間がレリーフの口を貫通する。フタを開けるとレリーフの口が開く。
- カバー本体はレリーフを見せるため、なめらかな面。
- ケース実寸（Apple 公式）: 47.2 × 62.2 × 21.8 mm。フタが開くので「上あご（フタ側）」と「下あご（本体側）」の 2 パーツ。
- レリーフの毛の先端まで前面の平らな面に収めるため、フタ側を 3.5mm 高くしている（`TOP_EXTRA`）。

| ファイル | 内容 |
|---|---|
| `out/fuggler_case_upper_lid.stl` | 上あご（フタ側）。レリーフの上半分（毛・目）込み |
| `out/fuggler_case_lower_body.stl` | 下あご（本体側）。レリーフの下半分（歯・あご）込み。底に充電口、前面に LED 窓、背面にボタン穴 |
| `out/fuggler_case_preview.glb` | プレビュー（Blender 等で開く） |
| `out/parts/*.stl` | body_upper / body_lower / relief に分割（多色プリント・塗装用） |
| `assets/relief_cutout_22x28mm.stl` | レリーフ原本 |
| `generate.py` | 生成スクリプト。`python3 generate.py 0.25`（引数は解像度 mm。細部を出すなら 0.2） |

## 調整が必要な推定値（`generate.py` 冒頭）
実物で測れていない値。1 回試し刷りして合わせる前提。
- `CLEAR`（ケースとの隙間 0.25）… きつければ 0.35、ゆるければ 0.15
- `CASE_R`（ケースの角丸）／ `SEAM`（フタの継ぎ目の高さ）／ `LED_Z` / `BTN_Z`（穴の位置）… 推定
  - `SEAM` を変えると口の位置もずれるので、`RELIEF_MOUTH_V` と一緒に合わせる。
- ストラップ穴・スピーカー穴は未対応
- `RELIEF_SCALE` / `RELIEF_ZSCALE` / `RELIEF_W0` でレリーフの大きさと盛り上がりを変えられる。

## 印刷
TPU 95A 推奨（はめ込みに弾性が要る）。PLA/PETG だと `CLEAR` を大きめに。サポートあり。
レリーフの細い線（0.1〜0.3mm）はノズル 0.4mm では潰れる。顔の輪郭・毛・目・口・歯の形は出る。細部まで出すなら光造形か、`out/parts/relief.stl` を別パーツにして塗装する。
