use crate::{generator, structured};
use serde_json::{json, Value};
use std::io;

const MAX_LINES: usize = 80;
const MAX_BYTES: usize = 4096;
const MAX_CELLS: usize = 2048;

/// Only used by input_sample. Generation unwinds at a display boundary, even
/// inside nested repeats. No partial sample ever enters the author job pipeline.
#[derive(Default)]
pub(crate) struct Sample {
    pub path: Vec<String>,
    lines: Vec<Vec<String>>,
    input: String,
    reduced: bool,
}

pub(crate) fn field_id(field: &Value) -> String {
    field["_id"]
        .as_str()
        .filter(|s| s.len() <= 128)
        .or_else(|| field["name"].as_str())
        .unwrap_or_default()
        .to_owned()
}

pub(crate) fn stop() -> io::Error {
    io::Error::new(io::ErrorKind::WouldBlock, "Đã rút gọn mẫu")
}

impl Sample {
    // Some generators (sorting, permutations) need the whole collection.
    // Draw a smaller example and stop after that field in this case.
    pub fn dimensions(&mut self, rows: usize, cols: usize) -> (usize, usize) {
        let c = cols.min(MAX_CELLS);
        let r = rows.min(MAX_CELLS / c.max(1));
        self.reduced |= (r, c) != (rows, cols);
        (r, c)
    }
    pub fn graph(&mut self, n: usize, count: usize) -> (usize, usize) {
        // For n > 512 a connected graph has at least 512 edges; the
        // reduced graph still satisfies the simple/connected constraints.
        let reduced = (n.min(512), count.min(512));
        self.reduced |= reduced != (n, count);
        reduced
    }
    pub fn next_field(&self) -> io::Result<()> {
        if self.reduced {
            return Err(stop());
        }
        Ok(())
    }
    pub fn push(&mut self, text: &str, join: bool) -> io::Result<()> {
        if join && !self.lines.is_empty() {
            self.input.pop();
            self.input.push(' ');
        } else {
            if self.lines.len() >= MAX_LINES || self.input.len() >= MAX_BYTES {
                return Err(stop());
            }
            self.lines.push(vec![]);
        }
        let ids = self.lines.last_mut().unwrap();
        for id in &self.path {
            if !ids.contains(id) {
                ids.push(id.clone());
            }
        }
        let mut n = text.len().min(MAX_BYTES - self.input.len());
        while !text.is_char_boundary(n) {
            n -= 1;
        }
        self.input.push_str(&text[..n]);
        if n < text.len() || self.input.len() >= MAX_BYTES {
            return Err(stop());
        }
        self.input.push('\n');
        Ok(())
    }
}

pub fn generate(config: &Value) -> io::Result<Value> {
    let mut sample = Sample::default();
    let result = if config["engine"] == "structured-v1" {
        structured::Config::parse(config)?.generate_inner(1, || false, Some(&mut sample))
    } else {
        generator::Config::parse(config)?.generate_inner(1, || false, Some(&mut sample))
    };
    if let Err(e) = result {
        if e.kind() != io::ErrorKind::WouldBlock {
            return Err(e);
        }
        sample.reduced = true;
    }
    if sample.lines.is_empty() && !sample.reduced {
        sample.input.push('\n');
    }
    Ok(json!({"input":sample.input,"lines":sample.lines,"truncated":sample.reduced}))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn config(fields: Value) -> Value {
        json!({"seed":27,"fields":fields,"groups":[{"id":"main","pattern":"random","count":4}]})
    }
    #[test]
    fn both_engines_match_first_real_input() {
        let mut c = config(json!([
            {"name":"n","type":"int","min":2,"max":2,"_id":"a"},
            {"name":"m","type":"int","min":3,"max":9,"_id":"b","join_previous":true},
            {"name":"A","type":"matrix","rows":"n","cols":"m","min":1,"max":99,"_id":"c"}
        ]));
        for structured in [false, true] {
            let real = if structured {
                c["engine"] = json!("structured-v1");
                structured::Config::parse(&c)
                    .unwrap()
                    .generate(1, || false)
                    .unwrap()
            } else {
                generator::Config::parse(&c).unwrap().generate(1).unwrap()
            };
            let sample = generate(&c).unwrap();
            assert_eq!(sample["lines"], json!([["a", "b"], ["c"], ["c"]]));
            assert_eq!(sample["input"], real[0]["input"]);
            assert_eq!(sample["truncated"], false);
        }
    }
    #[test]
    fn nested_ids_and_early_exit() {
        let mut c = config(
            json!([{"name":"cases","type":"repeat","count":100000,"fields":[
            {"name":"queries","type":"records","count":2,"variants":[{"prefix":"1","fields":[
                {"name":"l","type":"int","min":1,"max":10,"_id":"left"},
                {"name":"r","type":"int","min":"l","max":10,"_id":"right"}
            ]}]}]}]),
        );
        c["engine"] = json!("structured-v1");
        let sample = generate(&c).unwrap();
        assert_eq!(
            sample["lines"][0],
            json!(["cases", "queries", "left", "right"])
        );
        assert_eq!(sample["lines"].as_array().unwrap().len(), MAX_LINES);
        assert_eq!(sample["truncated"], true);
    }
    #[test]
    fn limits_and_invalid_domains() {
        let mut c = config(json!([{"name":"s","type":"string","length":100000,"alphabet":"ờ"}]));
        for engine in ["splitmix64-v1", "structured-v1"] {
            c["engine"] = json!(engine);
            let sample = generate(&c).unwrap();
            assert!(sample["input"].as_str().unwrap().len() <= MAX_BYTES);
            assert_eq!(sample["truncated"], true);
        }
        c["fields"] = json!([{"name":"graph","type":"graph","vertices":10000,"edges":10000,"connected":true}]);
        let sample = generate(&c).unwrap();
        assert_eq!(sample["lines"].as_array().unwrap().len(), MAX_LINES);
        c["fields"] =
            json!([{"name":"A","type":"array","length":100000,"min":1,"max":9000,"unique":true}]);
        assert!(generate(&c).is_err());
    }
}
