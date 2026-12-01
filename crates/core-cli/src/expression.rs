//! Small checked expression language for dimensions and dependent bounds; no eval or code execution.
use std::{collections::HashMap, io};
pub type Bounds = HashMap<String, (i128, i128)>;
pub type Values = HashMap<String, i128>;
fn invalid(s: impl Into<String>) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, s.into())
}
#[derive(Clone, Debug)]
pub enum Expr {
    Number(i128),
    Variable(String),
    Binary(u8, Box<Expr>, Box<Expr>),
    Function(bool, Box<Expr>, Box<Expr>),
}
impl Expr {
    pub fn variables(&self, names: &mut std::collections::HashSet<String>) {
        match self {
            Self::Variable(n) => {
                names.insert(n.clone());
            }
            Self::Binary(_, a, b) | Self::Function(_, a, b) => {
                a.variables(names);
                b.variables(names);
            }
            _ => (),
        }
    }
    pub fn parse(text: &str) -> io::Result<Self> {
        if text.len() > 256 {
            return Err(invalid("Biểu thức tối đa 256 ký tự."));
        }
        let mut parser = Parser {
            bytes: text.as_bytes(),
            at: 0,
            depth: 0,
        };
        let expr = parser.sum()?;
        parser.space();
        if parser.at != parser.bytes.len() {
            return Err(invalid(
                "Biểu thức hỗ trợ biến trước, + - * / %, ^, min(a,b), max(a,b).",
            ));
        }
        Ok(expr)
    }
    pub fn bounds(&self, values: &Bounds) -> io::Result<(i128, i128)> {
        match self {
            Self::Number(n) => Ok((*n, *n)),
            Self::Variable(name) => values.get(name).copied().ok_or_else(|| {
                invalid(format!(
                    "Biến {name} chưa được khai báo trước hoặc không dùng được làm kích thước."
                ))
            }),
            Self::Function(min, a, b) => {
                let (a, b) = (a.bounds(values)?, b.bounds(values)?);
                Ok(if *min {
                    (a.0.min(b.0), a.1.min(b.1))
                } else {
                    (a.0.max(b.0), a.1.max(b.1))
                })
            }
            Self::Binary(op, a, b) => {
                let (a, b) = (a.bounds(values)?, b.bounds(values)?);
                if [b'/', b'%'].contains(op) && b.0 <= 0 && b.1 >= 0 {
                    return Err(invalid("Mẫu số có thể bằng 0."));
                }
                if *op == b'^' {
                    if b.0 < 0 || b.1 > u32::MAX as i128 {
                        return Err(invalid("Số mũ phải nguyên không âm, trong miền u32."));
                    }
                    let mut bases = vec![a.0, a.1];
                    if a.0 <= 0 && a.1 >= 0 {
                        bases.push(0);
                    }
                    let mut powers = vec![b.0, b.1];
                    if b.0 < b.1 {
                        powers.extend([b.0 + 1, b.1 - 1]);
                    }
                    let mut results = vec![];
                    for x in bases {
                        for y in &powers {
                            results.push(
                                x.checked_pow(*y as u32)
                                    .ok_or_else(|| invalid("Biểu thức lũy thừa bị tràn số."))?,
                            );
                        }
                    }
                    return Ok((
                        *results.iter().min().unwrap(),
                        *results.iter().max().unwrap(),
                    ));
                }
                if *op == b'%' {
                    let max =
                        b.0.checked_abs()
                            .and_then(|x| Some(x.max(b.1.checked_abs()?) - 1))
                            .ok_or_else(|| invalid("Biểu thức modulo bị tràn số."))?;
                    return Ok((
                        if a.0 < 0 { -max } else { 0 },
                        if a.1 > 0 { max } else { 0 },
                    ));
                }
                let mut extremes = Vec::with_capacity(4);
                for x in [a.0, a.1] {
                    for y in [b.0, b.1] {
                        let n = match op {
                            b'+' => x.checked_add(y),
                            b'-' => x.checked_sub(y),
                            b'*' => x.checked_mul(y),
                            _ => x.checked_div(y),
                        };
                        extremes
                            .push(n.ok_or_else(|| invalid("Biểu thức kích thước bị tràn số."))?);
                    }
                }
                Ok((
                    *extremes.iter().min().unwrap(),
                    *extremes.iter().max().unwrap(),
                ))
            }
        }
    }
    pub fn value(&self, values: &Values) -> io::Result<i128> {
        match self {
            Self::Number(n) => Ok(*n),
            Self::Variable(name) => values
                .get(name)
                .copied()
                .ok_or_else(|| invalid(format!("Biến {name} chưa có giá trị."))),
            Self::Function(min, a, b) => {
                let (a, b) = (a.value(values)?, b.value(values)?);
                Ok(if *min { a.min(b) } else { a.max(b) })
            }
            Self::Binary(op, a, b) => {
                let (a, b) = (a.value(values)?, b.value(values)?);
                match op {
                    b'+' => a.checked_add(b),
                    b'-' => a.checked_sub(b),
                    b'*' => a.checked_mul(b),
                    b'^' => u32::try_from(b).ok().and_then(|n| a.checked_pow(n)),
                    b'%' => a.checked_rem(b),
                    _ => a.checked_div(b),
                }
                .ok_or_else(|| invalid("Biểu thức bị tràn số hoặc chia cho 0."))
            }
        }
    }
}
struct Parser<'a> {
    bytes: &'a [u8],
    at: usize,
    depth: usize,
}
impl Parser<'_> {
    fn space(&mut self) {
        while self.bytes.get(self.at).is_some_and(u8::is_ascii_whitespace) {
            self.at += 1;
        }
    }
    fn take(&mut self, b: u8) -> bool {
        self.space();
        if self.bytes.get(self.at) == Some(&b) {
            self.at += 1;
            true
        } else {
            false
        }
    }
    fn sum(&mut self) -> io::Result<Expr> {
        let mut value = self.product()?;
        loop {
            let op = if self.take(b'+') {
                b'+'
            } else if self.take(b'-') {
                b'-'
            } else {
                break;
            };
            value = Expr::Binary(op, Box::new(value), Box::new(self.product()?));
        }
        Ok(value)
    }
    fn product(&mut self) -> io::Result<Expr> {
        let mut value = self.unary()?;
        loop {
            let op = if self.take(b'*') {
                b'*'
            } else if self.take(b'/') {
                self.take(b'/');
                b'/'
            } else if self.take(b'%') {
                b'%'
            } else {
                break;
            };
            value = Expr::Binary(op, Box::new(value), Box::new(self.unary()?));
        }
        Ok(value)
    }
    fn unary(&mut self) -> io::Result<Expr> {
        self.depth += 1;
        if self.depth > 24 {
            return Err(invalid("Biểu thức lồng quá sâu."));
        }
        let result = if self.take(b'-') {
            Expr::Binary(b'-', Box::new(Expr::Number(0)), Box::new(self.unary()?))
        } else if self.take(b'+') {
            self.unary()?
        } else {
            let base = self.atom()?;
            self.space();
            let power = self.take(b'^')
                || if self.bytes.get(self.at..self.at + 2) == Some(b"**") {
                    self.at += 2;
                    true
                } else {
                    false
                };
            if power {
                Expr::Binary(b'^', Box::new(base), Box::new(self.unary()?))
            } else {
                base
            }
        };
        self.depth -= 1;
        Ok(result)
    }
    fn atom(&mut self) -> io::Result<Expr> {
        self.space();
        let result = if self.take(b'(') {
            let value = self.sum()?;
            if !self.take(b')') {
                return Err(invalid("Thiếu dấu ) trong biểu thức."));
            }
            value
        } else if self.bytes.get(self.at).is_some_and(u8::is_ascii_digit) {
            let start = self.at;
            while self.bytes.get(self.at).is_some_and(u8::is_ascii_digit) {
                self.at += 1;
            }
            Expr::Number(
                std::str::from_utf8(&self.bytes[start..self.at])
                    .unwrap()
                    .parse()
                    .map_err(|_| invalid("Hằng số kích thước quá lớn."))?,
            )
        } else {
            let start = self.at;
            if !self.bytes.get(self.at).is_some_and(u8::is_ascii_alphabetic) {
                return Err(invalid("Cần số nguyên hoặc tên biến trong biểu thức."));
            }
            while self
                .bytes
                .get(self.at)
                .is_some_and(|b| b.is_ascii_alphanumeric() || *b == b'_')
            {
                self.at += 1;
            }
            let name = std::str::from_utf8(&self.bytes[start..self.at])
                .unwrap()
                .to_string();
            if self.take(b'(') {
                if name != "min" && name != "max" {
                    return Err(invalid("Chỉ dùng hàm min/max trong kích thước."));
                }
                let a = self.sum()?;
                if !self.take(b',') {
                    return Err(invalid("Hàm min/max cần hai đối số."));
                }
                let b = self.sum()?;
                if !self.take(b')') {
                    return Err(invalid("Thiếu dấu ) của min/max."));
                }
                Expr::Function(name == "min", Box::new(a), Box::new(b))
            } else {
                Expr::Variable(name)
            }
        };
        Ok(result)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn arithmetic_dependencies_and_invalid_syntax() {
        let vars = HashMap::from([("n".into(), 10)]);
        for (s, expected) in [
            ("n-1", 9),
            ("min(20,n*(n-1)/2)", 20),
            ("max(0, 3-n)", 0),
            ("-2+3*4", 10),
            ("n^2", 100),
            ("2^3^2", 512),
            ("-2^2", -4),
            ("(-2)^2", 4),
            ("2**3", 8),
            ("n%3", 1),
        ] {
            assert_eq!(Expr::parse(s).unwrap().value(&vars).unwrap(), expected);
        }
        for s in ["__import__('os')", "f(n)", "n[0]", "n;1", "min(1)"] {
            assert!(Expr::parse(s).is_err());
        }
        assert!(Expr::parse("unknown+1").unwrap().value(&vars).is_err());
        assert!(Expr::parse("n/0").unwrap().value(&vars).is_err());
        assert!(Expr::parse("2^-1").unwrap().value(&vars).is_err());
        assert!(Expr::parse("2^128").unwrap().value(&vars).is_err());
        let bounds = HashMap::from([("n".into(), (-2, 3))]);
        assert_eq!(Expr::parse("n^2").unwrap().bounds(&bounds).unwrap(), (0, 9));
        assert_eq!(
            Expr::parse("(-2)^n")
                .unwrap()
                .bounds(&HashMap::from([("n".into(), (2, 4))]))
                .unwrap(),
            (-8, 16)
        );
    }
}
