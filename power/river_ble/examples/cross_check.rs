//! python/verify/cross_check.py から呼ぶ。標準入力の「k 点」(16 進) ごとに、答えか none を出力する
use std::io::BufRead;

fn hex<const N: usize>(s: &str) -> [u8; N] {
    assert_eq!(s.len(), 2 * N);
    core::array::from_fn(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
}

fn main() {
    for line in std::io::stdin().lock().lines() {
        let line = line.unwrap();
        let (k, point) = line.split_once(' ').unwrap();
        match river_ble::mul_point(&hex(k), &hex(point)) {
            Some(r) => println!("{}", r.iter().map(|b| format!("{b:02x}")).collect::<String>()),
            None => println!("none"),
        }
    }
}
