# AirPods Pro 3 ケースカバー（Fuggler オマージュ）

ケース実寸（Apple 公式）: 47.2 × 62.2 × 21.8 mm に合わせた 2 パーツ構成のカバー。
フタが開くので「上あご（フタ側）」と「下あご（本体側）」に分け、継ぎ目を口にしている。

| ファイル | 内容 |
|---|---|
| `out/fuggler_case_upper_lid.stl` | 上あご（フタ側）。目・黒目・頭のちょろ毛・上の歯込みで一体 |
| `out/fuggler_case_lower_body.stl` | 下あご（本体側）。下の歯・背面ボタン縁込みで一体。底に充電口の穴 |
| `out/fuggler_case_preview.glb` | 色付きプレビュー（Blender 等で開く） |
| `out/parts/*.stl` | 多色プリント用に色ごと分割（body / teeth / eyes / pupils / ring） |
| `generate.py` | 生成スクリプト。`python3 generate.py 0.3`（引数は解像度 mm） |

## 調整が必要な推定値（`generate.py` 冒頭）
実物で測れていない値。1 回試し刷りして合わせる前提。
- `CLEAR`（ケースとの隙間 0.25）… きつければ 0.35、ゆるければ 0.15
- `CASE_R`（ケースの角丸 9mm）… 推定
- `SEAM`（フタの継ぎ目の高さ）… 推定
- `LED_Z` / `BTN_Z`（LED 窓・背面ボタン穴の位置）… 推定
- ストラップ穴・スピーカー穴は未対応

## 印刷
TPU 95A 推奨（はめ込みに弾性が要る）。PLA/PETG だと `CLEAR` を大きめに。サポートあり。
