# river_ble — River 3 Plus を ESP32-C6 から BLE で読み書きする

ポタ電 A と ThinkPad の依存を分けるための検証コード ([issue #13](https://github.com/junkei-okinawa/home-power/issues/13))。
**自動では何も動かない。** 人が C6 で実行したときだけ動く。プロトコルは非公式
([rabits/ha-ef-ble](https://github.com/rabits/ha-ef-ble) を参考、[THIRD_PARTY.md](THIRD_PARTY.md))。
River のファームウェア更新で使えなくなる可能性がある。

## できること

| 実行 | 内容 |
|---|---|
| `river.read("B")` | 残量、入出力、リザーブなどを 20 秒読む |
| `river.set_reserve("B", 30)` | バックアップリザーブを 1 回書いて、読み直す |

## 書き込みの守り

```mermaid
flowchart TB
    T{"書き込みを許した 1 台か"} -->|いいえ| X["書かない"]
    T -->|はい| R["今の値を読む"]
    R --> L{"値がそろい、リザーブが有効で、残量 20% 以上"}
    L -->|いいえ| X
    L -->|はい| M{"指定値が、5% と放電下限の大きい方から充電上限の間"}
    M -->|いいえ| X
    M -->|はい| U{"指定値が残量より上で、allow_charge がない"}
    U -->|はい| X
    U -->|いいえ| W["1 回書いて、読み直す"]
    W -->|一致しない・切断| S["失敗。書き直さない。アプリで確かめる"]
```

- **残量より上の値は AC 充電を始める。** `allow_charge=True` は、AC がマニュアルどおり接地ありのコンセントに直接つながっている台だけで使う
  ([SAFETY.md §3](../../docs/SAFETY.md))。つなぎ方はプログラムからは分からない
- **`allow_charge` が防ぐのは、書いた直後の充電だけ。** 残量以下の値でも、あとで残量がリザーブを下回ると AC 充電が始まる可能性がある (未確認)。
  AC をつなぐ台は、値に関係なく接地ありのコンセントに直接つなぐ
- **今と同じ値を書くと、結果は `unverified`** (読み直しは一致するが、機器が受け付けたかは分からない)
- 熱い・焦げくさいなどの異常は [SAFETY.md §2](../../docs/SAFETY.md) に従う。このコードは温度を読まない
- **B はプラグ 1 を通らないので、プラグ 1 を抜いても B の AC は切れない。** 安全に近づけるときは、プラグ 1 の代わりに
  B の AC プラグを壁のコンセントから抜く。熱い・焦げているなら触らず、分電盤のブレーカーを切る。煙・炎・膨らみがあれば、SAFETY.md §2 のとおり近づかず逃げる
- 失敗したとき、値は EcoFlow アプリで直す

## 準備

```bash
cd power/river_ble
uv run --script host/fetch_ha_ef_ble.py   # ha-ef-ble と device/keydata.bin
uv run --script host/ef_login.py          # User ID だけを保存する
```

`river_config.json` を作る (git 管理外。シリアル番号は 16 文字で、本体かアプリで確かめる)。
`writable` は、書き込みを許す 1 台。A は読むだけにする。

```json
{"serial": {"A": "<A のシリアル番号>", "B": "<B のシリアル番号>"}, "writable": "B"}
```

MicroPython v1.29.0 (ESP32_GENERIC_C6) の C6 に、次を置く。

```bash
PORT=/dev/cu.usbmodem101
uvx mpremote connect $PORT mip install aioble
uvx mpremote connect $PORT cp device/keydata.bin :keydata.bin \
    + cp ecoflow_user_id :ecoflow_user_id + cp river_config.json :river_config.json
```

## 実行

`device/` のコードは C6 に書かずに、PC から読み込ませる。

```bash
run=$(mktemp -d) && cp device/*.py "$run"
uvx mpremote connect $PORT soft-reset mount "$run" exec 'import river; river.read("B")'
uvx mpremote connect $PORT soft-reset mount "$run" exec 'import river; river.set_reserve("B", 30)'
```

- **`device/` を直接 mount しない。** mount したフォルダーには C6 から書き込める。aioble が BLE の鍵 (`ble_secrets.json`) をそこに作る
  (2027-01-01 に、この鍵を公開リポジトリに push した)
- **`soft-reset` を省かない。** 省くと、前に実行した古いモジュールが C6 に残って使われることがある (2027-01-01 に実機で起きた)

## テスト

```bash
uv run python -m unittest discover -s tests       # テスト用の仮想機器
uv run --script host/verify_efproto.py            # ha-ef-ble と突き合わせる
uv run --script host/verify_ecdh.py
```

## 実機で分かったこと (2027-01-01、[issue #13](https://github.com/junkei-okinawa/home-power/issues/13))

移す前の作業用スクリプトで確かめた。

- 残量は、ThinkPad が USB で読んだ値と一致した (A)
- リザーブの書き込みは約 3 秒で読み直せた。書き込みの応答 (ConfigWriteAck) は受け取っていない
- 残量より上のリザーブを書くと AC 充電が始まり、その値で止まった
- 出力の読み値は、約 45W の負荷ではほぼ合った。数 W では 0 になることがある。**0W を「給電していない」と判断しない**

## わかっている注意点

- BLE は同時に 1 接続だけ。接続中はスマホアプリが BLE で使えない (Wi-Fi 経由なら使える)
- aioble の通知キューは既定で 1 件。購読後に大きくしないとフレームを取りこぼす
- C6 では `exchange_mtu` が `OSError(120)` になる (原因は未調査。通信はできた)
- 残量がリザーブを下回ったときに AC 充電が始まるかは未確認
