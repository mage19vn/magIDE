//! Composable input blocks: dependent bounds, repetitions, records and simple graph families.
use crate::{
    decimal::Integer,
    digest::sha256,
    expression::{Bounds, Expr, Values},
    generator::{self, Random},
};
use serde_json::{json, Value};
use std::{
    collections::{HashMap, HashSet},
    io,
};
const MAX_INPUT: usize = 1024 * 1024;
const MAX_SIZE: usize = 100000;
const MAX_WORK: usize = 1000000;
const STRUCTURES: [&str; 7] = [
    "tree_path",
    "tree_star",
    "tree_balanced",
    "graph_sparse",
    "graph_dense",
    "queries_single",
    "queries_full",
];
fn bad(s: impl Into<String>) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, s.into())
}
fn identifier(v: &Value) -> io::Result<String> {
    let s = v.as_str().unwrap_or("");
    if s.is_empty()
        || s.len() > 40
        || !s.as_bytes()[0].is_ascii_alphabetic()
        || !s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
    {
        return Err(bad(
            "Tên trường cần chữ không dấu/số/_, bắt đầu bằng chữ, tối đa 40 ký tự.",
        ));
    }
    Ok(s.into())
}
fn text(v: &Value) -> io::Result<String> {
    if let Some(s) = v.as_str() {
        Ok(s.into())
    } else if v.as_i64().is_some() || v.as_u64().is_some() {
        Ok(v.to_string())
    } else {
        Err(bad("Cần số nguyên hoặc biểu thức tham chiếu biến trước."))
    }
}
#[derive(Clone)]
enum Bound {
    Constant(Integer),
    Expression(Expr),
}
impl Bound {
    fn parse(v: &Value) -> io::Result<Self> {
        let s = text(v)?;
        let digits = s
            .strip_prefix('-')
            .or_else(|| s.strip_prefix('+'))
            .unwrap_or(&s);
        if !digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit()) {
            Ok(Self::Constant(generator::integer(&json!(s))?))
        } else {
            Ok(Self::Expression(Expr::parse(&s)?))
        }
    }
    fn range(&self, scope: &Bounds) -> io::Result<(Integer, Integer)> {
        match self {
            Self::Constant(n) => Ok((n.clone(), n.clone())),
            Self::Expression(e) => {
                let (a, b) = e.bounds(scope)?;
                Ok((
                    Integer::parse(&a.to_string()).unwrap(),
                    Integer::parse(&b.to_string()).unwrap(),
                ))
            }
        }
    }
    fn value(&self, scope: &Values) -> io::Result<Integer> {
        match self {
            Self::Constant(n) => Ok(n.clone()),
            Self::Expression(e) => Ok(Integer::parse(&e.value(scope)?.to_string()).unwrap()),
        }
    }
}
#[derive(Clone)]
struct Node {
    spec: Value,
    children: Vec<Node>,
    variants: Vec<Vec<Node>>,
    minimum: HashMap<String, u64>,
}
fn dimension(v: &Value, scope: &Bounds, sizes: &mut HashSet<String>) -> io::Result<(usize, usize)> {
    let e = Expr::parse(&text(v)?)?;
    e.variables(sizes);
    let (a, b) = e.bounds(scope)?;
    if a < 0 || b > MAX_SIZE as i128 {
        return Err(bad(
            "Kích thước phải nằm trong 0..100000 với mọi giá trị của biến trước.",
        ));
    }
    Ok((a as usize, b as usize))
}
fn limits(v: &Value, scope: &Bounds) -> io::Result<(Integer, Integer)> {
    let a = Bound::parse(&v["min"])?.range(scope)?.0;
    let b = Bound::parse(&v["max"])?.range(scope)?.1;
    if a > b {
        return Err(bad("Miền giá trị không có số hợp lệ."));
    }
    Ok((a, b))
}
fn add_usage(
    target: &mut HashMap<String, u64>,
    source: &HashMap<String, u64>,
    factor: u64,
) -> io::Result<()> {
    for (k, v) in source {
        let amount = v
            .checked_mul(factor)
            .and_then(|n| target.get(k).copied().unwrap_or(0).checked_add(n))
            .ok_or_else(|| bad("Ngân sách khối lặp quá lớn."))?;
        target.insert(k.clone(), amount);
    }
    Ok(())
}
fn usage(nodes: &[Node]) -> io::Result<HashMap<String, u64>> {
    let mut out = HashMap::new();
    for n in nodes {
        add_usage(&mut out, &n.minimum, 1)?;
    }
    Ok(out)
}
fn compile(
    raw: &Value,
    scope: &mut Bounds,
    sizes: &mut HashSet<String>,
    budgets: &HashMap<String, u64>,
    all_names: &mut HashSet<String>,
    depth: usize,
    nodes: &mut usize,
) -> io::Result<Vec<Node>> {
    if depth > 6 {
        return Err(bad("Cấu trúc lồng tối đa 6 mức."));
    }
    let raw = raw
        .as_array()
        .filter(|a| !a.is_empty() && a.len() <= 64)
        .ok_or_else(|| bad("Mỗi khối cần 1..64 trường."))?;
    let mut local = HashSet::new();
    let mut output = Vec::new();
    for spec in raw {
        *nodes += 1;
        if *nodes > 256 {
            return Err(bad("Cấu trúc tối đa 256 trường."));
        }
        let name = identifier(&spec["name"])?;
        if !local.insert(name.clone()) {
            return Err(bad(format!("Tên {name} bị trùng trong cùng khối.")));
        }
        all_names.insert(name.clone());
        let kind = spec["type"].as_str().unwrap_or("");
        let mut node = Node {
            spec: spec.clone(),
            children: vec![],
            variants: vec![],
            minimum: HashMap::new(),
        };
        for key in ["unique", "join_previous", "directed", "connected", "dag"] {
            if spec.get(key).is_some_and(|v| !v.is_boolean()) {
                return Err(bad(format!("{key} phải là true/false.")));
            }
        }
        match kind {
            "int" => {
                let (a, b) = limits(spec, scope)?;
                if let Some(limit) = budgets.get(&name) {
                    let min = a
                        .to_u64()
                        .ok_or_else(|| bad("Biến có ngân sách phải không âm."))?;
                    if min > *limit {
                        return Err(bad(format!("Min của {name} vượt tổng ngân sách.")));
                    }
                    node.minimum.insert(name.clone(), min);
                }
                if let (Ok(a), Ok(mut b)) =
                    (a.to_string().parse::<i128>(), b.to_string().parse::<i128>())
                {
                    if let Some(limit) = budgets.get(&name) {
                        b = b.min(*limit as i128);
                    }
                    scope.insert(name, (a, b));
                } else {
                    scope.remove(&name);
                }
            }
            "array" | "string" | "permutation" => {
                dimension(&spec["length"], scope, sizes)?;
                if kind == "array" {
                    limits(spec, scope)?;
                }
                if kind == "permutation" {
                    generator::integer(spec.get("start").unwrap_or(&json!(1)))?;
                }
                if kind == "string" {
                    let s = spec["alphabet"].as_str().unwrap_or("");
                    if s.is_empty() || s.chars().count() > 256 || s.chars().any(char::is_control) {
                        return Err(bad("Chuỗi cần 1..256 ký tự, không chứa điều khiển."));
                    }
                }
            }
            "matrix" => {
                let r = dimension(&spec["rows"], scope, sizes)?.1;
                let c = dimension(&spec["cols"], scope, sizes)?.1;
                if r.saturating_mul(c) > MAX_SIZE {
                    return Err(bad("Ma trận vượt 100000 ô."));
                }
                limits(spec, scope)?;
            }
            "tree" | "graph" => {
                if dimension(&spec["vertices"], scope, sizes)?.0 < 1 {
                    return Err(bad("Cây/đồ thị cần ít nhất một đỉnh."));
                }
                if kind == "graph" {
                    dimension(&spec["edges"], scope, sizes)?;
                }
                if let Some(w) = spec.get("weight") {
                    limits(w, scope)?;
                }
            }
            "repeat" => {
                let count = dimension(&spec["count"], scope, sizes)?.0;
                let mut child_scope = scope.clone();
                node.children = compile(
                    &spec["fields"],
                    &mut child_scope,
                    sizes,
                    budgets,
                    all_names,
                    depth + 1,
                    nodes,
                )?;
                add_usage(&mut node.minimum, &usage(&node.children)?, count as u64)?;
            }
            "records" => {
                let count = dimension(&spec["count"], scope, sizes)?.0;
                let variants = spec["variants"]
                    .as_array()
                    .filter(|v| !v.is_empty() && v.len() <= 16)
                    .ok_or_else(|| bad("Bảng truy vấn cần 1..16 loại dòng."))?;
                for variant in variants {
                    let prefix = variant["prefix"].as_str().unwrap_or("");
                    if prefix.len() > 64 || prefix.chars().any(char::is_control) {
                        return Err(bad("Tiền tố dòng tối đa 64 ký tự, không xuống dòng."));
                    }
                    let mut row_scope = scope.clone();
                    let fields = if variant["fields"].as_array().is_some_and(Vec::is_empty)
                        && !prefix.is_empty()
                    {
                        vec![]
                    } else {
                        compile(
                            &variant["fields"],
                            &mut row_scope,
                            sizes,
                            budgets,
                            all_names,
                            depth + 1,
                            nodes,
                        )?
                    };
                    if fields.iter().any(|n| {
                        n.spec["type"] != "int"
                            || budgets.contains_key(n.spec["name"].as_str().unwrap())
                    }) {
                        return Err(bad(
                            "Cột truy vấn là số nguyên; ngân sách áp dụng biến đếm ở ngoài bảng.",
                        ));
                    }
                    node.variants.push(fields);
                }
                let _ = count;
            }
            _ => return Err(bad(format!("Kiểu trường {kind} chưa được hỗ trợ."))),
        }
        output.push(node);
    }
    Ok(output)
}
pub struct Config {
    nodes: Vec<Node>,
    groups: Vec<Value>,
    seed: u64,
    hash: String,
    sizes: HashSet<String>,
    budgets: HashMap<String, u64>,
    distribution: String,
    pub total: usize,
}
impl Config {
    pub fn parse(config: &Value) -> io::Result<Self> {
        let seed = config["seed"]
            .as_u64()
            .ok_or_else(|| bad("Seed phải là số nguyên 64 bit không âm."))?;
        let mut budgets = HashMap::new();
        if let Some(raw) = config.get("budgets") {
            for (k, v) in raw
                .as_object()
                .ok_or_else(|| bad("Ngân sách phải là map tên biến/tổng tối đa."))?
            {
                identifier(&json!(k))?;
                let limit = v
                    .as_u64()
                    .or_else(|| {
                        v.as_str().and_then(|s| {
                            Expr::parse(s)
                                .ok()?
                                .value(&HashMap::new())
                                .ok()?
                                .try_into()
                                .ok()
                        })
                    })
                    .filter(|v| *v <= MAX_WORK as u64)
                    .ok_or_else(|| bad("Tổng ngân sách phải trong 0..1000000."))?;
                budgets.insert(k.clone(), limit);
            }
        }
        let mut scope = HashMap::new();
        let mut sizes = HashSet::new();
        let mut all_names = HashSet::new();
        let nodes = compile(
            &config["fields"],
            &mut scope,
            &mut sizes,
            &budgets,
            &mut all_names,
            0,
            &mut 0,
        )?;
        for name in budgets.keys() {
            if !all_names.contains(name) {
                return Err(bad(format!("Không có biến ngân sách {name}.")));
            }
        }
        for (k, v) in usage(&nodes)? {
            if v > budgets[&k] {
                return Err(bad(format!("Tổng min của {k} vượt ngân sách.")));
            }
        }
        let distribution = config["distribution"]
            .as_str()
            .unwrap_or("uniform")
            .to_string();
        if !["uniform", "boundary", "near_zero", "clustered"].contains(&distribution.as_str()) {
            return Err(bad("Phân bố không hợp lệ."));
        }
        let groups = config["groups"]
            .as_array()
            .filter(|v| !v.is_empty() && v.len() <= 64)
            .ok_or_else(|| bad("Cần 1..64 nhóm test."))?
            .clone();
        let mut total = 0;
        let mut ids = HashSet::new();
        for g in &groups {
            if !ids.insert(identifier(&g["id"])?) {
                return Err(bad("ID nhóm bị trùng."));
            }
            let p = g["pattern"].as_str().unwrap_or("");
            if !generator::PATTERNS.contains(&p) && !STRUCTURES.contains(&p) {
                return Err(bad("Tình huống không hỗ trợ."));
            }
            total += g["count"]
                .as_u64()
                .filter(|n| *n > 0 && *n <= 500)
                .ok_or_else(|| bad("Nhóm cần 1..500 test."))? as usize;
            if !["auto", "min", "max", "random"]
                .contains(&g["size_mode"].as_str().unwrap_or("auto"))
            {
                return Err(bad("Cách chọn kích thước không hợp lệ."));
            }
        }
        if total > 500
            || config
                .get("total_count")
                .is_some_and(|n| n.as_u64() != Some(total as u64))
        {
            return Err(bad("Tổng test không khớp hoặc vượt 500."));
        }
        Ok(Self {
            nodes,
            groups,
            seed,
            hash: sha256(&serde_json::to_vec(config)?),
            sizes,
            budgets,
            distribution,
            total,
        })
    }
    pub fn generate(
        &self,
        limit: usize,
        mut cancelled: impl FnMut() -> bool,
    ) -> io::Result<Vec<Value>> {
        let mut tests = Vec::new();
        let mut bytes = 0;
        for group in &self.groups {
            for i in 0..group["count"].as_u64().unwrap() {
                if tests.len() >= limit {
                    return Ok(tests);
                }
                let id = format!("g-{}-{:04}", group["id"].as_str().unwrap(), i + 1);
                let seed = u64::from_str_radix(
                    &sha256(format!("{}:{id}", self.seed).as_bytes())[..16],
                    16,
                )
                .unwrap();
                let mut state = State {
                    config: self,
                    group,
                    rng: Random(seed),
                    used: HashMap::new(),
                    reserved: HashMap::new(),
                    work: 0,
                    output: Output {
                        lines: vec![],
                        bytes: 0,
                    },
                    cancelled: &mut cancelled,
                };
                state
                    .emit(&self.nodes, &mut HashMap::new())
                    .map_err(|e| io::Error::new(e.kind(), format!("Test {id}: {e}")))?;
                let input = state.output.lines.join("\n") + "\n";
                bytes += input.len();
                if bytes > 12 * MAX_INPUT {
                    return Err(bad("Lô Input vượt 12 MiB; giảm số test/kích thước."));
                }
                tests.push(json!({"id":id,"input":input,"visibility":"private","provenance":{"engine":"structured-v1","config_hash":self.hash,"seed":seed,"group":group["id"],"pattern":group["pattern"],"index":i}}));
            }
        }
        Ok(tests)
    }
}
struct Output {
    lines: Vec<String>,
    bytes: usize,
}
impl Output {
    fn push(&mut self, s: String, join: bool) -> io::Result<()> {
        self.bytes = self.bytes.saturating_add(s.len() + 1);
        if self.bytes > MAX_INPUT {
            return Err(bad("Input vượt 1 MiB."));
        }
        if join && !self.lines.is_empty() {
            let last = self.lines.last_mut().unwrap();
            last.push(' ');
            last.push_str(&s);
        } else {
            self.lines.push(s);
        }
        Ok(())
    }
}
struct State<'a, F: FnMut() -> bool> {
    config: &'a Config,
    group: &'a Value,
    rng: Random,
    used: HashMap<String, u64>,
    reserved: HashMap<String, u64>,
    work: usize,
    output: Output,
    cancelled: &'a mut F,
}
impl<F: FnMut() -> bool> State<'_, F> {
    fn check(&mut self, work: usize) -> io::Result<()> {
        if (self.cancelled)() {
            return Err(io::Error::new(
                io::ErrorKind::Interrupted,
                "Đã hủy sinh Input.",
            ));
        }
        self.work = self.work.saturating_add(work);
        if self.work > MAX_WORK {
            return Err(bad("Input vượt ngân sách 1000000 thao tác/phần tử."));
        }
        Ok(())
    }
    fn pattern(&self) -> &str {
        self.group["pattern"].as_str().unwrap()
    }
    fn numeric_pattern(&self) -> &str {
        if generator::PATTERNS.contains(&self.pattern()) {
            self.pattern()
        } else {
            "random"
        }
    }
    fn size(&self, v: &Value, scope: &Values) -> io::Result<usize> {
        let n = Expr::parse(&text(v)?)?.value(scope)?;
        if !(0..=MAX_SIZE as i128).contains(&n) {
            return Err(bad("Kích thước runtime ngoài 0..100000."));
        }
        Ok(n as usize)
    }
    fn range(&self, v: &Value, scope: &Values) -> io::Result<(Integer, Integer)> {
        let a = Bound::parse(&v["min"])?.value(scope)?;
        let b = Bound::parse(&v["max"])?.value(scope)?;
        if a > b {
            return Err(bad("Cận phụ thuộc tạo miền rỗng."));
        }
        Ok((a, b))
    }
    fn ensure_room(&self, count: usize, width: usize) -> io::Result<()> {
        if count
            .saturating_mul(width + 1)
            .saturating_add(self.output.bytes)
            > MAX_INPUT
        {
            return Err(bad("Ước lượng Input vượt 1 MiB trước khi cấp phát."));
        }
        Ok(())
    }
    fn reserve(&mut self, counts: &HashMap<String, u64>, factor: u64) -> io::Result<()> {
        add_usage(&mut self.reserved, counts, factor)
    }
    fn release(&mut self, counts: &HashMap<String, u64>, factor: u64) {
        for (k, v) in counts {
            *self.reserved.get_mut(k).unwrap() -= v * factor;
        }
    }
    fn scalar(&mut self, node: &Node, scope: &mut Values) -> io::Result<Integer> {
        self.check(1)?;
        let name = node.spec["name"].as_str().unwrap();
        let (min, mut max) = self.range(&node.spec, scope)?;
        if let Some(limit) = self.config.budgets.get(name) {
            let used = self.used.get(name).copied().unwrap_or(0);
            let reserve = self.reserved.get(name).copied().unwrap_or(0);
            let remaining = limit
                .checked_sub(used)
                .and_then(|n| n.checked_sub(reserve))
                .ok_or_else(|| bad(format!("Không đủ ngân sách còn lại cho {name}.")))?;
            max = max.min(Integer::from_u64(remaining));
        }
        let is_size = self.config.sizes.contains(name) || node.spec["role"] == "size";
        let mut pattern = if is_size {
            let mode = self.group["size_mode"].as_str().unwrap_or("auto");
            if mode != "auto" {
                mode
            } else if ["min", "max", "near_min", "near_max"].contains(&self.pattern()) {
                self.pattern()
            } else {
                "random"
            }
        } else {
            self.numeric_pattern()
        }
        .to_string();
        if name == "m" && self.pattern() == "graph_dense" {
            pattern = "max".into();
        }
        if name == "m" && self.pattern() == "graph_sparse" {
            pattern = "min".into();
        }
        generator::validate_values(&min, &max, &pattern, 1, false)?;
        let value = if name == "r" && self.pattern() == "queries_single" && scope.contains_key("l")
        {
            Integer::parse(&scope["l"].to_string()).unwrap()
        } else if name == "l" && self.pattern() == "queries_full" {
            min.clone()
        } else if name == "r" && self.pattern() == "queries_full" && scope.contains_key("l") {
            max.clone()
        } else {
            generator::numeric(
                &mut self.rng,
                &min,
                &max,
                &pattern,
                &self.config.distribution,
            )
        };
        if value < min || value > max {
            return Err(bad("Tình huống truy vấn ngoài cận đã khai báo."));
        }
        if self.config.budgets.contains_key(name) {
            let used = value
                .to_u64()
                .ok_or_else(|| bad("Biến ngân sách phải không âm."))?;
            *self.used.entry(name.into()).or_default() += used;
        }
        if let Ok(n) = value.to_string().parse::<i128>() {
            scope.insert(name.into(), n);
        } else {
            scope.remove(name);
        }
        Ok(value)
    }
    fn emit(&mut self, nodes: &[Node], scope: &mut Values) -> io::Result<()> {
        let mut tail = usage(nodes)?;
        for node in nodes {
            for (k, v) in &node.minimum {
                *tail.get_mut(k).unwrap() -= v;
            }
            self.reserve(&tail, 1)?;
            self.node(node, scope).map_err(|e| {
                io::Error::new(
                    e.kind(),
                    format!("Trường {}: {e}", node.spec["name"].as_str().unwrap()),
                )
            })?;
            self.release(&tail, 1);
        }
        Ok(())
    }
    fn node(&mut self, node: &Node, scope: &mut Values) -> io::Result<()> {
        self.check(1)?;
        let s = &node.spec;
        let kind = s["type"].as_str().unwrap();
        match kind {
            "int" => {
                let value = self.scalar(node, scope)?.to_string();
                self.output
                    .push(value, s["join_previous"].as_bool().unwrap_or(false))?;
            }
            "repeat" => {
                let count = self.size(&s["count"], scope)?;
                let minimum = usage(&node.children)?;
                for i in 0..count {
                    self.check(1)?;
                    self.reserve(&minimum, (count - i - 1) as u64)?;
                    self.emit(&node.children, &mut scope.clone())?;
                    self.release(&minimum, (count - i - 1) as u64);
                }
            }
            "records" => {
                let count = self.size(&s["count"], scope)?;
                for _ in 0..count {
                    self.check(1)?;
                    let variant = if self.pattern() == "min" {
                        0
                    } else if self.pattern() == "max" {
                        node.variants.len() - 1
                    } else {
                        self.rng.below(node.variants.len() as u64) as usize
                    };
                    let mut row_scope = scope.clone();
                    let prefix = s["variants"][variant]["prefix"].as_str().unwrap_or("");
                    let mut row = if prefix.is_empty() {
                        vec![]
                    } else {
                        vec![prefix.to_string()]
                    };
                    for col in &node.variants[variant] {
                        row.push(self.scalar(col, &mut row_scope)?.to_string());
                    }
                    self.output.push(row.join(" "), false)?;
                }
            }
            "tree" | "graph" => {
                self.graph(s, scope)?;
            }
            "permutation" => {
                let n = self.size(&s["length"], scope)?;
                self.check(n)?;
                let start = generator::integer(s.get("start").unwrap_or(&json!(1)))?;
                self.ensure_room(
                    n,
                    start
                        .decimal_len()
                        .max(start.add_small(n as u64).decimal_len()),
                )?;
                let mut values: Vec<_> = (0..n).map(|i| start.add_small(i as u64)).collect();
                match self.pattern() {
                    "min" | "ascending" => (),
                    "max" | "descending" => values.reverse(),
                    _ => shuffle(&mut values, &mut self.rng),
                }
                self.output.push(
                    values
                        .iter()
                        .map(ToString::to_string)
                        .collect::<Vec<_>>()
                        .join(" "),
                    s["join_previous"].as_bool().unwrap_or(false),
                )?;
            }
            "array" | "matrix" => {
                let rows =
                    self.size(&s[if kind == "matrix" { "rows" } else { "length" }], scope)?;
                let cols = if kind == "matrix" {
                    self.size(&s["cols"], scope)?
                } else {
                    1
                };
                let count = rows
                    .checked_mul(cols)
                    .filter(|n| *n <= MAX_SIZE)
                    .ok_or_else(|| bad("Số phần tử vượt 100000."))?;
                self.check(count)?;
                let (min, max) = self.range(s, scope)?;
                self.ensure_room(count, min.decimal_len().max(max.decimal_len()))?;
                let pattern = self.numeric_pattern().to_string();
                let unique = s["unique"].as_bool().unwrap_or(false);
                generator::validate_values(&min, &max, &pattern, count, unique)?;
                let mut a = if unique {
                    generator::unique_values(
                        &mut self.rng,
                        &min,
                        &max,
                        count,
                        &pattern,
                        &self.config.distribution,
                    )
                } else {
                    generator::numbers(
                        &mut self.rng,
                        &min,
                        &max,
                        count,
                        &pattern,
                        &self.config.distribution,
                    )
                };
                let order = s["order"].as_str().unwrap_or("any");
                if !["any", "ascending", "descending"].contains(&order) {
                    return Err(bad("Thứ tự không hợp lệ."));
                }
                if order != "any"
                    && ((order == "ascending" && pattern == "descending")
                        || (order == "descending" && pattern == "ascending")
                        || [
                            "palindrome",
                            "almost_ascending",
                            "almost_descending",
                            "mountain",
                            "valley",
                            "runs",
                            "sparse_zero",
                            "single_nonzero",
                            "alternating",
                        ]
                        .contains(&pattern.as_str()))
                    && count > 1
                    && min != max
                {
                    return Err(bad("Tình huống mâu thuẫn thứ tự bắt buộc."));
                }
                let p = if order == "any" {
                    pattern.as_str()
                } else {
                    order
                };
                if ["ascending", "almost_ascending", "mountain"].contains(&p) {
                    a.sort();
                }
                if ["descending", "almost_descending", "valley"].contains(&p) {
                    a.sort_by(|a, b| b.cmp(a));
                }
                generator::arrange(&mut a, p, &mut self.rng);
                if kind == "matrix" {
                    for r in 0..rows {
                        self.output.push(
                            a[r * cols..(r + 1) * cols]
                                .iter()
                                .map(ToString::to_string)
                                .collect::<Vec<_>>()
                                .join(" "),
                            false,
                        )?;
                    }
                } else {
                    self.output.push(
                        a.iter()
                            .map(ToString::to_string)
                            .collect::<Vec<_>>()
                            .join(" "),
                        s["join_previous"].as_bool().unwrap_or(false),
                    )?;
                }
            }
            "string" => {
                let n = self.size(&s["length"], scope)?;
                self.check(n)?;
                let alphabet = s["alphabet"].as_str().unwrap();
                self.ensure_room(n, alphabet.chars().map(char::len_utf8).max().unwrap())?;
                let field = json!({"name":"text","type":"string","length":n,"alphabet":alphabet});
                let config = json!({"seed":self.rng.next(),"distribution":self.config.distribution,"fields":[field],"groups":[{"id":"row","pattern":self.numeric_pattern(),"count":1}]});
                let generated =
                    generator::Config::parse(&config)?.generate_cancellable(1, || false)?;
                self.output.push(
                    generated[0]["input"]
                        .as_str()
                        .unwrap()
                        .strip_suffix('\n')
                        .unwrap()
                        .to_string(),
                    s["join_previous"].as_bool().unwrap_or(false),
                )?;
            }
            _ => unreachable!(),
        }
        Ok(())
    }
    fn graph(&mut self, s: &Value, scope: &Values) -> io::Result<()> {
        let n = self.size(&s["vertices"], scope)?;
        if n == 0 {
            return Err(bad("Đồ thị cần n>=1."));
        }
        let tree = s["type"] == "tree";
        let dag = s["dag"].as_bool().unwrap_or(false);
        let directed = dag || s["directed"].as_bool().unwrap_or(false);
        let connected = tree || s["connected"].as_bool().unwrap_or(false);
        let count = if tree {
            n - 1
        } else {
            self.size(&s["edges"], scope)?
        };
        self.check(n + count)?;
        let capacity = if directed && !dag {
            n as u64 * (n - 1) as u64
        } else {
            n as u64 * (n - 1) as u64 / 2
        };
        if count as u64 > capacity || connected && count < n - 1 {
            return Err(bad("Số cạnh không hợp lệ với đồ thị đơn/liên thông. Dùng m>=n-1 và m<=n*(n-1)/2 (vô hướng/DAG)."));
        }
        let weight = s.get("weight").map(|w| self.range(w, scope)).transpose()?;
        if let Some((a, b)) = &weight {
            generator::validate_values(a, b, self.numeric_pattern(), 1, false)?;
        }
        let width = 2 * n.to_string().len()
            + weight
                .as_ref()
                .map_or(0, |(a, b)| a.decimal_len().max(b.decimal_len()) + 1)
            + 1;
        self.ensure_room(count, width)?;
        let mut labels: Vec<_> = (1..=n).collect();
        shuffle(&mut labels, &mut self.rng);
        let mut edges = Vec::with_capacity(count);
        let mut forbidden = HashSet::new();
        if connected {
            for v in 1..n {
                let u = match self.pattern() {
                    "tree_path" => v - 1,
                    "tree_star" => 0,
                    "tree_balanced" => (v - 1) / 2,
                    _ => self.rng.below(v as u64) as usize,
                };
                let (mut a, mut b) = (u, v);
                if directed && !dag && self.rng.below(2) == 1 {
                    std::mem::swap(&mut a, &mut b);
                }
                let id = edge_index(a, b, n, directed && !dag);
                forbidden.insert(id);
                edges.push((a, b));
            }
        }
        let mut holes: Vec<_> = forbidden.into_iter().collect();
        holes.sort_unstable();
        let remaining = capacity - holes.len() as u64;
        let extra = count - edges.len();
        let mut selected = HashSet::new();
        for j in remaining - extra as u64..remaining {
            self.check(1)?;
            let candidate = self.rng.below(j + 1);
            let rank = if selected.contains(&candidate) {
                j
            } else {
                candidate
            };
            selected.insert(rank);
            let mut lo = rank;
            let mut hi = rank + holes.len() as u64;
            while lo < hi {
                let mid = (lo + hi) / 2;
                let allowed = mid + 1 - holes.partition_point(|x| *x <= mid) as u64;
                if allowed < rank + 1 {
                    lo = mid + 1;
                } else {
                    hi = mid;
                }
            }
            edges.push(edge_pair(lo, n, directed && !dag));
        }
        shuffle(&mut edges, &mut self.rng);
        for (a, b) in edges {
            self.check(1)?;
            let mut row = format!("{} {}", labels[a], labels[b]);
            if let Some((min, max)) = &weight {
                let p = self.numeric_pattern().to_string();
                let w = generator::numeric(&mut self.rng, min, max, &p, &self.config.distribution);
                row.push(' ');
                row.push_str(&w.to_string());
            }
            self.output.push(row, false)?;
        }
        Ok(())
    }
}
fn shuffle<T>(a: &mut [T], rng: &mut Random) {
    for i in (1..a.len()).rev() {
        let j = rng.below((i + 1) as u64) as usize;
        a.swap(i, j);
    }
}
fn edge_index(mut a: usize, mut b: usize, n: usize, directed: bool) -> u64 {
    if directed {
        return (a * (n - 1) + if b < a { b } else { b - 1 }) as u64;
    }
    if a > b {
        std::mem::swap(&mut a, &mut b);
    }
    let a = a as u64;
    let n = n as u64;
    a * (2 * n - a - 1) / 2 + (b as u64 - a - 1)
}
fn edge_pair(k: u64, n: usize, directed: bool) -> (usize, usize) {
    if directed {
        let a = k / (n - 1) as u64;
        let mut b = k % (n - 1) as u64;
        if b >= a {
            b += 1;
        }
        return (a as usize, b as usize);
    }
    let mut lo = 0usize;
    let mut hi = n - 1;
    while lo < hi {
        let mid = (lo + hi).div_ceil(2);
        let prefix = mid as u64 * (2 * n as u64 - mid as u64 - 1) / 2;
        if prefix <= k {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    let prefix = lo as u64 * (2 * n as u64 - lo as u64 - 1) / 2;
    (lo, lo + 1 + (k - prefix) as usize)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn config(fields: Value, pattern: &str) -> Value {
        json!({"engine":"structured-v1","seed":2027,"fields":fields,"groups":[{"id":"test","pattern":pattern,"count":1}]})
    }
    fn input(config: &Value) -> String {
        Config::parse(config)
            .unwrap()
            .generate(1, || false)
            .unwrap()[0]["input"]
            .as_str()
            .unwrap()
            .to_string()
    }
    #[test]
    fn dense_graph_indices_connected_trees_and_dag() {
        for directed in [false, true] {
            for n in 2..30 {
                let count = if directed {
                    n * (n - 1)
                } else {
                    n * (n - 1) / 2
                };
                for k in 0..count {
                    let (a, b) = edge_pair(k, n as usize, directed);
                    assert_ne!(a, b);
                    assert_eq!(edge_index(a, b, n as usize, directed), k);
                }
            }
        }
        for (directed, dag) in [(false, false), (true, false), (true, true)] {
            let m = if directed && !dag { 870 } else { 435 };
            let c = config(
                json!([{"name":"n","type":"int","min":30,"max":30},{"name":"m","type":"int","min":m,"max":m,"join_previous":true},{"name":"g","type":"graph","vertices":"n","edges":"m","connected":true,"directed":directed,"dag":dag}]),
                "random",
            );
            let text = input(&c);
            let edges: Vec<_> = text
                .lines()
                .skip(1)
                .map(|line| {
                    let a: Vec<usize> = line
                        .split_whitespace()
                        .map(|x| x.parse().unwrap())
                        .collect();
                    (a[0], a[1])
                })
                .collect();
            assert_eq!(edges.len(), m as usize);
            let keys: HashSet<_> = edges
                .iter()
                .map(|&(a, b)| {
                    if directed {
                        (a, b)
                    } else {
                        (a.min(b), a.max(b))
                    }
                })
                .collect();
            assert_eq!(keys.len(), m as usize);
            assert!(edges
                .iter()
                .all(|&(a, b)| a != b && (1..=30).contains(&a) && (1..=30).contains(&b)));
            if dag {
                let mut incoming = vec![0; 31];
                for &(_, b) in &edges {
                    incoming[b] += 1;
                }
                let mut done = 0;
                loop {
                    let Some(v) = (1..=30).find(|v| incoming[*v] == 0) else {
                        break;
                    };
                    incoming[v] = -1;
                    done += 1;
                    for &(a, b) in &edges {
                        if a == v {
                            incoming[b] -= 1;
                        }
                    }
                }
                assert_eq!(done, 30);
            }
        }
        for p in ["tree_path", "tree_star", "tree_balanced"] {
            let c = config(
                json!([{"name":"n","type":"int","min":21,"max":21},{"name":"g","type":"tree","vertices":"n"}]),
                p,
            );
            let text = input(&c);
            let mut degree = vec![0; 22];
            let mut parent: Vec<_> = (0..22).collect();
            let mut count = 0;
            for line in text.lines().skip(1) {
                let a: Vec<usize> = line
                    .split_whitespace()
                    .map(|x| x.parse().unwrap())
                    .collect();
                let mut roots = [a[0], a[1]];
                for v in &mut roots {
                    while parent[*v] != *v {
                        *v = parent[*v];
                    }
                }
                assert_ne!(roots[0], roots[1]);
                parent[roots[0]] = roots[1];
                degree[a[0]] += 1;
                degree[a[1]] += 1;
                count += 1;
            }
            assert_eq!(count, 20);
            if p == "tree_star" {
                assert_eq!(*degree.iter().max().unwrap(), 20);
            }
            if p == "tree_path" {
                assert_eq!(*degree.iter().max().unwrap(), 2);
            }
        }
    }
    #[test]
    fn repeated_cases_budget_and_dependent_queries() {
        let mut c = config(
            json!([{"name":"t","type":"int","min":10,"max":10},{"name":"cases","type":"repeat","count":"t","fields":[{"name":"n","type":"int","min":1,"max":100},{"name":"a","type":"array","length":"n","min":-2,"max":2}]}]),
            "max",
        );
        c["budgets"] = json!({"n":15});
        let s = input(&c);
        let mut lines = s.lines();
        assert_eq!(lines.next(), Some("10"));
        let mut sum = 0;
        for _ in 0..10 {
            let n: usize = lines.next().unwrap().parse().unwrap();
            sum += n;
            assert_eq!(lines.next().unwrap().split_whitespace().count(), n);
        }
        assert_eq!(sum, 15);
        assert!(lines.next().is_none());
        let c = config(
            json!([{"name":"n","type":"int","min":100,"max":100},{"name":"q","type":"int","min":1000,"max":1000},{"name":"queries","type":"records","count":"q","variants":[{"prefix":"2","fields":[{"name":"l","type":"int","min":1,"max":"n"},{"name":"r","type":"int","min":"l","max":"n"}]}]}]),
            "queries_single",
        );
        let s = input(&c);
        for line in s.lines().skip(2) {
            let a: Vec<usize> = line
                .split_whitespace()
                .map(|x| x.parse().unwrap())
                .collect();
            assert_eq!(a.len(), 3);
            assert!(a[1] >= 1 && a[2] <= 100);
            assert_eq!(a[1], a[2]);
        }
        assert_eq!(s.lines().count(), 1002);
        let mut full = c.clone();
        full["groups"][0]["pattern"] = json!("queries_full");
        for line in input(&full).lines().skip(2) {
            let a: Vec<usize> = line
                .split_whitespace()
                .map(|x| x.parse().unwrap())
                .collect();
            assert_eq!(&a[1..], &[1, 100]);
        }
    }
    #[test]
    fn permutation_big_weights_bad_expressions_and_cancellation() {
        let c = config(
            json!([{"name":"n","type":"int","min":20,"max":20},{"name":"p","type":"permutation","length":"n","start":1}]),
            "random",
        );
        let s = input(&c);
        let mut a: Vec<usize> = s
            .lines()
            .nth(1)
            .unwrap()
            .split_whitespace()
            .map(|x| x.parse().unwrap())
            .collect();
        a.sort();
        assert_eq!(a, (1..=20).collect::<Vec<_>>());
        assert_eq!(s, input(&c));
        for fields in [
            json!([{"name":"a","type":"array","length":"unknown","min":0,"max":1}]),
            json!([{"name":"n","type":"int","min":1,"max":10},{"name":"a","type":"array","length":"n/0","min":0,"max":1}]),
            json!([{"name":"n","type":"int","min":0,"max":0},{"name":"g","type":"tree","vertices":"n"}]),
        ] {
            assert!(Config::parse(&config(fields, "random")).is_err());
        }
        assert_eq!(
            Config::parse(&c)
                .unwrap()
                .generate(1, || true)
                .unwrap_err()
                .kind(),
            io::ErrorKind::Interrupted
        );
        let huge = "9".repeat(100);
        let c = config(
            json!([{"name":"n","type":"int","min":3,"max":3},{"name":"g","type":"tree","vertices":"n","weight":{"min":huge,"max":huge}}]),
            "random",
        );
        assert_eq!(
            input(&c).lines().nth(1).unwrap().split_whitespace().nth(2),
            Some(huge.as_str())
        );
    }
}
