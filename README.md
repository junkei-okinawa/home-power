# home-power

自宅の小さなソーラー発電・ポータブル電源・給電を、**安全に**見張り、動かすための設計とプログラム。

- **扱うもの:** ソーラーパネル、ポータブル電源、スマートプラグ、それにつなぐ機器への給電、温度や電圧の監視、異常の通知
- **扱わないもの:** 給電される機器の中身。栽培のデータや画面は [FarmVerse](https://github.com/junkei-okinawa/FarmVerse) にある

| 文書 | 内容 |
|---|---|
| [docs/SAFETY.md](docs/SAFETY.md) | 安全の大原則、異常があったときの手順、残っている危険。**最初に読む** |
| [docs/DESIGN.md](docs/DESIGN.md) | 構成、制御のルール、部品 |
| [docs/SECURITY.md](docs/SECURITY.md) | 脅威と対策 |
| [docs/incidents/](docs/incidents/) | 障害の記録 |
| [CLAUDE.md](CLAUDE.md) | 開発の進め方 |

## 初期設定 (クローンしたら必ず行う)

コミットの前の検査を有効にする。**この設定をしていないクローンでは、検査は動かない。**
[uv](https://docs.astral.sh/uv/) が必要。

```bash
uv tool install pre-commit
pre-commit install          # このクローンのコミットで検査が動くようになる
pre-commit run --all-files  # 今あるファイルの、種類と秘密鍵を確かめる
```

- 検査するもの: 許可した種類のファイルか ([一覧](tools/precommit/check_files.py))、秘密鍵やトークンの形の文字列がないか
- **検査が見つけない秘密もある。** たとえば BLE の鍵 (IRK) を `.md` や `.py` に書くと通る (2027-01-01 にダミー値で確認)
- gitleaks (トークンなどの検査) は、**コミットする差分だけ**を調べる。`--all-files` を付けても、今あるファイルは調べない
- 止められたら、中身を確かめる。**`git commit --no-verify` で飛ばさない**
- うっかりを防ぐ仕組みで、強制ではない。push の前に、追加するファイルの一覧を読むことは続ける
- 検査の設定がないブランチでコミットすると止まる。`main` を取り込んでからコミットする

## ほかのプロジェクトとのつながり

計測値を渡すだけにする。ほかのプロジェクトから、電源を操作する道は作らない。

| つながり | 中身 |
|---|---|
| UDP 8094 (ThinkPad の中だけ) | ポタ電の電力と温度 (InfluxDB line protocol、`power_station`) |
| NUT 3493 (ThinkPad の中だけ) | ポタ電の残量と AC 入力の状態 |

## 今の状態

FarmVerse から分けている途中 ([FarmVerse #61](https://github.com/junkei-okinawa/FarmVerse/issues/61))。見張りと月次集計は [power/guard](power/guard/README.md) にある。ThinkPad ではタイマーと常駐サービスで動いているが、月次集計のスクリプトは [PR #22](https://github.com/junkei-okinawa/home-power/pull/22) の版を反映したが、そのあとの変更 (記録が空の月の扱いなど) はまだ反映していない。見張りと service / timer も、このリポジトリの版に入れ替えていない。残量の記録の仕組みはまだ移していない ([#12](https://github.com/junkei-okinawa/home-power/issues/12))。ほかに、手で実行する検証用のコードは [power/river_ble](power/river_ble/README.md) にある (自動では動かない)。
