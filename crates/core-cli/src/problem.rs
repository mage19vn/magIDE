use crate::digest::sha256;
use serde_json::{json, Value};
use std::{
    collections::HashSet,
    fs::File,
    io::{self, Read},
    path::Path,
};

pub const MAX_PACKAGE: u64 = 16 * 1024 * 1024;
pub struct Problem {
    pub document: Value,
    pub hash: String,
    pub file_hash: String,
}
fn invalid(message: impl Into<String>) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message.into())
}
fn text<'a>(value: &'a Value, name: &str, max: usize, empty: bool) -> io::Result<&'a str> {
    value
        .as_str()
        .filter(|s| s.len() <= max && (empty || !s.trim().is_empty()))
        .ok_or_else(|| invalid(format!("{name}: missing text or size limit exceeded")))
}
fn identifier(value: &Value) -> io::Result<&str> {
    let s = text(value, "id", 64, false)?;
    if !s
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
    {
        return Err(invalid("id: use letters, digits, _ or -"));
    }
    Ok(s)
}
fn limit(value: &Value, name: &str, min: u64, max: u64) -> io::Result<u64> {
    value
        .as_u64()
        .filter(|n| (min..=max).contains(n))
        .ok_or_else(|| invalid(format!("{name}: expected {min}..{max}")))
}
fn file_name(value: &Value) -> io::Result<&str> {
    let name = text(value, "IO file name", 100, false)?;
    let device = name.split('.').next().unwrap_or("").to_ascii_uppercase();
    let reserved_port = (device.starts_with("COM") || device.starts_with("LPT"))
        && device.len() == 4
        && matches!(device.as_bytes()[3], b'1'..=b'9');
    if name.ends_with('.')
        || !name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b))
        || ["stdin.txt", "run-stdout.bin", "run-stderr.bin"]
            .iter()
            .any(|n| name.eq_ignore_ascii_case(n))
        || reserved_port
        || ["CON", "PRN", "AUX", "NUL"].contains(&device.as_str())
    {
        return Err(invalid("IO file names must be safe, distinct base names"));
    }
    Ok(name)
}
impl Problem {
    pub fn load(path: &Path) -> io::Result<Self> {
        Self::load_package(path, true)
    }
    pub fn inspect(path: &Path) -> io::Result<Self> {
        Self::load_package(path, false)
    }
    fn load_package(path: &Path, file_hash: bool) -> io::Result<Self> {
        let mut data = Vec::new();
        File::open(path)?
            .take((crate::mgj::MAX_ENCODED + 1) as u64)
            .read_to_end(&mut data)?;
        let decoded = crate::mgj::unpack(&data, crate::mgj::is_mgj(path))?;
        let document = serde_json::from_slice(&decoded)
            .map_err(|e| invalid(format!("Invalid problem JSON: {e}")))?;
        let mut problem = Self::validate(document)?;
        if file_hash {
            problem.file_hash = sha256(&data);
        }
        Ok(problem)
    }
    pub fn validate(document: Value) -> io::Result<Self> {
        let d = &document;
        if d["format"] != "magide.problem" || d["schema_version"].as_u64() != Some(1) {
            return Err(invalid("Unsupported problem format/schema_version"));
        }
        if !["judge", "statement"].contains(&d["kind"].as_str().unwrap_or("")) {
            return Err(invalid("kind must be judge or statement"));
        }
        identifier(&d["id"])?;
        if let Some(key) = d.get("progress_key") {
            let key = text(key, "progress_key", 32, false)?;
            if key.len() != 32 || !key.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
                return Err(invalid("progress_key: expected 32 lowercase hex characters"));
            }
        }
        if let Some(stars) = d.get("difficulty_stars").filter(|v| !v.is_null()) {
            limit(stars, "difficulty_stars", 0, 6)?;
        }
        text(&d["title"], "title", 512, false)?;
        text(&d["statement_md"], "statement_md", 2 * 1024 * 1024, false)?;
        let languages = d["languages"]
            .as_array()
            .filter(|v| !v.is_empty() && v.len() <= 2)
            .ok_or_else(|| invalid("languages: choose cpp/python"))?;
        let mut seen = HashSet::new();
        for language in languages {
            let name = language.as_str().unwrap_or("");
            if !["cpp", "python"].contains(&name) || !seen.insert(name) {
                return Err(invalid("Invalid or duplicate language"));
            }
        }
        limit(&d["limits"]["wall_ms"], "wall_ms", 100, 60_000)?;
        limit(
            &d["limits"]["output_bytes"],
            "output_bytes",
            1,
            8 * 1024 * 1024,
        )?;
        limit(&d["limits"]["memory_mib"], "memory_mib", 1, 65_536)?;
        if !["tokens", "exact", "float"].contains(&d["checker"]["type"].as_str().unwrap_or(""))
            || d["checker"]["version"].as_u64() != Some(1)
        {
            return Err(invalid("Unsupported checker (tokens/exact/float, version 1)"));
        }
        if d["checker"]["type"] == "float" && float_tolerances(&d["checker"]).is_none() {
            return Err(invalid("Float checker needs finite absolute/relative tolerances in 0..1, not both zero"));
        }
        match d["io"]["mode"].as_str().unwrap_or("") {
            "stdio" => (),
            "files" | "auto" => {
                let input = file_name(&d["io"]["input_file"])?;
                let output = file_name(&d["io"]["output_file"])?;
                if input.eq_ignore_ascii_case(output) {
                    return Err(invalid("Input/output file names must differ"));
                }
            }
            _ => return Err(invalid("io.mode must be stdio, files or auto")),
        }
        let tests = d["tests"]
            .as_array()
            .filter(|v| v.len() <= 500)
            .ok_or_else(|| invalid("tests: expected at most 500 tests"))?;
        if d["kind"] == "judge" && tests.is_empty() {
            return Err(invalid("No tests to judge"));
        }
        seen.clear();
        for test in tests {
            let id = identifier(&test["id"])?;
            if !seen.insert(id) {
                return Err(invalid("Duplicate test id"));
            }
            text(&test["input"], "test input", 1024 * 1024, true)?;
            text(&test["answer"], "test answer", 1024 * 1024, true)?;
            if !["sample", "private"].contains(&test["visibility"].as_str().unwrap_or("")) {
                return Err(invalid("Test visibility must be sample/private"));
            }
            if d["kind"] == "statement" && test["visibility"] != "sample" {
                return Err(invalid("Public statements cannot contain private tests"));
            }
        }
        let solutions = d["solutions"]
            .as_array()
            .filter(|v| v.len() <= 2)
            .ok_or_else(|| invalid("solutions must be an array (at most two entries)"))?;
        seen.clear();
        for solution in solutions {
            let lang = solution["language"].as_str().unwrap_or("");
            if !languages.iter().any(|v| v == lang) || !seen.insert(lang) {
                return Err(invalid("Invalid/duplicate solution language"));
            }
            text(
                &solution["source"],
                "solution source",
                5 * 1024 * 1024,
                false,
            )?;
            if let Some(explanation) = solution.get("explanation_md") {
                text(explanation, "solution explanation", 1024 * 1024, true)?;
            }
        }
        if d["kind"] == "statement" && !solutions.is_empty() {
            return Err(invalid("Public statements cannot contain solutions"));
        }
        let bytes = serde_json::to_vec(d)?;
        if bytes.len() as u64 > MAX_PACKAGE {
            return Err(invalid("Problem JSON exceeds 16 MiB"));
        }
        let hash = sha256(&bytes);
        Ok(Self {
            file_hash: hash.clone(),
            hash,
            document,
        })
    }
    /// Small contest catalog response after the SAME full validation as problem_load.
    /// Keep tests and solution bodies in the package, not the IPC/catalog UI.
    pub fn summary(&self) -> Value {
        let d = &self.document;
        let solutions = d["solutions"].as_array().is_some_and(|items| !items.is_empty());
        json!({
            "id": d["id"], "title": d["title"], "kind": d["kind"],
            "languages": d["languages"], "limits": d["limits"],
            "difficulty_stars": d["difficulty_stars"],
            "tests": d["tests"].as_array().map_or(0, Vec::len),
            "solutions": solutions,
            "audience": d.get("audience").cloned().unwrap_or_else(|| json!(if solutions { "teacher" } else { "student" })),
            "_identity": {"id": d["id"], "title": d["title"], "statement_md": d["statement_md"],
                          "checker": d["checker"], "io": d["io"], "progress_key": d["progress_key"]}
        })
    }

    pub fn view(&self) -> Value {
        let mut view = self.document.clone();
        view["package_hash"] = json!(self.hash);
        view["file_hash"] = json!(self.file_hash);
        view["memory_enforced"] = json!(false);
        if let Some(tests) = view["tests"].as_array_mut() {
            for test in tests {
                let mut item = json!({"id":test["id"], "visibility":test["visibility"]});
                if test["visibility"] == "sample" {
                    for key in ["input", "answer"] {
                        let value = test[key].as_str().unwrap_or("");
                        item[key] = json!(preview(value.as_bytes()));
                        if value.len() > 4096 {
                            item[format!("{key}_truncated")] = json!(true);
                        }
                    }
                }
                *test = item;
            }
        }
        view
    }
}
pub fn preview(data: &[u8]) -> String {
    String::from_utf8_lossy(&data[..data.len().min(4096)]).into_owned()
}
pub fn check(actual: &[u8], answer: &[u8], kind: &str) -> bool {
    if kind == "exact" {
        actual == answer
    } else {
        actual
            .split(u8::is_ascii_whitespace)
            .filter(|s| !s.is_empty())
            .eq(answer
                .split(u8::is_ascii_whitespace)
                .filter(|s| !s.is_empty()))
    }
}

fn float_tolerances(config: &Value) -> Option<(f64, f64)> {
    let absolute = config["absolute_tolerance"].as_f64()?;
    let relative = config["relative_tolerance"].as_f64()?;
    if absolute.is_finite() && relative.is_finite()
        && (0.0..=1.0).contains(&absolute) && (0.0..=1.0).contains(&relative)
        && (absolute > 0.0 || relative > 0.0) {
        Some((absolute, relative))
    } else { None }
}
pub fn check_with_config(actual: &[u8], answer: &[u8], config: &Value) -> bool {
    if config["type"] != "float" {
        return check(actual, answer, config["type"].as_str().unwrap_or("tokens"));
    }
    let Some((absolute, relative)) = float_tolerances(config) else { return false; };
    let mut actual = actual.split(u8::is_ascii_whitespace).filter(|s| !s.is_empty());
    let mut answer = answer.split(u8::is_ascii_whitespace).filter(|s| !s.is_empty());
    loop {
        match (actual.next(), answer.next()) {
            (None, None) => return true,
            (Some(a), Some(b)) => {
                let parse = |bytes: &[u8]| std::str::from_utf8(bytes).ok()?.parse::<f64>().ok();
                let (Some(a), Some(b)) = (parse(a), parse(b)) else { return false; };
                if !a.is_finite() || !b.is_finite() || (a-b).abs() > absolute.max(relative*b.abs()) {
                    return false;
                }
            }
            _ => return false,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    pub fn fixture() -> Value {
        json!({"format":"magide.problem","schema_version":1,"kind":"judge","id":"sum","title":"Tổng","statement_md":"# Tổng", "languages":["cpp","python"],"limits":{"wall_ms":1000,"output_bytes":1024,"memory_mib":256},"checker":{"type":"tokens","version":1},"io":{"mode":"stdio"},"solutions":[],"tests":[{"id":"001","input":"","answer":"","visibility":"sample"}]})
    }
    #[test]
    fn progress_identity_is_optional_and_validated() {
        let mut d = fixture();
        d["progress_key"] = json!("0123456789abcdef0123456789abcdef");
        let problem = Problem::validate(d.clone()).unwrap();
        assert_eq!(problem.view()["progress_key"], d["progress_key"]);
        for key in [json!("short"), json!(null), json!(5), json!("ABCDEF0123456789ABCDEF0123456789") ] {
            d["progress_key"] = key;
            assert!(Problem::validate(d.clone()).is_err());
        }
    }
    #[test]
    fn empty_answer_is_valid_missing_is_not() {
        assert!(Problem::validate(fixture()).is_ok());
        let mut d = fixture();
        d["tests"][0].as_object_mut().unwrap().remove("answer");
        assert!(Problem::validate(d).is_err());
    }
    #[test]
    fn difficulty_rating_and_float_checker() {
        for stars in [json!(0), json!(6), Value::Null] {
            let mut d = fixture(); d["difficulty_stars"] = stars;
            assert!(Problem::validate(d).is_ok());
        }
        for stars in [json!(-1), json!(7), json!(true), json!(2.5), json!("3")] {
            let mut d = fixture(); d["difficulty_stars"] = stars;
            assert!(Problem::validate(d).is_err());
        }
        let config = json!({"type":"float","version":1,"absolute_tolerance":0.00001,"relative_tolerance":0});
        let mut d = fixture(); d["checker"] = config.clone();
        assert!(Problem::validate(d.clone()).is_ok());
        assert!(check_with_config(b"1.41421356237\n 0", b"1.414214 0.000000", &config));
        for bad in [b"1.4143 0".as_slice(), b"NaN 0", b"inf 0", b"1e999 0", b"1.414214", b"1.414214 0 5"] {
            assert!(!check_with_config(bad, b"1.414214 0.000000", &config));
        }
        d["checker"]["absolute_tolerance"] = json!(0);
        assert!(Problem::validate(d).is_err());
        let relative = json!({"type":"float","version":1,"absolute_tolerance":0,"relative_tolerance":0.000001});
        assert!(check_with_config(b"1000000.1", b"1000000", &relative));
        assert!(!check_with_config(b"1000002", b"1000000", &relative));
    }
    #[test]
    fn checker_semantics() {
        assert!(check(b"  5\r\n7\t", b"5 7", "tokens"));
        assert!(!check(b"5\r\n", b"5\n", "exact"));
        assert!(!check("a\u{a0}b".as_bytes(), b"a b", "tokens"));
        assert!(check(&[255, 0], &[255, 0], "exact"));
        assert!(check(b"", b" \n", "tokens"));
    }
    #[test]
    fn malformed_and_unsafe_data() {
        for (field, value) in [
            ("schema_version", json!(2)),
            ("languages", json!(["java"])),
            ("tests", json!([])),
        ] {
            let mut d = fixture();
            d[field] = value;
            assert!(Problem::validate(d).is_err());
        }
        let mut d = fixture();
        let duplicate = d["tests"][0].clone();
        d["tests"].as_array_mut().unwrap().push(duplicate);
        assert!(Problem::validate(d).is_err());
        for name in ["../x", "C:\\x", "x/y", "stdin.txt", "CON"] {
            assert!(file_name(&json!(name)).is_err());
        }
    }
    #[test]
    fn private_data_not_in_view() {
        let mut d = fixture();
        d["tests"][0]["visibility"] = json!("private");
        let p = Problem::validate(d).unwrap();
        assert!(p.view()["tests"][0].get("input").is_none());
        assert!(p.view()["tests"][0].get("answer").is_none());
    }

    #[test]
    fn catalog_summary_contains_identity_but_no_test_payloads() {
        let mut d = fixture();
        d["tests"][0]["input"] = json!("private-input-marker");
        d["tests"][0]["answer"] = json!("private-answer-marker");
        d["tests"][0]["visibility"] = json!("private");
        let summary = Problem::validate(d.clone()).unwrap().summary();
        assert_eq!(summary["id"], d["id"]);
        assert_eq!(summary["tests"], json!(d["tests"].as_array().unwrap().len()));
        assert_eq!(summary["_identity"]["statement_md"], d["statement_md"]);
        let serialized = serde_json::to_string(&summary).unwrap();
        assert!(!serialized.contains("private-input-marker"));
        assert!(!serialized.contains("private-answer-marker"));
    }
}
