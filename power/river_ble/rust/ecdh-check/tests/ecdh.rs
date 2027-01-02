mod vectors;

fn hex<const N: usize>(s: &str) -> [u8; N] {
    assert_eq!(s.len(), 2 * N);
    core::array::from_fn(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
}

#[test]
fn matches_python() {
    assert!(vectors::VALID.len() >= 100);
    for (k, point, want) in vectors::VALID {
        assert_eq!(ecdh_check::mul_point(&hex(k), &hex(point)), Some(hex(want)), "k={k}");
    }
}

#[test]
fn refuses_points_off_the_curve() {
    assert!(!vectors::INVALID.is_empty());
    let mut k = [0u8; 21];
    k[20] = 5;
    for point in vectors::INVALID {
        assert_eq!(ecdh_check::mul_point(&k, &hex(point)), None, "{point}");
    }
}
