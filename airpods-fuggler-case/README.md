# AirPods Pro 3 ケースカバー（Fuggler オマージュ）

参考画像（クリーム色の毛玉・赤い口にガタガタの歯・離れた大きな目・ツンツン毛）に合わせたデザイン。
ケース実寸（Apple 公式）: 47.2 × 62.2 × 21.8 mm。
フタが開くので「上あご（フタ側）」と「下あご（本体側）」の 2 パーツ。継ぎ目が口の真ん中を通る。

| ファイル | 内容 |
|---|---|
| `out/fuggler_case_upper_lid.stl` | 上あご。目・黒目・毛・上の歯・口のふち込みで一体 |
| `out/fuggler_case_lower_body.stl` | 下あご。下の歯・背面ボタン縁込みで一体。底に充電口の穴 |
| `out/fuggler_case_preview.glb` | 色付きプレビュー（Blender 等で開く） |
| `out/parts/*.stl` | 多色プリント用に色ごと分割（body / hair / mouth_inlay / teeth / eyes / pupils / button_ring） |
| `generate.py` | 生成スクリプト。`python3 generate.py 0.3`（引数は解像度 mm） |

口の中は 1.5mm のへこみ。`mouth_inlay` はそのへこみを埋める赤い薄板（多色プリント or 塗装用）。
単色で刷る場合はへこみのまま使える。

## 調整が必要な推定値（`generate.py` 冒頭）
実物で測れていない値。1 回試し刷りして合わせる前提。
- `CLEAR`（ケースとの隙間 0.25）… きつければ 0.35、ゆるければ 0.15
- `CASE_R`（ケースの角丸 9mm）／ `SEAM`（フタの継ぎ目の高さ）／ `LED_Z` / `BTN_Z`（穴の位置）… 推定
- ストラップ穴・スピーカー穴は未対応

## 印刷
TPU 95A 推奨（はめ込みに弾性が要る）。PLA/PETG だと `CLEAR` を大きめに。サポートあり。
頭の毛は細い（先端約 0.9mm）ので折れやすい。気になる場合は `generate.py` の毛の本数・太さを調整。
