//! River 3 Plus を BLE で読み書きする本番のコード (今は、認証で使う secp160r1 の ECDH だけ)。
//! `python/device/ecdh160.py` と同じ入力に同じ答えを返すことを、テストで確かめる。
#![no_std]

use tc_bigint::{ArrayEncoding, PaddedBigUint};
use tc_fp_custom::named_curves::SECP160R1;

/// k (21 バイト、ビッグエンディアン) * 点 (X||Y)。曲線にない点や、結果が無限遠点なら `None`
pub fn mul_point(k: &[u8; 21], point: &[u8; 40]) -> Option<[u8; 40]> {
    let curve = SECP160R1.ct_curve();
    let mut encoded = [4u8; 41];
    encoded[1..].copy_from_slice(point);
    let point = curve.decode_point(&encoded).ok()?;
    // この crate は鍵の桁数を公開情報として扱う。桁数が値で変わらない読み方をする
    let k = PaddedBigUint::from_be(k).ok()?;
    point.multiply(&k).encode(false).get(1..41)?.try_into().ok()
}
