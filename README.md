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

## ほかのプロジェクトとのつながり

計測値を渡すだけにする。ほかのプロジェクトから、電源を操作する道は作らない。

| つながり | 中身 |
|---|---|
| UDP 8094 (ThinkPad の中だけ) | ポタ電の電力と温度 (InfluxDB line protocol、`power_station`) |
| NUT 3493 (ThinkPad の中だけ) | ポタ電の残量と AC 入力の状態 |

## 今の状態

FarmVerse から分けている途中 ([FarmVerse #61](https://github.com/junkei-okinawa/FarmVerse/issues/61))。動いているプログラムは、まだここにない。手で実行する検証用のコードは [power/river_ble](power/river_ble/README.md) にある (自動では動かない)。
