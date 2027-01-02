# 第三者のコード

## rabits/ha-ef-ble

- リポジトリ: https://github.com/rabits/ha-ef-ble
- 参照したコミット: `f5455a4a12d3686d3a4d0311920bbee97ecbf9d2` (2026-12-08, v1.3.3)
- ライセンス: Apache License 2.0 (本文は [LICENSE-APACHE](LICENSE-APACHE)。元のリポジトリに NOTICE ファイルはない)
- `LICENSE-APACHE` は、上のコミットの `LICENSE` をそのまま写したもの。末尾の「Copyright 2013-2017 Docker, Inc.」は元のファイルにある記載で、移植したコードの著作権者を示すものではない

`python/device/efproto.py` と `python/device/session.py` は、ha-ef-ble の `custom_components/ef_ble/eflib/` にある次のファイルの処理を、
MicroPython で動くように書き直したものです。

| 元のファイル | 移植した処理 |
|---|---|
| `crc.py` | CRC8 (poly 0x07) と CRC16 (CRC-16/ARC) |
| `encryption.py` | `Type7Encryption` (AES-128-CBC, PKCS#7) |
| `encpacket.py`、`frame_assembler.py` | `EncPacket` (0x5A5A のフレーム) の組み立てと分解 |
| `packet.py` | V3 / V19 パケットの組み立てと分解 (XOR、番兵 `bb bb`) |
| `connection.py` | 認証の手順 (ECDH → セッション鍵 → 認証状態 → ログイン)、セッション鍵の生成 |
| `exceptions.py` | 認証の応答コード |
| `devices/river3.py`、`proto/pr705.proto` | データパケットの判定、protobuf のフィールド番号、バックアップリザーブの設定値の変更 |

主な変更点:

- asyncio・bleak・pycryptodome・protobuf に依存しない形にした (MicroPython の `cryptolib`・`hashlib` を使う)
- River 3 Plus (encrypt_type 7、V3 パケット) に必要な部分だけを残した
- protobuf は、必要なフィールドだけを読む小さな解読器と、設定値の変更を 1 種類だけ組み立てる関数に置き換えた

`python/device/ecdh160.py` (SECP160r1 の ECDH) は新しく書いたもので、ha-ef-ble のコードは含みません。

`python/host/` のスクリプトは、取得した ha-ef-ble (`python/.ha-ef-ble/`、git 管理外) を使います。
鍵テーブル (`keydata.py` の `_data`) はこのリポジトリに含めません。
`python/host/fetch_ha_ef_ble.py` で、上記のコミットから取り出して使います。
