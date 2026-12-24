//! Deterministic structured inputs. References are names of earlier integer fields, never expressions.
use crate::{decimal::Integer, digest::sha256};
use serde_json::{json, Value};
use std::{
    collections::{HashMap, HashSet},
    io,
};

const CELL_LIMIT: usize = 100_000;
const INPUT_LIMIT: usize = 1024 * 1024;
pub const PATTERNS: [&str; 24] = [
    "random",
    "min",
    "max",
    "near_min",
    "near_max",
    "zero",
    "equal",
    "ascending",
    "descending",
    "alternating",
    "few_distinct",
    "positive",
    "negative",
    "nonzero",
    "even",
    "odd",
    "palindrome",
    "almost_ascending",
    "almost_descending",
    "mountain",
    "valley",
    "sparse_zero",
    "single_nonzero",
    "runs",
];
fn invalid(message: impl Into<String>) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message.into())
}
fn name(value: &Value) -> io::Result<String> {
    let s = value.as_str().unwrap_or("");
    if s.is_empty()
        || s.len() > 40
        || !s.as_bytes()[0].is_ascii_alphabetic()
        || !s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
    {
        return Err(invalid(
            "Tên trường/nhóm: bắt đầu bằng chữ, dùng chữ không dấu, số hoặc _, tối đa 40 ký tự.",
        ));
    }
    Ok(s.to_string())
}
pub(crate) fn integer(value: &Value) -> io::Result<Integer> {
    let text = if let Some(s) = value.as_str() {
        s.to_string()
    } else if value.as_i64().is_some() || value.as_u64().is_some() {
        value.to_string()
    } else {
        return Err(invalid(
            "Cận phải là số nguyên thập phân; lưu cận BigNum bằng chuỗi JSON để giữ chính xác.",
        ));
    };
    if text.len() > INPUT_LIMIT {
        return Err(invalid("Cận số vượt dung lượng Input 1 MiB."));
    }
    Integer::parse(&text)
        .ok_or_else(|| invalid("Cận phải là số nguyên thập phân, có thể có dấu +/−."))
}
#[derive(Clone)]
enum Size {
    Constant(usize),
    Reference(String),
}
impl Size {
    fn parse(value: &Value, prior: &HashMap<String, (usize, usize)>) -> io::Result<Self> {
        if let Some(v) = value.as_u64().filter(|v| *v <= CELL_LIMIT as u64) {
            return Ok(Self::Constant(v as usize));
        }
        if let Some(s) = value.as_str() {
            if prior.contains_key(s) {
                return Ok(Self::Reference(s.to_string()));
            }
        }
        Err(invalid("Kích thước phải là hằng 0..100000 hoặc số nguyên đã khai báo trước có miền trong 0..100000."))
    }
    fn bounds(&self, prior: &HashMap<String, (usize, usize)>) -> (usize, usize) {
        match self {
            Self::Constant(n) => (*n, *n),
            Self::Reference(s) => {
                let (a, b) = prior[s];
                (a, b)
            }
        }
    }
    fn value(&self, values: &HashMap<String, usize>) -> usize {
        match self {
            Self::Constant(n) => *n,
            Self::Reference(s) => values[s],
        }
    }
}
#[derive(Clone)]
struct Field {
    sample_id: String,
    name: String,
    kind: String,
    min: Integer,
    max: Integer,
    length: Size,
    cols: Size,
    alphabet: Vec<char>,
    unique: bool,
    order: String,
    join: bool,
    max_cells: usize,
}
pub struct Config {
    fields: Vec<Field>,
    groups: Vec<Value>,
    seed: u64,
    sizes: HashSet<String>,
    hash: String,
    distribution: String,
    pub total: usize,
}
impl Config {
    pub fn parse(config: &Value) -> io::Result<Self> {
        let distribution = config["distribution"].as_str().unwrap_or("uniform");
        if !["uniform", "boundary", "near_zero", "clustered"].contains(&distribution) {
            return Err(invalid("Phân bố random không được hỗ trợ."));
        }
        let raw = config["fields"]
            .as_array()
            .filter(|v| !v.is_empty() && v.len() <= 32)
            .ok_or_else(|| invalid("Cần 1..32 trường Input."))?;
        let seed = config["seed"]
            .as_u64()
            .ok_or_else(|| invalid("Seed phải là số nguyên không âm (64 bit)."))?;
        let mut prior = HashMap::new();
        let mut seen = HashSet::new();
        let mut fields = Vec::new();
        let mut sizes = HashSet::new();
        let mut estimate = 0usize;
        for raw in raw {
            if raw.get("rules").is_some(){return Err(invalid("Ràng buộc cần engine structured-v1."));}
            let field_name = name(&raw["name"])?;
            if !seen.insert(field_name.clone()) {
                return Err(invalid("Tên trường bị trùng."));
            }
            let kind = raw["type"].as_str().unwrap_or("").to_string();
            if !["int", "array", "string", "matrix"].contains(&kind.as_str()) {
                return Err(invalid("Kiểu trường không hỗ trợ."));
            }
            let (min, max) = if kind != "string" {
                (integer(&raw["min"])?, integer(&raw["max"])?)
            } else {
                (Integer::zero(), Integer::zero())
            };
            if min > max {
                return Err(invalid(format!("{field_name}: min lớn hơn max.")));
            }
            let length = if kind == "int" {
                Size::Constant(1)
            } else {
                Size::parse(
                    &raw[if kind == "matrix" { "rows" } else { "length" }],
                    &prior,
                )?
            };
            let cols = if kind == "matrix" {
                Size::parse(&raw["cols"], &prior)?
            } else {
                Size::Constant(1)
            };
            for size in [&length, &cols] {
                if let Size::Reference(s) = size {
                    sizes.insert(s.clone());
                }
            }
            let max_cells = length
                .bounds(&prior)
                .1
                .checked_mul(cols.bounds(&prior).1)
                .filter(|n| *n <= CELL_LIMIT)
                .ok_or_else(|| invalid("Một trường vượt 100000 phần tử."))?;
            let alphabet = if kind == "string" {
                let value = raw["alphabet"].as_str().unwrap_or("");
                if value.is_empty()
                    || value.chars().count() > 256
                    || value.chars().any(char::is_control)
                {
                    return Err(invalid(
                        "Bảng chữ cái cần 1..256 ký tự, không chứa xuống dòng/ký tự điều khiển.",
                    ));
                }
                let mut chars: Vec<char> = value.chars().collect();
                chars.sort_unstable();
                chars.dedup();
                chars
            } else {
                Vec::new()
            };
            let unique = raw["unique"].as_bool().unwrap_or(false);
            if unique
                && (kind != "array"
                    || max.sub(&min).add_small(1) < Integer::from_u64(max_cells as u64))
            {
                return Err(invalid(
                    "Dãy không trùng cần miền giá trị đủ lớn cho độ dài lớn nhất.",
                ));
            }
            let order = raw["order"].as_str().unwrap_or("any").to_string();
            if !["any", "ascending", "descending"].contains(&order.as_str()) {
                return Err(invalid("Thứ tự dãy không hợp lệ."));
            }
            if kind != "array" && order != "any" {
                return Err(invalid("Ràng buộc thứ tự chỉ áp dụng cho dãy số."));
            }
            let join = raw["join_previous"].as_bool().unwrap_or(false);
            if join && (kind == "matrix" || fields.is_empty()) {
                return Err(invalid(
                    "Biến một dòng từ trường thứ hai mới có thể viết cùng dòng trước.",
                ));
            }
            let width = if kind == "string" {
                alphabet.iter().map(|c| c.len_utf8()).max().unwrap_or(1)
            } else {
                min.decimal_len().max(max.decimal_len()) + 1
            };
            estimate = estimate.saturating_add(max_cells.saturating_mul(width) + 2);
            if estimate > INPUT_LIMIT {
                return Err(invalid(
                    "Ước lượng Input lớn nhất vượt 1 MiB; giảm kích thước hoặc miền giá trị.",
                ));
            }
            if kind == "int" {
                if let (Some(a), Some(b)) = (min.to_u64(), max.to_u64()) {
                    if b <= CELL_LIMIT as u64 {
                        prior.insert(field_name.clone(), (a as usize, b as usize));
                    }
                }
            }
            fields.push(Field {
                sample_id: crate::sample::field_id(raw),
                name: field_name,
                kind,
                min,
                max,
                length,
                cols,
                alphabet,
                unique,
                order,
                join,
                max_cells,
            });
        }
        let groups = config["groups"]
            .as_array()
            .filter(|v| !v.is_empty() && v.len() <= 32)
            .ok_or_else(|| invalid("Chọn ít nhất một nhóm test."))?
            .clone();
        seen.clear();
        let mut total = 0;
        for group in &groups {
            if !seen.insert(name(&group["id"])?) {
                return Err(invalid("ID nhóm bị trùng."));
            }
            let count = group["count"]
                .as_u64()
                .filter(|n| (1..=500).contains(n))
                .ok_or_else(|| invalid("Mỗi nhóm cần 1..500 test."))?
                as usize;
            total += count;
            let pattern = group["pattern"].as_str().unwrap_or("");
            if !PATTERNS.contains(&pattern) {
                return Err(invalid("Nhóm biên không hỗ trợ."));
            }
            if !["auto", "min", "max", "random"]
                .contains(&group["size_mode"].as_str().unwrap_or("auto"))
            {
                return Err(invalid("Chế độ kích thước không hợp lệ."));
            }
            for field in &fields {
                if !sizes.contains(&field.name) {
                    if field.kind == "string"
                        && ["positive", "negative", "nonzero", "even", "odd"].contains(&pattern)
                    {
                        return Err(invalid(
                            "Nhóm dương/âm/khác 0/chẵn/lẻ chỉ dùng cho dữ liệu số.",
                        ));
                    }
                    if field.kind != "string" {
                        let domain = Domain::new(&field.min, &field.max, pattern)
                            .map_err(|e| invalid(format!("{}: {e}", field.name)))?;
                        if field.unique && domain.count < Integer::from_u64(field.max_cells as u64)
                        {
                            return Err(invalid(format!(
                                "{}: miền của nhóm {pattern} không đủ giá trị khác nhau.",
                                field.name
                            )));
                        }
                    }
                }
                if field.order != "any"
                    && ((pattern == "ascending" && field.order == "descending")
                        || (pattern == "descending" && field.order == "ascending")
                        || (pattern == "alternating"
                            && field.max_cells > 1
                            && field.min != field.max)
                        || ([
                            "palindrome",
                            "almost_ascending",
                            "almost_descending",
                            "mountain",
                            "valley",
                            "runs",
                            "sparse_zero",
                            "single_nonzero",
                        ]
                        .contains(&pattern)
                            && field.max_cells > 1
                            && field.min != field.max))
                {
                    return Err(invalid(format!(
                        "Nhóm {pattern} mâu thuẫn với thứ tự đã yêu cầu của {}.",
                        field.name
                    )));
                }
                if field.unique
                    && field.max_cells > 1
                    && [
                        "zero",
                        "equal",
                        "alternating",
                        "few_distinct",
                        "palindrome",
                        "sparse_zero",
                        "single_nonzero",
                        "runs",
                    ]
                    .contains(&pattern)
                {
                    return Err(invalid(format!("Nhóm {pattern} không dùng với dãy {} không trùng; bỏ nhóm hoặc bỏ tùy chọn không trùng.",field.name)));
                }
                if ["zero", "sparse_zero", "single_nonzero"].contains(&pattern)
                    && !sizes.contains(&field.name)
                {
                    if field.kind == "string"
                        && (!field.alphabet.contains(&'0')
                            || pattern == "single_nonzero" && field.alphabet.len() == 1)
                    {
                        return Err(invalid("Nhóm toàn 0 cần ký tự 0 trong bảng chữ cái."));
                    }
                    if field.kind != "string"
                        && !(field.min <= Integer::zero() && field.max >= Integer::zero())
                    {
                        return Err(invalid(format!(
                            "{}: nhóm toàn 0 nằm ngoài miền giá trị.",
                            field.name
                        )));
                    }
                }
            }
            if pattern == "zero" && fields.iter().all(|f| sizes.contains(&f.name)) {
                return Err(invalid("Không có trường dữ liệu cho nhóm toàn 0."));
            }
        }
        if total > 500 {
            return Err(invalid("Tổng số test sinh vượt 500."));
        }
        if let Some(target) = config.get("total_count") {
            if target.as_u64() != Some(total as u64) {
                return Err(invalid(
                    "Tổng test phải bằng test nhóm tình huống cộng phần random còn lại.",
                ));
            }
        }
        Ok(Self {
            fields,
            groups,
            seed,
            sizes,
            hash: sha256(&serde_json::to_vec(config)?),
            distribution: distribution.to_string(),
            total,
        })
    }
    #[cfg(test)]
    pub fn generate(&self, limit: usize) -> io::Result<Vec<Value>> {
        self.generate_cancellable(limit, || false)
    }
    pub fn generate_cancellable(
        &self,
        limit: usize,
        is_cancelled: impl FnMut() -> bool,
    ) -> io::Result<Vec<Value>> {
        self.generate_inner(limit, is_cancelled, None)
    }
    pub(crate) fn generate_inner(
        &self,
        limit: usize,
        mut is_cancelled: impl FnMut() -> bool,
        mut sample: Option<&mut crate::sample::Sample>,
    ) -> io::Result<Vec<Value>> {
        let mut tests = Vec::new();
        let mut bytes = 0;
        for group in &self.groups {
            let pattern = group["pattern"].as_str().unwrap();
            for index in 0..group["count"].as_u64().unwrap() {
                if is_cancelled() {
                    return Err(io::Error::new(
                        io::ErrorKind::Interrupted,
                        "Đã hủy sinh Input; bộ test cũ được giữ nguyên.",
                    ));
                }
                if tests.len() >= limit {
                    return Ok(tests);
                }
                let id = format!("g-{}-{:04}", group["id"].as_str().unwrap(), index + 1);
                let digest = sha256(format!("{}:{id}", self.seed).as_bytes());
                let seed = u64::from_str_radix(&digest[..16], 16).unwrap();
                let mut rng = Random(seed);
                let mut values = HashMap::new();
                let mut lines: Vec<String> = Vec::new();
                for field in &self.fields {
                    if is_cancelled() {
                        return Err(io::Error::new(
                            io::ErrorKind::Interrupted,
                            "Đã hủy sinh Input; bộ test cũ được giữ nguyên.",
                        ));
                    }
                    if let Some(view) = sample.as_deref_mut() {
                        view.next_field()?;
                        view.path.clear();
                        view.path.push(field.sample_id.clone());
                    }
                    let mut generated = Vec::new();
                    if field.kind == "int" {
                        let size_mode = group["size_mode"].as_str().unwrap_or("auto");
                        let choice = if self.sizes.contains(&field.name) && size_mode != "auto" {
                            size_mode
                        } else if self.sizes.contains(&field.name)
                            && !["min", "max", "near_min", "near_max"].contains(&pattern)
                        {
                            "random"
                        } else {
                            pattern
                        };
                        let value =
                            numeric(&mut rng, &field.min, &field.max, choice, &self.distribution);
                        if self.sizes.contains(&field.name) {
                            values.insert(field.name.clone(), value.to_u64().unwrap() as usize);
                        }
                        generated.push(value.to_string());
                    } else if field.kind == "string" {
                        let length = field.length.value(&values);
                        let length = sample
                            .as_deref_mut()
                            .map_or(length, |v| v.dimensions(length, 1).0);
                        let last = field.alphabet.len() - 1;
                        let constant = rng.below(field.alphabet.len() as u64) as usize;
                        let nonzero: Vec<_> = field
                            .alphabet
                            .iter()
                            .copied()
                            .filter(|c| *c != '0')
                            .collect();
                        let single = if pattern == "single_nonzero" {
                            rng.below(length.max(1) as u64) as usize
                        } else {
                            0
                        };
                        // Keep the old draw sequence when no new string pattern/distribution is selected.
                        let mut run = field.alphabet[constant];
                        let mut chars: Vec<char> = (0..length)
                            .map(|i| match pattern {
                                "min" => field.alphabet[0],
                                "max" => field.alphabet[last],
                                "near_min" => field.alphabet[1.min(last)],
                                "near_max" => field.alphabet[last.saturating_sub(1)],
                                "zero" => '0',
                                "equal" => field.alphabet[constant],
                                "alternating" => field.alphabet[if i % 2 == 0 { 0 } else { last }],
                                "few_distinct" => {
                                    field.alphabet[if rng.below(2) == 0 { 0 } else { last }]
                                }
                                "sparse_zero" => {
                                    if rng.below(10) != 0 || nonzero.is_empty() {
                                        '0'
                                    } else {
                                        nonzero[rng.below(nonzero.len() as u64) as usize]
                                    }
                                }
                                "single_nonzero" => {
                                    if i == single {
                                        nonzero[rng.below(nonzero.len() as u64) as usize]
                                    } else {
                                        '0'
                                    }
                                }
                                "runs" => {
                                    if i % 3 == 0 {
                                        run = field.alphabet[character_index(
                                            &mut rng,
                                            last + 1,
                                            &self.distribution,
                                            constant,
                                        )];
                                    }
                                    run
                                }
                                _ => {
                                    field.alphabet[character_index(
                                        &mut rng,
                                        last + 1,
                                        &self.distribution,
                                        constant,
                                    )]
                                }
                            })
                            .collect();
                        if pattern == "palindrome" {
                            for i in 0..length / 2 {
                                chars[length - 1 - i] = chars[i];
                            }
                        }
                        if ["ascending", "almost_ascending", "mountain"].contains(&pattern) {
                            chars.sort_unstable();
                        }
                        if ["descending", "almost_descending", "valley"].contains(&pattern) {
                            chars.sort_unstable_by(|a, b| b.cmp(a));
                        }
                        arrange(&mut chars, pattern, &mut rng);
                        generated.push(chars.into_iter().collect());
                    } else {
                        let rows = field.length.value(&values);
                        let cols = field.cols.value(&values);
                        let (rows, cols) = sample
                            .as_deref_mut()
                            .map_or((rows, cols), |v| v.dimensions(rows, cols));
                        let count = rows * cols;
                        let mut array = if field.unique {
                            unique_values(
                                &mut rng,
                                &field.min,
                                &field.max,
                                count,
                                pattern,
                                &self.distribution,
                            )
                        } else {
                            numbers(
                                &mut rng,
                                &field.min,
                                &field.max,
                                count,
                                pattern,
                                &self.distribution,
                            )
                        };
                        let order = if field.order == "any" {
                            pattern
                        } else {
                            field.order.as_str()
                        };
                        if ["ascending", "almost_ascending", "mountain"].contains(&order) {
                            array.sort_unstable();
                        }
                        if ["descending", "almost_descending", "valley"].contains(&order) {
                            array.sort_unstable_by(|a, b| b.cmp(a));
                        }
                        arrange(&mut array, order, &mut rng);
                        if field.kind == "matrix" {
                            for row in 0..rows {
                                generated.push(
                                    array[row * cols..(row + 1) * cols]
                                        .iter()
                                        .map(ToString::to_string)
                                        .collect::<Vec<_>>()
                                        .join(" "),
                                );
                            }
                        } else {
                            generated.push(
                                array
                                    .iter()
                                    .map(ToString::to_string)
                                    .collect::<Vec<_>>()
                                    .join(" "),
                            );
                        }
                    }
                    if let Some(view) = sample.as_deref_mut() {
                        for line in &generated {
                            view.push(line, field.join)?;
                        }
                    } else if field.join {
                        if let Some(last) = lines.last_mut() {
                            last.push(' ');
                            last.push_str(&generated[0]);
                        }
                    } else {
                        lines.extend(generated);
                    }
                }
                let input = lines.join("\n") + "\n";
                bytes += input.len();
                if input.len() > INPUT_LIMIT || bytes > 12 * 1024 * 1024 {
                    return Err(invalid(
                        "Bộ Input vượt dung lượng JSON; giảm số test hoặc kích thước.",
                    ));
                }
                tests.push(json!({"id":id,"input":input,"visibility":"private","provenance":{"engine":"splitmix64-v1","config_hash":self.hash,"seed":seed,"group":group["id"],"pattern":pattern,"size_mode":group["size_mode"],"index":index}}));
            }
        }
        Ok(tests)
    }
}
pub(crate) struct Random(pub(crate) u64);
impl Random {
    pub(crate) fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e3779b97f4a7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }
    pub(crate) fn below(&mut self, n: u64) -> u64 {
        let threshold = n.wrapping_neg() % n;
        loop {
            let x = self.next();
            if x >= threshold {
                return x % n;
            }
        }
    }
}
struct Domain {
    min: Integer,
    count: Integer,
    step_two: bool,
    skip_zero: bool,
}
pub(crate) fn validate_values(
    min: &Integer,
    max: &Integer,
    pattern: &str,
    count: usize,
    unique: bool,
) -> io::Result<()> {
    if min > max {
        return Err(invalid("Cận dưới lớn hơn cận trên."));
    }
    let domain = Domain::new(min, max, pattern)?;
    if ["zero", "sparse_zero", "single_nonzero"].contains(&pattern)
        && !(min <= &Integer::zero() && max >= &Integer::zero())
    {
        return Err(invalid("Nhóm chứa 0 nằm ngoài miền dữ liệu."));
    }
    if unique
        && (domain.count < Integer::from_u64(count as u64)
            || count > 1
                && [
                    "zero",
                    "equal",
                    "alternating",
                    "few_distinct",
                    "palindrome",
                    "sparse_zero",
                    "single_nonzero",
                    "runs",
                ]
                .contains(&pattern))
    {
        return Err(invalid(
            "Nhóm không phù hợp số lượng/ràng buộc không trùng.",
        ));
    }
    Ok(())
}
impl Domain {
    fn new(min: &Integer, max: &Integer, pattern: &str) -> io::Result<Self> {
        let (mut min, mut max) = (min.clone(), max.clone());
        if pattern == "positive" {
            min = min.max(Integer::from_u64(1));
        }
        if pattern == "negative" {
            max = max.min(Integer::zero().sub_small(1));
        }
        let step_two = ["even", "odd"].contains(&pattern);
        if step_two {
            let even = pattern == "even";
            if min.is_even() != even {
                min = min.add_small(1);
            }
            if max.is_even() != even {
                max = max.sub_small(1);
            }
        }
        if min > max {
            return Err(invalid(format!(
                "Miền không có giá trị cho nhóm {pattern}."
            )));
        }
        let mut count = max.sub(&min);
        if step_two {
            count = count.half_nonnegative();
        }
        count = count.add_small(1);
        let skip_zero = ["nonzero", "single_nonzero"].contains(&pattern)
            && min <= Integer::zero()
            && max >= Integer::zero();
        if skip_zero {
            count = count.sub_small(1);
        }
        if count == Integer::zero() {
            return Err(invalid(format!(
                "Miền không có giá trị khác 0 cho nhóm {pattern}."
            )));
        }
        Ok(Self {
            min,
            count,
            step_two,
            skip_zero,
        })
    }
    fn value(&self, index: &Integer) -> Integer {
        let offset = if self.step_two {
            index.add(index)
        } else {
            index.clone()
        };
        let value = self.min.add(&offset);
        if self.skip_zero && value >= Integer::zero() {
            value.add_small(1)
        } else {
            value
        }
    }
    fn cluster(&self, rng: &mut Random, distribution: &str) -> Option<Integer> {
        if distribution == "clustered" {
            Some(Integer::random_below(&self.count, |n| rng.below(n)))
        } else {
            None
        }
    }
    fn near_zero_index(&self) -> Integer {
        let distance = if self.min > Integer::zero() {
            Integer::zero()
        } else {
            Integer::zero().sub(&self.min)
        };
        let index = if self.step_two {
            distance.half_nonnegative()
        } else {
            distance
        };
        index.min(self.count.sub_small(1))
    }
    fn index(
        &self,
        rng: &mut Random,
        distribution: &str,
        cluster: Option<&Integer>,
        upper: &Integer,
    ) -> Integer {
        if distribution == "boundary" {
            match rng.below(4) {
                0 => return Integer::zero(),
                1 => return upper.clone(),
                _ => (),
            }
        }
        if ["near_zero", "clustered"].contains(&distribution) {
            let center = if let Some(center) = cluster {
                center.clone()
            } else {
                self.near_zero_index()
            }
            .min(upper.clone());
            let low = center.sub_small(16).max(Integer::zero());
            let high = center.add_small(16).min(upper.clone());
            return low.add(&Integer::random_below(&high.sub(&low).add_small(1), |n| {
                rng.below(n)
            }));
        }
        Integer::random_below(&upper.add_small(1), |n| rng.below(n))
    }
    fn draw(&self, rng: &mut Random, distribution: &str, cluster: Option<&Integer>) -> Integer {
        self.value(&self.index(rng, distribution, cluster, &self.count.sub_small(1)))
    }
}
fn fixed_numeric(min: &Integer, max: &Integer, pattern: &str) -> Option<Integer> {
    match pattern {
        "min" => Some(min.clone()),
        "max" => Some(max.clone()),
        "near_min" => Some(min.add_small(1).min(max.clone())),
        "near_max" => Some(max.sub_small(1).max(min.clone())),
        "zero" => Some(Integer::zero()),
        _ => None,
    }
}
pub(crate) fn numeric(
    rng: &mut Random,
    min: &Integer,
    max: &Integer,
    pattern: &str,
    distribution: &str,
) -> Integer {
    if let Some(value) = fixed_numeric(min, max, pattern) {
        return value;
    }
    if pattern == "sparse_zero" && (rng.below(10) != 0 || min == max) {
        return Integer::zero();
    }
    let domain = Domain::new(
        min,
        max,
        if pattern == "sparse_zero" {
            "nonzero"
        } else {
            pattern
        },
    )
    .unwrap();
    let cluster = domain.cluster(rng, distribution);
    domain.draw(rng, distribution, cluster.as_ref())
}
pub(crate) fn numbers(
    rng: &mut Random,
    min: &Integer,
    max: &Integer,
    count: usize,
    pattern: &str,
    distribution: &str,
) -> Vec<Integer> {
    let domain = Domain::new(min, max, pattern).unwrap();
    let cluster = domain.cluster(rng, distribution);
    let same = domain.draw(rng, distribution, cluster.as_ref());
    if pattern == "palindrome" {
        let mut values: Vec<Integer> = Vec::with_capacity(count);
        for i in 0..count {
            let value = if i < count.div_ceil(2) {
                domain.draw(rng, distribution, cluster.as_ref())
            } else {
                values[count - 1 - i].clone()
            };
            values.push(value);
        }
        return values;
    }
    let single = if pattern == "single_nonzero" {
        rng.below(count.max(1) as u64) as usize
    } else {
        0
    };
    let nonzero = if ["sparse_zero", "single_nonzero"].contains(&pattern) {
        Domain::new(min, max, "nonzero").ok()
    } else {
        None
    };
    let mut run = same.clone();
    (0..count)
        .map(|i| match pattern {
            "equal" => same.clone(),
            "alternating" => {
                if i % 2 == 0 {
                    min.clone()
                } else {
                    max.clone()
                }
            }
            "few_distinct" => {
                if rng.below(2) == 0 {
                    min.clone()
                } else {
                    max.clone()
                }
            }
            "sparse_zero" => {
                if rng.below(10) != 0 || nonzero.is_none() {
                    Integer::zero()
                } else {
                    nonzero.as_ref().unwrap().draw(rng, distribution, None)
                }
            }
            "single_nonzero" => {
                if i == single {
                    nonzero.as_ref().unwrap().draw(rng, distribution, None)
                } else {
                    Integer::zero()
                }
            }
            "runs" => {
                if i % 3 == 0 {
                    run = domain.draw(rng, distribution, cluster.as_ref());
                }
                run.clone()
            }
            _ => fixed_numeric(min, max, pattern)
                .unwrap_or_else(|| domain.draw(rng, distribution, cluster.as_ref())),
        })
        .collect()
}
pub(crate) fn unique_values(
    rng: &mut Random,
    min: &Integer,
    max: &Integer,
    count: usize,
    pattern: &str,
    distribution: &str,
) -> Vec<Integer> {
    if pattern == "zero" {
        return vec![Integer::zero(); count];
    }
    let domain = Domain::new(min, max, pattern).unwrap();
    let span = &domain.count;
    let count_integer = Integer::from_u64(count as u64);
    if ["min", "near_min"].contains(&pattern) {
        let start = if pattern == "near_min" && count_integer < *span {
            min.add_small(1)
        } else {
            min.clone()
        };
        return (0..count).map(|i| start.add_small(i as u64)).collect();
    }
    if ["max", "near_max"].contains(&pattern) {
        let start = if pattern == "near_max" && count_integer < *span {
            max.sub_small(1)
        } else {
            max.clone()
        };
        return (0..count).map(|i| start.sub_small(i as u64)).collect();
    }
    let mut seen = HashSet::new();
    let mut result = Vec::new();
    let cluster = domain.cluster(rng, distribution);
    // A focused window must have room for all unique values. Sampling a tiny window
    // with Floyd's collision fallback would otherwise push most values to the far bound.
    let mut sampling_span = domain.count.clone();
    let mut offset = Integer::zero();
    let mut sampler = distribution;
    if ["near_zero", "clustered"].contains(&distribution) {
        let center = cluster.clone().unwrap_or_else(|| domain.near_zero_index());
        let radius = (count as u64).max(16);
        offset = center.sub_small(radius).max(Integer::zero());
        let high = center.add_small(radius).min(domain.count.sub_small(1));
        sampling_span = high.sub(&offset).add_small(1);
        sampler = "uniform";
    }
    let mut j = sampling_span.sub(&count_integer);
    for _ in 0..count {
        let x = domain.index(rng, sampler, None, &j);
        let x = if seen.contains(&x) { j.clone() } else { x };
        result.push(domain.value(&offset.add(&x)));
        seen.insert(x);
        j = j.add_small(1);
    }
    for i in (1..result.len()).rev() {
        let j = rng.below((i + 1) as u64) as usize;
        result.swap(i, j);
    }
    result
}
fn character_index(rng: &mut Random, count: usize, distribution: &str, center: usize) -> usize {
    match distribution {
        "boundary" => match rng.below(4) {
            0 => 0,
            1 => count - 1,
            _ => rng.below(count as u64) as usize,
        },
        "near_zero" => rng.below(count.min(3) as u64) as usize,
        "clustered" => {
            let low = center.saturating_sub(1);
            low + rng.below((center + 2).min(count).saturating_sub(low) as u64) as usize
        }
        _ => rng.below(count as u64) as usize,
    }
}
pub(crate) fn arrange<T: Ord>(values: &mut [T], pattern: &str, rng: &mut Random) {
    if ["almost_ascending", "almost_descending"].contains(&pattern) && values.len() > 1 {
        let start = rng.below((values.len() - 1) as u64) as usize;
        for step in 0..values.len() - 1 {
            let index = (start + step) % (values.len() - 1);
            if values[index] != values[index + 1] {
                values.swap(index, index + 1);
                break;
            }
        }
    }
    if ["mountain", "valley"].contains(&pattern) {
        let middle = values.len().div_ceil(2);
        values[middle..].reverse();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    pub fn config() -> Value {
        json!({"seed":2027,"fields":[{"name":"n","type":"int","min":1,"max":5},{"name":"a","type":"array","length":"n","min":-2,"max":2}],"groups":[{"id":"small","pattern":"min","count":1,"size_mode":"auto"},{"id":"large","pattern":"max","count":1,"size_mode":"auto"},{"id":"random","pattern":"random","count":3,"size_mode":"auto"}]})
    }
    #[test]
    fn boundaries_and_stable_group_seeds() {
        let c = config();
        let a = Config::parse(&c).unwrap().generate(500).unwrap();
        assert_eq!(a[0]["input"], "1\n-2\n");
        assert_eq!(a[1]["input"], "5\n2 2 2 2 2\n");
        let mut b = c.clone();
        b["groups"].as_array_mut().unwrap().remove(0);
        let remaining = Config::parse(&b).unwrap().generate(500).unwrap();
        for (left, right) in a[1..].iter().zip(&remaining) {
            assert_eq!(left["input"], right["input"]);
            assert_eq!(left["provenance"]["seed"], right["provenance"]["seed"]);
        }
        assert_eq!(a[2]["input"], "4\n-2 0 2 2\n");
        assert_eq!(a, Config::parse(&c).unwrap().generate(500).unwrap());
    }
    #[test]
    fn impossible_references_and_unique_are_rejected() {
        let mut c = config();
        c["fields"][1]["length"] = json!("missing");
        assert!(Config::parse(&c).is_err());
        let mut c = config();
        c["fields"][1]["unique"] = json!(true);
        c["fields"][0]["max"] = json!(6);
        assert!(Config::parse(&c).is_err());
        let mut c = config();
        c["groups"][0]["pattern"] = json!("zero");
        assert!(Config::parse(&c).is_ok());
        c["fields"][1]["min"] = json!(1);
        assert!(Config::parse(&c).is_err());
    }
    #[test]
    fn matrix_and_string_sizes() {
        let c = json!({"seed":1,"fields":[{"name":"n","type":"int","min":2,"max":2},{"name":"m","type":"matrix","rows":"n","cols":3,"min":0,"max":9},{"name":"s","type":"string","length":"n","alphabet":"ab"}],"groups":[{"id":"max","pattern":"max","count":1}]});
        assert_eq!(
            Config::parse(&c).unwrap().generate(3).unwrap()[0]["input"],
            "2\n9 9 9\n9 9 9\nbb\n"
        );
    }
    #[test]
    fn unique_random_has_no_duplicates() {
        let mut c = config();
        c["fields"][1]["unique"] = json!(true);
        for t in Config::parse(&c).unwrap().generate(500).unwrap() {
            let s = t["input"].as_str().unwrap();
            let mut l = s.lines();
            let n: usize = l.next().unwrap().parse().unwrap();
            let a: HashSet<_> = l.next().unwrap().split_whitespace().collect();
            assert_eq!(n, a.len());
        }
    }
    #[test]
    fn every_boundary_pattern_respects_values_and_order() {
        let mut c = config();
        c["fields"][0]["min"] = json!(3);
        c["fields"][0]["max"] = json!(3);
        c["groups"] = json!(PATTERNS
            .iter()
            .map(|p| json!({"id":p,"pattern":p,"count":1}))
            .collect::<Vec<_>>());
        for test in Config::parse(&c).unwrap().generate(500).unwrap() {
            let input = test["input"].as_str().unwrap();
            let numbers: Vec<i64> = input
                .split_whitespace()
                .skip(1)
                .map(|x| x.parse().unwrap())
                .collect();
            assert_eq!(numbers.len(), 3);
            assert!(numbers.iter().all(|n| (-2..=2).contains(n)));
            match test["provenance"]["pattern"].as_str().unwrap() {
                "zero" => assert_eq!(numbers, vec![0; 3]),
                "min" => assert_eq!(numbers, vec![-2; 3]),
                "max" => assert_eq!(numbers, vec![2; 3]),
                "near_min" => assert_eq!(numbers, vec![-1; 3]),
                "near_max" => assert_eq!(numbers, vec![1; 3]),
                "equal" => assert!(numbers.iter().all(|v| *v == numbers[0])),
                "ascending" => assert!(numbers.windows(2).all(|a| a[0] <= a[1])),
                "descending" => assert!(numbers.windows(2).all(|a| a[0] >= a[1])),
                "alternating" => assert_eq!(numbers, vec![-2, 2, -2]),
                _ => (),
            }
        }
    }
    #[test]
    fn extended_patterns_and_distributions_have_their_promised_shape() {
        let mut c = config();
        c["fields"][0]["min"] = json!(1000);
        c["fields"][0]["max"] = json!(1000);
        c["fields"][1]["min"] = json!(-100000);
        c["fields"][1]["max"] = json!(100000);
        c["groups"] = json!(PATTERNS
            .iter()
            .map(|p| json!({"id":p,"pattern":p,"count":1}))
            .collect::<Vec<_>>());
        let generated = Config::parse(&c).unwrap().generate(500).unwrap();
        for test in &generated {
            let a: Vec<i64> = test["input"]
                .as_str()
                .unwrap()
                .split_whitespace()
                .skip(1)
                .map(|x| x.parse().unwrap())
                .collect();
            let key = test["provenance"]["pattern"].as_str().unwrap();
            match key {
                "positive" => assert!(a.iter().all(|x| *x > 0)),
                "negative" => assert!(a.iter().all(|x| *x < 0)),
                "nonzero" => assert!(a.iter().all(|x| *x != 0)),
                "even" => assert!(a.iter().all(|x| x % 2 == 0)),
                "odd" => assert!(a.iter().all(|x| x % 2 != 0)),
                "palindrome" => assert!(a.iter().eq(a.iter().rev())),
                "single_nonzero" => assert_eq!(a.iter().filter(|x| **x != 0).count(), 1),
                "sparse_zero" => assert!(a.iter().filter(|x| **x == 0).count() > 800),
                "runs" => assert!(a
                    .chunks(3)
                    .all(|chunk| chunk.iter().all(|x| *x == chunk[0]))),
                "mountain" => {
                    let peak = a
                        .iter()
                        .position(|x| *x == *a.iter().max().unwrap())
                        .unwrap();
                    assert!(a[..=peak].windows(2).all(|p| p[0] <= p[1]));
                    assert!(a[peak..].windows(2).all(|p| p[0] >= p[1]));
                }
                "valley" => {
                    let dip = a
                        .iter()
                        .position(|x| *x == *a.iter().min().unwrap())
                        .unwrap();
                    assert!(a[..=dip].windows(2).all(|p| p[0] >= p[1]));
                    assert!(a[dip..].windows(2).all(|p| p[0] <= p[1]));
                }
                "almost_ascending" => assert_eq!(a.windows(2).filter(|p| p[0] > p[1]).count(), 1),
                "almost_descending" => assert_eq!(a.windows(2).filter(|p| p[0] < p[1]).count(), 1),
                _ => (),
            }
        }
        c["groups"] = json!([{"id":"random","pattern":"random","count":1}]);
        for distribution in ["uniform", "boundary", "near_zero", "clustered"] {
            c["distribution"] = json!(distribution);
            let input = Config::parse(&c).unwrap().generate(1).unwrap()[0]["input"]
                .as_str()
                .unwrap()
                .to_string();
            let a: Vec<i64> = input
                .split_whitespace()
                .skip(1)
                .map(|x| x.parse().unwrap())
                .collect();
            assert_eq!(a.len(), 1000);
            assert!(a.iter().all(|x| (-100000..=100000).contains(x)));
            match distribution {
                "near_zero" => assert!(a.iter().all(|x| x.abs() <= 16)),
                "boundary" => assert!(a.iter().filter(|x| x.abs() == 100000).count() > 400),
                "clustered" => assert!(a.iter().max().unwrap() - a.iter().min().unwrap() <= 32),
                _ => (),
            }
        }
        c["fields"][1]["unique"] = json!(true);
        for distribution in ["near_zero", "clustered"] {
            c["distribution"] = json!(distribution);
            let tests = Config::parse(&c).unwrap().generate(1).unwrap();
            let a: Vec<i64> = tests[0]["input"]
                .as_str()
                .unwrap()
                .split_whitespace()
                .skip(1)
                .map(|x| x.parse().unwrap())
                .collect();
            assert_eq!(a.iter().collect::<HashSet<_>>().len(), 1000);
            if distribution == "near_zero" {
                assert!(a.iter().all(|x| x.abs() <= 1000));
            } else {
                assert!(a.iter().max().unwrap() - a.iter().min().unwrap() <= 2000);
            }
        }
    }
    #[test]
    fn big_unique_domains_and_invalid_property_combinations() {
        let base = Integer::parse(&("1".to_string() + &"0".repeat(100))).unwrap();
        for (min, max) in [
            (base.clone(), base.add_small(9)),
            (
                Integer::zero().sub(&base).sub_small(9),
                Integer::zero().sub(&base),
            ),
        ] {
            let mut c = config();
            c["fields"][0]["min"] = json!(10);
            c["fields"][0]["max"] = json!(10);
            c["fields"][1]["min"] = json!(min.to_string());
            c["fields"][1]["max"] = json!(max.to_string());
            c["fields"][1]["unique"] = json!(true);
            for test in Config::parse(&c).unwrap().generate(500).unwrap() {
                let input = test["input"].as_str().unwrap();
                let values: HashSet<_> = input
                    .split_whitespace()
                    .skip(1)
                    .map(|s| Integer::parse(s).unwrap())
                    .collect();
                assert_eq!(values.len(), 10);
                assert!(values.iter().all(|v| *v >= min && *v <= max));
            }
            c["groups"] = json!([{"id":"even","pattern":"even","count":1}]);
            assert!(Config::parse(&c).is_err());
        }
        for (min, max, pattern) in [
            (0, 0, "single_nonzero"),
            (1, 10, "negative"),
            (2, 2, "odd"),
            (-10, -1, "positive"),
        ] {
            let mut c = config();
            c["fields"][1]["min"] = json!(min);
            c["fields"][1]["max"] = json!(max);
            c["groups"] = json!([{"id":"invalid","pattern":pattern,"count":1}]);
            assert!(Config::parse(&c).is_err());
        }
        let mut c = config();
        c["total_count"] = json!(6);
        assert!(Config::parse(&c).is_err());
    }
    #[test]
    fn cancelling_input_generation_publishes_no_partial_vector() {
        let config = Config::parse(&config()).unwrap();
        let mut calls = 0;
        let result = config.generate_cancellable(500, || {
            calls += 1;
            calls > 4
        });
        assert_eq!(result.unwrap_err().kind(), io::ErrorKind::Interrupted);
    }
}
