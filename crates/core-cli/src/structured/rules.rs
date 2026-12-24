//! Construct a feasible numeric domain before drawing values.
use super::*;

#[derive(Clone)]
pub(super) struct Rule {
    op: String,
    rhs: Expr,
    pub(super) lhs: Option<Expr>,
    factor: Option<Expr>,
}

pub(super) fn compile(spec: &Value, scope: &Bounds) -> io::Result<Vec<Rule>> {
    let Some(raw) = spec.get("rules") else {
        return Ok(vec![]);
    };
    let kind = spec["type"].as_str().unwrap_or("");
    let list = raw
        .as_array()
        .filter(|v| v.len() <= 32)
        .ok_or_else(|| bad("Tối đa 32 ràng buộc mỗi biến."))?;
    let mut result = Vec::new();
    for r in list {
        let op = r["op"].as_str().unwrap_or("");
        let valid = match op {
            "sum=" | "sum<=" | "sum>=" => matches!(kind, "array" | "matrix"),
            "=" | "!=" | "<" | ">" | "<=" | ">=" | "multiple" | "odd" | "even" => {
                matches!(kind, "int" | "array" | "matrix" | "tree" | "graph")
            }
            _ => false,
        };
        if !valid || (matches!(kind, "tree" | "graph") && spec.get("weight").is_none()) {
            return Err(bad(
                "Ràng buộc không phù hợp kiểu biến hoặc thiếu trọng số.",
            ));
        }
        let rhs = Expr::parse(&text(&r["rhs"])?)?;
        let lhs = if let Some(v) = r.get("lhs") {
            if kind != "int" || !matches!(op, "=" | "!=" | "<" | ">" | "<=" | ">=") {
                return Err(bad("Điều kiện biểu thức cần một biến số nguyên."));
            }
            Some(Expr::parse(&text(v)?)?)
        } else {
            None
        };
        let mut names = HashSet::new();
        rhs.variables(&mut names);
        if let Some(e) = &lhs {
            e.variables(&mut names);
        }
        for n in names {
            if !scope.contains_key(&n) && !(lhs.is_some() && spec["name"] == n) {
                return Err(bad(format!("Ràng buộc dùng biến ngoài phạm vi: {n}.")));
            }
        }
        // A product bound such as n*m <= 100000 should narrow m before drawing it.
        let mut rhs_names = HashSet::new();
        rhs.variables(&mut rhs_names);
        let current = spec["name"].as_str().unwrap_or("");
        let factor = match &lhs {
            Some(Expr::Binary(b'*', a, b)) if !rhs_names.contains(current) => {
                let is_current = |x: &Expr| matches!(x,Expr::Variable(n) if n==current);
                let other = if is_current(a) {
                    Some(b)
                } else if is_current(b) {
                    Some(a)
                } else {
                    None
                };
                other.and_then(|e| {
                    let mut vars = HashSet::new();
                    e.variables(&mut vars);
                    (!vars.contains(current)).then(|| (**e).clone())
                })
            }
            _ => None,
        };
        result.push(Rule {
            factor,
            op: op.into(),
            rhs,
            lhs,
        });
    }
    Ok(result)
}

pub(super) fn verify(rules: &[Rule], scope: &Values) -> io::Result<()> {
    for rule in rules {
        let Some(lhs) = &rule.lhs else { continue };
        let (a, b) = (lhs.value(scope)?, rule.rhs.value(scope)?);
        let ok = match rule.op.as_str() {
            "=" => a == b,
            "!=" => a != b,
            "<" => a < b,
            ">" => a > b,
            "<=" => a <= b,
            _ => a >= b,
        };
        if !ok {
            return Err(bad(format!("Điều kiện không đạt ({a} {} {b}).", rule.op)));
        }
    }
    Ok(())
}

fn number(n: &Integer) -> io::Result<i128> {
    n.to_string().parse::<i64>().map(i128::from).map_err(|_| {
        bad("Ràng buộc miền nâng cao cần số nguyên 64 bit. Dùng cận thường cho BigNum.")
    })
}

pub(super) fn integer(n: i128) -> Integer {
    Integer::parse(&n.to_string()).unwrap()
}

#[derive(Default)]
pub(super) struct Domain {
    first: i128,
    last: i128,
    step: i128,
    excluded: Vec<i128>,
    sum_min: Option<i128>,
    sum_max: Option<i128>,
}

impl Domain {
    pub fn build(
        rules: &[Rule],
        scope: &Values,
        min: &Integer,
        max: &Integer,
        pattern: &str,
    ) -> io::Result<Self> {
        let (mut lo, mut hi) = (number(min)?, number(max)?);
        let mut d = Self {
            step: 1,
            ..Self::default()
        };
        // Numeric group constraints apply to actual values, never to their ranks.
        let mut odd = pattern == "odd";
        match pattern {
            "even" => d.step = 2,
            "zero" => {
                lo = lo.max(0);
                hi = hi.min(0);
            }
            "positive" => lo = lo.max(1),
            "negative" => hi = hi.min(-1),
            "nonzero" => d.excluded.push(0),
            "sparse_zero" | "single_nonzero" => {
                return Err(bad(
                    "Nhóm thưa số 0 không kết hợp với miền đã lọc. Hãy chọn nhóm khác.",
                ))
            }
            _ => (),
        }
        for r in rules {
            if r.lhs.is_some() {
                if let Some(factor) = &r.factor {
                    let k = factor.value(scope)?;
                    if k > 0 {
                        let target = r.rhs.value(scope)?;
                        let q = target.div_euclid(k);
                        let exact = target.rem_euclid(k) == 0;
                        match r.op.as_str() {
                            "<=" => hi = hi.min(q),
                            "<" => hi = hi.min(q.saturating_sub(i128::from(exact))),
                            ">=" => lo = lo.max(q.saturating_add(i128::from(!exact))),
                            ">" => lo = lo.max(q.saturating_add(1)),
                            "=" if !exact => return Err(bad("Tích không chia hết cho thừa số.")),
                            "=" => {
                                lo = lo.max(q);
                                hi = hi.min(q);
                            }
                            "!=" if exact => d.excluded.push(q),
                            _ => (),
                        }
                    }
                }
                continue;
            }
            let v = r.rhs.value(scope)?;
            match r.op.as_str() {
                ">" => lo = lo.max(v.saturating_add(1)),
                "<" => hi = hi.min(v.saturating_sub(1)),
                ">=" => lo = lo.max(v),
                "<=" => hi = hi.min(v),
                "=" => {
                    lo = lo.max(v);
                    hi = hi.min(v);
                }
                "!=" => d.excluded.push(v),
                "odd" => odd = true,
                "even" | "multiple" => {
                    let k = if r.op == "even" { 2 } else { v };
                    if k <= 0 || k > i64::MAX as i128 {
                        return Err(bad("Ước số phải dương và vừa 64 bit."));
                    }
                    let (mut a, mut b) = (d.step, k);
                    while b != 0 {
                        (a, b) = (b, a % b);
                    }
                    d.step = d.step / a * k;
                    if d.step > i64::MAX as i128 {
                        return Err(bad("Bội chung vượt 64 bit."));
                    }
                }
                "sum=" | "sum<=" | "sum>=" => {
                    if r.op != "sum<=" {
                        d.sum_min = Some(d.sum_min.map_or(v, |old| old.max(v)));
                    }
                    if r.op != "sum>=" {
                        d.sum_max = Some(d.sum_max.map_or(v, |old| old.min(v)));
                    }
                }
                _ => unreachable!(),
            }
        }
        if lo > hi || odd && d.step % 2 == 0 {
            return Err(bad("Ràng buộc mâu thuẫn, miền rỗng."));
        }
        let offset = if odd { d.step } else { 0 };
        if odd {
            d.step *= 2;
        }
        d.first = lo + (offset - lo).rem_euclid(d.step);
        d.last = hi - (hi - offset).rem_euclid(d.step);
        d.excluded
            .retain(|&v| v >= d.first && v <= d.last && (v - d.first) % d.step == 0);
        d.excluded.sort_unstable();
        d.excluded.dedup();
        if d.first > d.last || d.len() == 0 {
            return Err(bad("Không còn giá trị sau khi áp dụng ràng buộc."));
        }
        Ok(d)
    }

    pub fn contains(&self, v: i128) -> bool {
        v >= self.first
            && v <= self.last
            && (v - self.first) % self.step == 0
            && !self.excluded.contains(&v)
    }
    pub fn has_sum(&self) -> bool {
        self.sum_min.is_some() || self.sum_max.is_some()
    }
    pub fn len(&self) -> i128 {
        (self.last - self.first) / self.step + 1 - self.excluded.len() as i128
    }

    pub fn at(&self, index: i128) -> Integer {
        let mut v = self.first + index * self.step;
        for &hole in &self.excluded {
            if hole > v {
                break;
            }
            v += self.step;
        }
        integer(v)
    }

    pub fn draw(
        &self,
        rng: &mut Random,
        count: usize,
        unique: bool,
        pattern: &str,
        distribution: &str,
    ) -> io::Result<Vec<Integer>> {
        if unique && self.len() < count as i128 {
            return Err(bad("Miền sau lọc không đủ phần tử không trùng."));
        }
        if self.sum_min.is_some() || self.sum_max.is_some() {
            return self.sum_values(rng, count, unique, pattern);
        }
        let pattern = match pattern {
            "odd" | "even" | "positive" | "negative" | "nonzero" | "zero" => "random",
            other => other,
        };
        let (a, b) = (Integer::zero(), integer(self.len() - 1));
        generator::validate_values(&a, &b, pattern, count, unique)?;
        let indices = if unique {
            generator::unique_values(rng, &a, &b, count, pattern, distribution)
        } else {
            generator::numbers(rng, &a, &b, count, pattern, distribution)
        };
        Ok(indices
            .into_iter()
            .map(|i| self.at(i.to_string().parse().unwrap()))
            .collect())
    }

    // Reserve a staircase for distinct values. The remainder is a bounded
    // nondecreasing partition, so every prefix leaves a feasible suffix.
    fn sum_values(
        &self,
        rng: &mut Random,
        count: usize,
        unique: bool,
        pattern: &str,
    ) -> io::Result<Vec<Integer>> {
        let n = count as i128;
        let gap = i128::from(unique);
        let cap = (self.last - self.first) / self.step - gap * (n - 1);
        let base = n * self.first + gap * n * (n - 1) / 2 * self.step;
        let top = base + n * cap * self.step;
        let low = self.sum_min.unwrap_or(base).max(base);
        let high = self.sum_max.unwrap_or(top).min(top);
        if low > high {
            return Err(bad("Tổng yêu cầu nằm ngoài miền khả thi."));
        }
        let start = (low - base + self.step - 1) / self.step;
        let end = (high - base) / self.step;
        if start > end {
            return Err(bad("Tổng không tương thích bước nhảy."));
        }
        let mut rest = pick(rng, start, end, pattern);
        let mut floor = 0;
        let mut out = Vec::with_capacity(count);
        for i in 0..n {
            let left = n - i;
            let lower = floor.max(rest - cap * (left - 1));
            let upper = rest / left;
            let x = pick(rng, lower, upper, pattern);
            let v = self.first + (x + i * gap) * self.step;
            if self.excluded.contains(&v) {
                return Err(bad("Tổng và các giá trị bị loại không khớp."));
            }
            out.push(integer(v));
            floor = x;
            rest -= x;
        }
        if !matches!(pattern, "min" | "max" | "ascending" | "descending") {
            shuffle(&mut out, rng);
        }
        Ok(out)
    }
}

pub(super) fn pick(rng: &mut Random, lo: i128, hi: i128, pattern: &str) -> i128 {
    match pattern {
        "min" => lo,
        "max" => hi,
        "near_min" => (lo + 1).min(hi),
        "near_max" => (hi - 1).max(lo),
        _ if hi == lo => lo,
        _ => {
            lo + (((rng.next() as u128) << 64 | rng.next() as u128) % ((hi - lo + 1) as u128))
                as i128
        }
    }
}
