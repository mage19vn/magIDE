//! Signed decimal integers for generator bounds. Only exact add/subtract/order/sampling are needed.
use std::{cmp::Ordering, fmt};

const BASE: u64 = 1_000_000_000;

#[derive(Clone, Debug, Eq, PartialEq, Hash)]
pub struct Integer {
    negative: bool,
    // Little-endian base 10^9; no high zero limbs, zero has an empty magnitude.
    limbs: Vec<u32>,
}

impl Integer {
    pub fn zero() -> Self {
        Self {
            negative: false,
            limbs: Vec::new(),
        }
    }
    pub fn from_u64(mut value: u64) -> Self {
        let mut limbs = Vec::new();
        while value != 0 {
            limbs.push((value % BASE) as u32);
            value /= BASE;
        }
        Self {
            negative: false,
            limbs,
        }
    }
    pub fn parse(text: &str) -> Option<Self> {
        let (negative, digits) = match text.as_bytes().first() {
            Some(b'-') => (true, &text[1..]),
            Some(b'+') => (false, &text[1..]),
            _ => (false, text),
        };
        if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        let digits = digits.trim_start_matches('0');
        let mut limbs = Vec::with_capacity(digits.len().div_ceil(9));
        let mut end = digits.len();
        while end != 0 {
            let start = end.saturating_sub(9);
            limbs.push(digits[start..end].parse().ok()?);
            end = start;
        }
        Some(Self {
            negative: negative && !limbs.is_empty(),
            limbs,
        })
    }
    fn normalize(mut self) -> Self {
        while self.limbs.last() == Some(&0) {
            self.limbs.pop();
        }
        self.negative &= !self.limbs.is_empty();
        self
    }
    fn magnitude_cmp(&self, other: &Self) -> Ordering {
        self.limbs
            .len()
            .cmp(&other.limbs.len())
            .then_with(|| self.limbs.iter().rev().cmp(other.limbs.iter().rev()))
    }
    pub fn decimal_len(&self) -> usize {
        self.limbs.last().map_or(1, |top| {
            (self.limbs.len() - 1) * 9 + top.ilog10() as usize + 1 + usize::from(self.negative)
        })
    }
    pub fn to_u64(&self) -> Option<u64> {
        if self.negative {
            return None;
        }
        self.limbs.iter().rev().try_fold(0u64, |n, limb| {
            n.checked_mul(BASE)?.checked_add(*limb as u64)
        })
    }
    pub fn add(&self, other: &Self) -> Self {
        if self.negative == other.negative {
            let mut limbs = Vec::with_capacity(self.limbs.len().max(other.limbs.len()) + 1);
            let mut carry = 0;
            for i in 0..self.limbs.len().max(other.limbs.len()) {
                let value = self.limbs.get(i).copied().unwrap_or(0) as u64
                    + other.limbs.get(i).copied().unwrap_or(0) as u64
                    + carry;
                limbs.push((value % BASE) as u32);
                carry = value / BASE;
            }
            if carry != 0 {
                limbs.push(carry as u32);
            }
            Self {
                negative: self.negative,
                limbs,
            }
        } else {
            let (larger, smaller) = if self.magnitude_cmp(other) == Ordering::Less {
                (other, self)
            } else {
                (self, other)
            };
            let mut limbs = Vec::with_capacity(larger.limbs.len());
            let mut borrow = 0i64;
            for (i, limb) in larger.limbs.iter().enumerate() {
                let mut value =
                    *limb as i64 - smaller.limbs.get(i).copied().unwrap_or(0) as i64 - borrow;
                borrow = i64::from(value < 0);
                if value < 0 {
                    value += BASE as i64;
                }
                limbs.push(value as u32);
            }
            Self {
                negative: larger.negative,
                limbs,
            }
            .normalize()
        }
    }
    pub fn sub(&self, other: &Self) -> Self {
        let mut negative = other.clone();
        if !negative.limbs.is_empty() {
            negative.negative = !negative.negative;
        }
        self.add(&negative)
    }
    pub fn add_small(&self, value: u64) -> Self {
        self.add(&Self::from_u64(value))
    }
    pub fn sub_small(&self, value: u64) -> Self {
        self.sub(&Self::from_u64(value))
    }
    pub fn is_even(&self) -> bool {
        self.limbs.first().copied().unwrap_or(0) % 2 == 0
    }
    pub fn half_nonnegative(&self) -> Self {
        assert!(!self.negative);
        let mut limbs = vec![0; self.limbs.len()];
        let mut carry = 0u64;
        for i in (0..limbs.len()).rev() {
            let value = carry * BASE + self.limbs[i] as u64;
            limbs[i] = (value / 2) as u32;
            carry = value % 2;
        }
        Self {
            negative: false,
            limbs,
        }
        .normalize()
    }

    /// Uniform rejection sampling. Small ranges retain the original SplitMix64 draw sequence.
    pub fn random_below(n: &Self, mut sample: impl FnMut(u64) -> u64) -> Self {
        assert!(!n.negative && !n.limbs.is_empty());
        if let Some(bound) = n.to_u64() {
            return Self::from_u64(sample(bound));
        }
        loop {
            let mut limbs = vec![0; n.limbs.len()];
            let last = limbs.len() - 1;
            limbs[last] = sample(n.limbs[last] as u64 + 1) as u32;
            for limb in limbs[..last].iter_mut().rev() {
                *limb = sample(BASE) as u32;
            }
            let candidate = Self {
                negative: false,
                limbs,
            }
            .normalize();
            if candidate < *n {
                return candidate;
            }
        }
    }
}
impl Ord for Integer {
    fn cmp(&self, other: &Self) -> Ordering {
        if self.negative != other.negative {
            return other.negative.cmp(&self.negative);
        }
        let magnitude = self.magnitude_cmp(other);
        if self.negative {
            magnitude.reverse()
        } else {
            magnitude
        }
    }
}
impl PartialOrd for Integer {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}
impl fmt::Display for Integer {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.negative {
            write!(f, "-")?;
        }
        let mut limbs = self.limbs.iter().rev();
        write!(f, "{}", limbs.next().unwrap_or(&0))?;
        for limb in limbs {
            write!(f, "{limb:09}")?;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn n(s: &str) -> Integer {
        Integer::parse(s).unwrap()
    }
    #[test]
    fn carries_borrows_signs_and_normalization() {
        for (a, b, sum) in [
            (
                "999999999999999999999999999999999999",
                "1",
                "1000000000000000000000000000000000000",
            ),
            (
                "1000000000000000000000000000000000000",
                "-1",
                "999999999999999999999999999999999999",
            ),
            (
                "-999999999999999999999999999999999999",
                "-1",
                "-1000000000000000000000000000000000000",
            ),
            (
                "-999999999999999999999999999999999999",
                "1000000000000000000000000000000000000",
                "1",
            ),
            ("-10", "10", "0"),
            ("0", "-1", "-1"),
            ("-3", "1", "-2"),
        ] {
            assert_eq!(n(a).add(&n(b)), n(sum));
            assert_eq!(n(sum).sub(&n(b)), n(a));
        }
        assert_eq!(n("-000"), n("+0"));
        assert_eq!(n("+000123").to_string(), "123");
        for invalid in ["", "+", "-", "1.5", "1e50", "١٢", " 12"] {
            assert!(Integer::parse(invalid).is_none());
        }
        let text = "9".repeat(6000);
        assert_eq!(n(&text).to_string(), text);
        assert_eq!(n(&text).add_small(1).decimal_len(), 6001);
        assert_eq!(n("18446744073709551615").to_u64(), Some(u64::MAX));
        assert_eq!(n("18446744073709551616").to_u64(), None);
        assert_eq!(
            n("18446744073709551615").half_nonnegative(),
            n("9223372036854775807")
        );
        assert_eq!(
            n("1000000000000000000000000000000000000").half_nonnegative(),
            n("500000000000000000000000000000000000")
        );
        assert!(n("-1000000000000000000000000000000000000").is_even());
        assert!(!n("-1000000000000000000000000000000000001").is_even());
    }
    #[test]
    fn signed_order_matches_small_integer_arithmetic() {
        for a in -150i64..150 {
            for b in [-151i64, -150, -1, 0, 1, 150, 151] {
                let (left, right) = (n(&a.to_string()), n(&b.to_string()));
                assert_eq!(left.cmp(&right), a.cmp(&b));
                assert_eq!(left.add(&right), n(&(a + b).to_string()));
                assert_eq!(left.sub(&right), n(&(a - b).to_string()));
            }
        }
    }
}
