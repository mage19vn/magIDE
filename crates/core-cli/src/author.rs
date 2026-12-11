//! Transactional generation/export jobs. User code runs only through the existing supervisor.
use crate::{
    digest::sha256,
    generator::Config,
    problem::{preview, Problem, MAX_PACKAGE},
    runner::{add_tool_path, supervise, tool, Policy, Workspace},
    EventSink,
};
use serde_json::{json, Value};
use std::{
    collections::HashSet,
    fs::{self, File},
    io::{self, Read, Write},
    path::{Path, PathBuf},
    process::Command,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
};

struct Failure {
    status: &'static str,
    message: String,
    diagnostic: String,
}
impl From<io::Error> for Failure {
    fn from(e: io::Error) -> Self {
        Self {
            status: if e.kind() == io::ErrorKind::Interrupted {
                "cancelled"
            } else if e.kind() == io::ErrorKind::InvalidData {
                "data_error"
            } else {
                "system_error"
            },
            message: e.to_string(),
            diagnostic: String::new(),
        }
    }
}
type Result<T> = std::result::Result<T, Failure>;
fn invalid(message: impl Into<String>) -> Failure {
    Failure {
        status: "data_error",
        message: message.into(),
        diagnostic: String::new(),
    }
}
fn cancelled(cancel: &AtomicBool) -> Result<()> {
    if cancel.load(Ordering::Relaxed) {
        Err(Failure {
            status: "cancelled",
            message: "Đã hủy; bộ test cũ được giữ nguyên.".into(),
            diagnostic: String::new(),
        })
    } else {
        Ok(())
    }
}
fn read_text(path: &Path) -> Result<String> {
    let meta = fs::symlink_metadata(path)?;
    if !meta.is_file() || meta.file_type().is_symlink() {
        return Err(invalid(
            "Test phải là file thường, không phải symlink/thư mục.",
        ));
    }
    let mut data = Vec::new();
    File::open(path)?
        .take(1024 * 1024 + 1)
        .read_to_end(&mut data)?;
    if data.len() > 1024 * 1024 {
        return Err(invalid("Input/Output vượt 1 MiB."));
    }
    String::from_utf8(data).map_err(|_| invalid("Input/Output sinh ra không phải UTF-8."))
}
fn artifact(path: &str, value: &Value) -> Result<()> {
    let data = serde_json::to_vec_pretty(value).map_err(io::Error::other)?;
    if data.len() as u64 > MAX_PACKAGE {
        return Err(invalid(
            "Dữ liệu vượt 16 MiB; giảm số lượng/kích thước test.",
        ));
    }
    artifact_data(path, &data)
}
fn artifact_data(path: &str, data: &[u8]) -> Result<()> {
    let target = Path::new(path);
    if target.exists() {
        return Err(invalid(
            "Tệp staging đã tồn tại; không ghi đè kết quả phiên trước.",
        ));
    }
    let temporary = target.with_extension("tmp");
    let mut file = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&temporary)?;
    file.write_all(&data)?;
    file.sync_all()?;
    drop(file);
    fs::rename(&temporary, target)?;
    Ok(())
}
pub fn run(
    params: &Value,
    sink: &EventSink,
    cancel: Arc<AtomicBool>,
    controls: mpsc::Receiver<Value>,
) -> io::Result<Value> {
    match execute(params, sink, &cancel, &controls) {
        Ok(result) => Ok(result),
        Err(error) => Ok(
            json!({"kind":"author","status":error.status,"message":error.message,"diagnostic":error.diagnostic}),
        ),
    }
}
struct Prepared {
    source: PathBuf,
    executable: PathBuf,
    cpp: bool,
    interpreter: String,
    hash: String,
    version: String,
}
fn check_process(result: &Value, root: &Path, phase: &str) -> Result<()> {
    if result["status"] == "ok" {
        return Ok(());
    }
    let status = match result["status"].as_str().unwrap_or("") {
        "cancelled" => "cancelled",
        "compile_error" => "compile_error",
        "timeout" => "timeout",
        "output_limit" => "output_limit",
        _ => "runtime_error",
    };
    let diagnostic = File::open(root.join(format!("{phase}-stderr.bin")))
        .and_then(|f| {
            let mut b = Vec::new();
            f.take(4096).read_to_end(&mut b)?;
            Ok(preview(&b))
        })
        .unwrap_or_default();
    Err(Failure {
        status,
        message: format!("Pha {phase} không hoàn thành ({status}). Bộ test cũ được giữ nguyên."),
        diagnostic,
    })
}
fn prepare(
    spec: &Value,
    tools: &Value,
    root: &Path,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
    label: &str,
) -> Result<Prepared> {
    cancelled(cancel)?;
    let language = spec["language"].as_str().unwrap_or("");
    let source_text = spec["source"]
        .as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 5 * 1024 * 1024)
        .ok_or_else(|| invalid(format!("{label}: cần mã nguồn, tối đa 5 MiB.")))?;
    if !["cpp", "python"].contains(&language) {
        return Err(invalid("File sinh/lời giải chỉ hỗ trợ C++17 hoặc Python."));
    }
    fs::create_dir(root)?;
    let cpp = language == "cpp";
    let source = root.join(if cpp { "main.cpp" } else { "main.py" });
    let executable = root.join(if cfg!(windows) {
        "program.exe"
    } else {
        "program"
    });
    fs::write(&source, source_text)?;
    fs::write(root.join("stdin.txt"), "")?;
    let tool_params = json!({"tools":tools});
    let program = tool(
        &tool_params,
        if cpp { "cpp" } else { "python" },
        if cpp { "g++" } else { "python" },
    );
    let mut probe = Command::new(&program);
    probe.arg("--version").current_dir(root);
    let result = supervise(
        probe,
        root,
        "version",
        3000,
        false,
        sink,
        cancel,
        controls,
        Policy {
            limit: 65536,
            emit_output: false,
            ..Policy::default()
        },
    )?;
    if result["status"] == "cancelled" {
        cancelled(cancel)?;
    }
    let mut version = fs::read(root.join("version-stdout.bin"))?;
    version.extend(fs::read(root.join("version-stderr.bin"))?);
    sink.emit("author_progress", json!({"phase":"compile","label":label}));
    let mut command = Command::new(&program);
    if cpp {
        command
            .args([
                "-std=c++17",
                "-O2",
                "-Wall",
                "-Wextra",
                "-fdiagnostics-color=never",
                "main.cpp",
                "-o",
            ])
            .arg(executable.file_name().unwrap());
    } else {
        command.args([
            "-c",
            "import py_compile;py_compile.compile('main.py',doraise=True)",
        ]);
    }
    command
        .current_dir(root)
        .env("PYTHONIOENCODING", "utf-8")
        .env("PYTHONUTF8", "1");
    let compiled = supervise(
        command,
        root,
        "compile",
        30000,
        false,
        sink,
        cancel,
        controls,
        Policy {
            emit_output: false,
            ..Policy::default()
        },
    )?;
    check_process(&compiled, root, "compile")?;
    Ok(Prepared {
        source,
        executable,
        cpp,
        interpreter: program,
        hash: sha256(source_text.as_bytes()),
        version: preview(&version).trim().to_string(),
    })
}
impl Prepared {
    fn command(&self) -> Command {
        if self.cpp {
            let mut command = Command::new(&self.executable);
            add_tool_path(&mut command, &self.interpreter);
            command
        } else {
            let mut c = Command::new(&self.interpreter);
            c.arg("-u").arg(&self.source);
            c
        }
    }
    fn execute(
        &self,
        case: &Path,
        input: &str,
        seed: u64,
        index: usize,
        generator: bool,
        folder: bool,
        io_mode: &Value,
        timeout: u64,
        sink: &EventSink,
        cancel: &AtomicBool,
        controls: &mpsc::Receiver<Value>,
    ) -> Result<String> {
        cancelled(cancel)?;
        fs::create_dir(case)?;
        fs::write(case.join("stdin.txt"), input)?;
        let mut command = self.command();
        command
            .current_dir(case)
            .env("PYTHONIOENCODING", "utf-8")
            .env("PYTHONUTF8", "1");
        let mut output_file = None;
        if generator {
            command
                .arg(seed.to_string())
                .arg(index.to_string())
                .env("MAGIDE_SEED", seed.to_string())
                .env("MAGIDE_INDEX", index.to_string())
                .env("MAGIDE_OUTPUT_DIR", case);
        } else if io_mode["mode"] != "stdio" {
            let input_name = io_mode["input_file"]
                .as_str()
                .ok_or_else(|| invalid("Thiếu tên file Input."))?;
            let output_name = io_mode["output_file"]
                .as_str()
                .ok_or_else(|| invalid("Thiếu tên file Output."))?;
            // Validate file names through the same package validator as the judge.
            validate_tests(&[], io_mode)?;
            fs::write(case.join(input_name), input)?;
            output_file = Some(case.join(output_name));
        }
        let policy = Policy {
            limit: 1024 * 1024,
            emit_output: false,
            file_output: output_file.as_deref(),
            directory_limit: if folder { Some(16 * 1024 * 1024) } else { None },
        };
        let result = supervise(
            command, case, "run", timeout, false, sink, cancel, controls, policy,
        )?;
        check_process(&result, case, "run")?;
        if folder {
            return Ok(String::new());
        }
        let stdout = case.join("run-stdout.bin");
        if let Some(path) = &output_file {
            if path.exists() || io_mode["mode"] == "files" {
                return read_text(path);
            }
        }
        read_text(&stdout)
    }
}
fn blockly_inputs(
    params: &Value,
    root: &Path,
    timeout: u64,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
) -> Result<(Vec<Value>, usize)> {
    let config = &params["config"];
    if params["generator"]["language"] != "python"
        || config["runtime_version"] != "magide-blockly-1"
    {
        return Err(invalid(
            "Blockly cần Python và runtime magide-blockly-1; kiểm tra phiên bản ứng dụng.",
        ));
    }
    let source = params["generator"]["source"].as_str().unwrap_or("");
    if config["program_hash"].as_str() != Some(sha256(source.as_bytes()).as_str()) {
        return Err(invalid(
            "Mã Blockly không khớp snapshot; biên dịch lại chương trình khối.",
        ));
    }
    let seed = config["seed"]
        .as_u64()
        .ok_or_else(|| invalid("Seed Blockly phải là số nguyên 64 bit không âm."))?;
    let groups = config["groups"]
        .as_array()
        .filter(|g| !g.is_empty() && g.len() <= 64)
        .ok_or_else(|| invalid("Blockly cần 1…64 nhóm test."))?;
    let mut ids = HashSet::new();
    let mut total = 0usize;
    for group in groups {
        let id = group["id"].as_str().unwrap_or("");
        if id.is_empty()
            || id.len() > 40
            || !id.as_bytes()[0].is_ascii_alphabetic()
            || !id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
            || !ids.insert(id)
        {
            return Err(invalid("ID nhóm Blockly thiếu, trùng hoặc không hợp lệ."));
        }
        let pattern = group["pattern"].as_str().unwrap_or("");
        if !crate::generator::PATTERNS.contains(&pattern)
            && ![
                "tree_path",
                "tree_star",
                "tree_balanced",
                "graph_sparse",
                "graph_dense",
                "queries_single",
                "queries_full",
            ]
            .contains(&pattern)
        {
            return Err(invalid("Nhóm Blockly không được hỗ trợ."));
        }
        if !["auto", "min", "max", "random"]
            .contains(&group["size_mode"].as_str().unwrap_or("auto"))
        {
            return Err(invalid("Kích thước nhóm Blockly không hợp lệ."));
        }
        total += group["count"]
            .as_u64()
            .filter(|c| *c > 0 && *c <= 500)
            .ok_or_else(|| invalid("Mỗi nhóm Blockly cần 1…500 test."))? as usize;
    }
    if total > 500 || config["total_count"].as_u64() != Some(total as u64) {
        return Err(invalid("Tổng test Blockly không khớp hoặc vượt 500."));
    }
    let distribution = config["distribution"].as_str().unwrap_or("uniform");
    if !["uniform", "boundary", "near_zero", "clustered"].contains(&distribution) {
        return Err(invalid("Phân bố Blockly không hợp lệ."));
    }
    let generator = prepare(
        &params["generator"],
        &params["tools"],
        &root.join("blockly-program"),
        sink,
        cancel,
        controls,
        "chương trình Blockly",
    )?;
    let preview_mode = params["mode"] == "preview";
    let limit = if preview_mode { 3 } else { 500 };
    let mut tests = Vec::new();
    let mut bytes = 0usize;
    for group in groups {
        for i in 0..group["count"].as_u64().unwrap() {
            cancelled(cancel)?;
            if tests.len() >= limit {
                return Ok((tests, total));
            }
            let id = format!("blk-{}-{:04}", group["id"].as_str().unwrap(), i + 1);
            let child_seed =
                u64::from_str_radix(&sha256(format!("{seed}:{id}").as_bytes())[..16], 16).unwrap();
            let context = json!({"pattern":group["pattern"],"size_mode":group["size_mode"].as_str().unwrap_or("auto"),"distribution":distribution,"trace":preview_mode||config["trace"]==true});
            let case = root.join(format!("blockly-{:04}", tests.len()));
            sink.emit(
                "author_progress",
                json!({"phase":"generate","completed":tests.len(),"total":total,"id":id}),
            );
            let input = generator
                .execute(
                    &case,
                    &serde_json::to_string(&context).map_err(io::Error::other)?,
                    child_seed,
                    (i + 1) as usize,
                    true,
                    false,
                    &json!({"mode":"stdio"}),
                    timeout,
                    sink,
                    cancel,
                    controls,
                )
                .map_err(|mut error| {
                    error.message = format!("Blockly · {id}: {}", error.message);
                    error
                })?;
            bytes += input.len();
            if bytes > 12 * 1024 * 1024 {
                return Err(invalid("Lô Input Blockly vượt 12 MiB."));
            }
            let mut test = json!({"id":id,"input":input,"visibility":"private","provenance":{"engine":"blockly-v1","runtime_version":"magide-blockly-1","program_hash":generator.hash,"tool_version":generator.version,"seed":child_seed,"root_seed":seed,"group":group["id"],"pattern":group["pattern"],"index":i+1}});
            if preview_mode || config["trace"] == true {
                if let Ok(text) = read_text(&case.join("blockly-trace.json")) {
                    if text.len() <= 65536 {
                        if let Ok(trace) = serde_json::from_str::<Value>(&text) {
                            test["blockly_preview"] = trace;
                        }
                    }
                }
            }
            tests.push(test);
        }
    }
    Ok((tests, total))
}

fn validate_tests(tests: &[Value], io_mode: &Value) -> Result<()> {
    let d = json!({"format":"magide.problem","schema_version":1,"kind":"statement","id":"validation","title":"Validation","statement_md":"Validation","languages":["cpp","python"],"limits":{"wall_ms":1000,"output_bytes":8388608,"memory_mib":256},"checker":{"type":"tokens","version":1},"io":io_mode,"solutions":[],"tests":tests.iter().map(|t| {let mut t=t.clone();t["visibility"]=json!("sample");t}).collect::<Vec<_>>()});
    Problem::validate(d).map_err(Failure::from)?;
    Ok(())
}
fn folder_inputs(folder: &Path, max: usize) -> Result<Vec<Value>> {
    let mut files = std::collections::BTreeMap::new();
    for entry in fs::read_dir(folder)? {
        let entry = entry?;
        let path = entry.path();
        let ext = path
            .extension()
            .and_then(|v| v.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        if ["in", "inp", "out", "ans"].contains(&ext.as_str()) {
            if fs::symlink_metadata(&path)?.file_type().is_symlink() {
                return Err(invalid("Không nhập symlink từ file sinh."));
            }
            let key = entry.file_name().to_string_lossy().to_lowercase();
            if files.insert(key, path).is_some() {
                return Err(invalid("Tên file test bị trùng khi bỏ qua hoa/thường."));
            }
        }
    }
    let mut tests = Vec::new();
    let mut stems = HashSet::new();
    for (key, path) in &files {
        if !key.ends_with(".in") && !key.ends_with(".inp") {
            continue;
        }
        let stem = path.file_stem().unwrap().to_string_lossy().to_lowercase();
        if !stems.insert(stem.clone()) {
            return Err(invalid(
                "Có cả .in và .inp trùng tên; giữ lại một Input cho mỗi test.",
            ));
        }
        let out = files.get(&format!("{stem}.out"));
        let ans = files.get(&format!("{stem}.ans"));
        if out.is_some() && ans.is_some() {
            return Err(invalid("Có cả .out và .ans cho cùng test."));
        }
        let input = read_text(path)?;
        let mut test = json!({"id":format!("file-{:04}",tests.len()+1),"input":input,"visibility":"private","provenance":{"engine":"file-v1","file":path.file_name().unwrap().to_string_lossy()}});
        if let Some(answer) = out.or(ans) {
            test["answer"] = json!(read_text(answer)?);
            test["answer_origin"] =
                json!({"kind":"generator","input_hash":sha256(input.as_bytes())});
        }
        tests.push(test);
    }
    if tests.is_empty() || tests.len() > max {
        return Err(invalid(format!(
            "File sinh tạo {} Input; cần 1..{max} tệp .in/.inp ở thư mục gốc.",
            tests.len()
        )));
    }
    Ok(tests)
}
pub fn export_document(document: Value, audience: &str) -> std::result::Result<Value, io::Error> {
    let problem = Problem::validate(document)?;
    let d = &problem.document;
    if d["kind"] != "judge" {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "Cần gói giáo viên để xuất.",
        ));
    }
    let samples = d["tests"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|t| t["visibility"] == "sample")
        .count();
    if samples != 3 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "Chọn đúng 3 test mẫu trước khi xuất.",
        ));
    }
    for test in d["tests"].as_array().unwrap() {
        if let Some(origin) = test.get("answer_origin") {
            let matches_input = origin["input_hash"].as_str()
                == Some(sha256(test["input"].as_str().unwrap().as_bytes()).as_str());
            let matches_source = origin["kind"] != "reference"
                || d["solutions"].as_array().unwrap().iter().any(|s| {
                    origin["source_hash"].as_str()
                        == Some(sha256(s["source"].as_str().unwrap().as_bytes()).as_str())
                });
            if !matches_input || !matches_source {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    format!(
                        "Test {} có Output cũ; tạo lại Output trước khi xuất.",
                        test["id"]
                    ),
                ));
            }
        }
    }
    if audience == "teacher" {
        return Ok(problem.document);
    }
    if audience != "student" && audience != "contest" {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "Loại bản xuất không hợp lệ.",
        ));
    }
    let mut public = json!({});
    for key in [
        "format",
        "schema_version",
        "id",
        "title",
        "statement_md",
        "languages",
        "limits",
        "checker",
        "io",
    ] {
        public[key] = d[key].clone();
    }
    if let Some(stars) = d.get("difficulty_stars") {
        public["difficulty_stars"] = stars.clone();
    }
    if let Some(key) = d.get("progress_key") {
        public["progress_key"] = key.clone();
    }
    public["kind"] = json!("statement");
    public["solutions"] = json!([]);
    public["tests"] = json!(d["tests"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|t| t["visibility"] == "sample")
        .map(
            |t| json!({"id":t["id"],"input":t["input"],"answer":t["answer"],"visibility":"sample"})
        )
        .collect::<Vec<_>>());
    if audience == "contest" {
        public["kind"] = json!("judge");
        public["audience"] = json!("contest");
        public["tests"] = json!(d["tests"].as_array().unwrap().iter().map(|test| {
            json!({"id":test["id"],"input":test["input"],"answer":test["answer"],"visibility":test["visibility"]})
        }).collect::<Vec<_>>());
    }
    Ok(Problem::validate(public)?.document)
}
fn validate_inputs(
    params: &Value,
    root: &Path,
    tests: &mut [Value],
    timeout: u64,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
) -> Result<()> {
    let Some(spec) = params.get("validator") else {
        return Ok(());
    };
    if !spec["source"]
        .as_str()
        .is_some_and(|s| !s.trim().is_empty())
    {
        return Err(invalid("Bộ kiểm tra Input thiếu mã nguồn."));
    }
    let validator = prepare(
        spec,
        &params["tools"],
        &root.join("validator"),
        sink,
        cancel,
        controls,
        "bộ kiểm tra Input",
    )?;
    let total = tests.len();
    for (i, test) in tests.iter_mut().enumerate() {
        cancelled(cancel)?;
        sink.emit(
            "author_progress",
            json!({"phase":"validate","completed":i,"total":total,"id":test["id"]}),
        );
        let input = test["input"]
            .as_str()
            .filter(|s| s.len() <= 1024 * 1024)
            .ok_or_else(|| invalid("Input thiếu hoặc vượt 1 MiB."))?;
        let case = root.join(format!("validate-{i:04}"));
        if let Err(mut failure) = validator.execute(
            &case,
            input,
            0,
            i + 1,
            false,
            false,
            &json!({"mode":"stdio"}),
            timeout,
            sink,
            cancel,
            controls,
        ) {
            if failure.status == "runtime_error" {
                failure.status = "data_error";
            }
            if failure.diagnostic.is_empty() {
                failure.diagnostic = File::open(case.join("run-stdout.bin"))
                    .and_then(|f| {
                        let mut b = Vec::new();
                        f.take(4096).read_to_end(&mut b)?;
                        Ok(preview(&b))
                    })
                    .unwrap_or_default();
            }
            failure.message = format!(
                "Validator không chấp nhận test {}: {}",
                test["id"], failure.message
            );
            return Err(failure);
        }
        test["input_validation"] = json!({"source_hash":validator.hash,"input_hash":sha256(input.as_bytes()),"tool_version":validator.version});
    }
    Ok(())
}
fn validated_export(
    params: &Value,
    audience: &str,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
) -> Result<Value> {
    let mut document = export_document(params["document"].clone(), "teacher")?;
    if params.get("validator").is_some() {
        let workspace = Workspace::new("validate-export")?;
        let timeout = params["wall_ms"].as_u64().unwrap_or(3000).clamp(100, 60000);
        validate_inputs(
            params,
            &workspace.0,
            document["tests"].as_array_mut().unwrap(),
            timeout,
            sink,
            cancel,
            controls,
        )?;
    }
    Ok(export_document(document, audience)?)
}
fn execute(
    params: &Value,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
) -> Result<Value> {
    let mode = params["mode"].as_str().unwrap_or("");
    let artifact_file = params["artifact_file"]
        .as_str()
        .filter(|s| !s.is_empty())
        .ok_or_else(|| invalid("Thiếu thư mục staging của phiên."))?;
    cancelled(cancel)?;
    if mode == "export_tests" {
        let document = validated_export(params, "teacher", sink, cancel, controls)?;
        let parent = fs::canonicalize(params["directory"].as_str().unwrap_or(""))?;
        if !parent.is_dir() {
            return Err(invalid("Chọn một thư mục đích."));
        }
        let stamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let staging_path = parent.join(format!(".magide-tests-{stamp}"));
        let destination = parent.join(format!(
            "{}-tests-{stamp}",
            document["id"].as_str().unwrap()
        ));
        // Both paths are generated direct children of the user's selected, canonical parent.
        if staging_path.parent() != Some(parent.as_path())
            || destination.parent() != Some(parent.as_path())
        {
            return Err(invalid("Thư mục đích không hợp lệ."));
        }
        fs::create_dir(&staging_path)?;
        let staging = Workspace(staging_path);
        let tests = document["tests"].as_array().unwrap();
        for (index, test) in tests.iter().enumerate() {
            cancelled(cancel)?;
            let id = test["id"].as_str().unwrap();
            fs::write(
                staging.0.join(format!("{id}.in")),
                test["input"].as_str().unwrap(),
            )?;
            fs::write(
                staging.0.join(format!("{id}.out")),
                test["answer"].as_str().unwrap(),
            )?;
            sink.emit(
                "author_progress",
                json!({"phase":"export","completed":index+1,"total":tests.len()}),
            );
        }
        fs::write(
            staging.0.join("problem.mgj"),
            crate::mgj::encode(&serde_json::to_vec(&document).map_err(io::Error::other)?)?,
        )?;
        cancelled(cancel)?;
        fs::rename(&staging.0, &destination)?;
        artifact(
            artifact_file,
            &json!({"directory":destination,"count":tests.len()}),
        )?;
        return Ok(
            json!({"kind":"author","status":"ok","mode":mode,"artifact_file":artifact_file,"count":tests.len()}),
        );
    }
    if mode == "export" {
        let document = validated_export(
            params,
            params["audience"].as_str().unwrap_or(""),
            sink,
            cancel,
            controls,
        )?;
        cancelled(cancel)?;
        let encoded = params["package_encoding"] == "mgj-v2"
            || params["package_encoding"] == "mgj-v1"
            || crate::mgj::is_mgj(Path::new(
                params["destination"].as_str().unwrap_or("problem.json"),
            ));
        if encoded {
            let data = serde_json::to_vec(&document).map_err(io::Error::other)?;
            let data = if params["package_encoding"] == "mgj-v1" {
                crate::mgj::encode_v1(&data)?
            } else {
                crate::mgj::encode(&data)?
            };
            artifact_data(artifact_file, &data)?;
        } else {
            artifact(artifact_file, &document)?;
        }
        return Ok(
            json!({"kind":"author","status":"ok","artifact_file":artifact_file,"mode":mode,"count":document["tests"].as_array().unwrap().len()}),
        );
    }
    let workspace = Workspace::new("author")?;
    let root = &workspace.0;
    let io_mode = params
        .get("io")
        .cloned()
        .unwrap_or_else(|| json!({"mode":"stdio"}));
    validate_tests(&[], &io_mode)?;
    let timeout = params["wall_ms"].as_u64().unwrap_or(3000).clamp(100, 60000);
    let batch = params["batch_id"].as_str().unwrap_or("b1");
    if batch.is_empty()
        || batch.len() > 12
        || !batch
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_')
    {
        return Err(invalid("Batch ID không hợp lệ."));
    }
    let mut tests;
    let total;
    match mode {
        "preview" | "nocode" | "blockly" => {
            if params["config"].get("engine").is_some_and(|e| {
                !matches!(
                    e.as_str(),
                    Some("structured-v1" | "splitmix64-v1" | "blockly-v1")
                )
            }) {
                return Err(invalid(
                    "Engine sinh test chưa được hỗ trợ; kiểm tra phiên bản core/cấu hình.",
                ));
            }
            let limit = if mode == "preview" { 3 } else { 500 };
            if params["config"]["engine"] == "blockly-v1" {
                (tests, total) = blockly_inputs(params, root, timeout, sink, cancel, controls)?;
            } else if mode == "blockly" {
                return Err(invalid("Blockly thiếu engine blockly-v1."));
            } else if params["config"]["engine"] == "structured-v1" {
                let config = crate::structured::Config::parse(&params["config"])?;
                total = config.total;
                tests = config.generate(limit, || cancel.load(Ordering::Relaxed))?;
            } else {
                let config = Config::parse(&params["config"])?;
                total = config.total;
                tests = config.generate_cancellable(limit, || cancel.load(Ordering::Relaxed))?;
            }
        }
        "file" => {
            let generator = prepare(
                &params["generator"],
                &params["tools"],
                &root.join("generator"),
                sink,
                cancel,
                controls,
                "file sinh",
            )?;
            let seed = params["seed"]
                .as_u64()
                .ok_or_else(|| invalid("Seed không hợp lệ."))?;
            let count = params["count"]
                .as_u64()
                .filter(|n| (1..=500).contains(n))
                .ok_or_else(|| invalid("Chọn 1..500 test."))? as usize;
            if params["file_mode"] == "folder" {
                let folder = root.join("generated");
                generator.execute(
                    &folder, "", seed, 0, true, true, &io_mode, timeout, sink, cancel, controls,
                )?;
                tests = folder_inputs(&folder, count)?;
            } else if params["file_mode"] == "stdout" {
                tests = Vec::new();
                for i in 0..count {
                    cancelled(cancel)?;
                    sink.emit(
                        "author_progress",
                        json!({"phase":"generate","completed":i,"total":count}),
                    );
                    let input = generator.execute(
                        &root.join(format!("gen-{i:04}")),
                        "",
                        seed,
                        i + 1,
                        true,
                        false,
                        &io_mode,
                        timeout,
                        sink,
                        cancel,
                        controls,
                    )?;
                    tests.push(json!({"id":format!("file-{:04}",i+1),"input":input,"visibility":"private","provenance":{"engine":"file-stdout-v1","seed":seed,"index":i+1}}));
                }
            } else {
                return Err(invalid("Chọn file sinh stdout hoặc thư mục .in/.out."));
            }
            for test in &mut tests {
                test["provenance"]["generator_hash"] = json!(generator.hash);
                test["provenance"]["tool_version"] = json!(generator.version);
            }
            total = tests.len();
        }
        "answers" => {
            tests = params["tests"]
                .as_array()
                .filter(|v| !v.is_empty() && v.len() <= 500)
                .ok_or_else(|| invalid("Chọn 1..500 test để tạo Output."))?
                .clone();
            total = tests.len();
        }
        _ => return Err(invalid("Chức năng tạo đề không hợp lệ.")),
    }
    validate_inputs(params, root, &mut tests, timeout, sink, cancel, controls)?;
    if mode == "preview" {
        cancelled(cancel)?;
        let mut input_hashes = HashSet::new();
        let mut duplicate_inputs = 0usize;
        let previews: Vec<_> = tests.iter().map(|test| {
            let input = test["input"].as_str().unwrap().as_bytes();
            let hash = sha256(input);
            if !input_hashes.insert(hash.clone()) { duplicate_inputs += 1; }
            json!({"id":test["id"],"input":preview(input),"bytes":input.len(),"input_hash":hash,"provenance":test["provenance"],"blockly":test.get("blockly_preview")})
        }).collect();
        let preview_count = previews.len();
        artifact(artifact_file, &json!({"tests":tests}))?;
        return Ok(
            json!({"kind":"author","status":"ok","mode":mode,"artifact_file":artifact_file,"previews":previews,"count":total,"preview_count":preview_count,"duplicate_inputs":duplicate_inputs}),
        );
    }
    if mode != "answers" {
        for test in &mut tests {
            test["id"] = json!(format!("{batch}-{}", test["id"].as_str().unwrap()));
        }
    }
    let need_reference = mode == "answers" || tests.iter().any(|t| !t["answer"].is_string());
    let reference = if need_reference {
        Some(prepare(
            &params["reference"],
            &params["tools"],
            &root.join("reference"),
            sink,
            cancel,
            controls,
            "lời giải mẫu",
        )?)
    } else {
        None
    };
    let mut bytes = 0;
    for (i, test) in tests.iter_mut().enumerate() {
        cancelled(cancel)?;
        let input = test["input"]
            .as_str()
            .filter(|s| s.len() <= 1024 * 1024)
            .ok_or_else(|| invalid("Input thiếu hoặc vượt 1 MiB."))?
            .to_string();
        sink.emit(
            "author_progress",
            json!({"phase":"answers","completed":i,"total":total,"id":test["id"]}),
        );
        if mode == "answers" || !test["answer"].is_string() {
            let reference = reference.as_ref().unwrap();
            let answer = reference.execute(
                &root.join(format!("answer-{i:04}")),
                &input,
                0,
                i + 1,
                false,
                false,
                &io_mode,
                timeout,
                sink,
                cancel,
                controls,
            )?;
            test["answer"] = json!(answer);
            test["answer_origin"] = json!({"kind":"reference","input_hash":sha256(input.as_bytes()),"source_hash":reference.hash,"tool_version":reference.version});
        }
        bytes += serde_json::to_vec(test).map_err(io::Error::other)?.len();
        if bytes > 12 * 1024 * 1024 {
            return Err(invalid(
                "Bộ test vượt dung lượng; giảm số lượng hoặc độ dài Output.",
            ));
        }
    }
    validate_tests(&tests, &io_mode)?;
    cancelled(cancel)?;
    artifact(artifact_file, &json!({"tests":tests}))?;
    sink.emit(
        "author_progress",
        json!({"phase":"done","completed":total,"total":total}),
    );
    Ok(
        json!({"kind":"author","status":"ok","mode":mode,"count":total,"artifact_file":artifact_file}),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn student_export_is_exactly_three_and_allowlisted() {
        let mut d = json!({"format":"magide.problem","schema_version":1,"kind":"judge","id":"sum","title":"Sum","statement_md":"Sum","languages":["python"],"limits":{"wall_ms":1000,"memory_mib":256,"output_bytes":1024},"checker":{"type":"tokens","version":1},"io":{"mode":"stdio"},"solutions":[{"language":"python","source":"print(1)"}],"tests":[],"generator":{"seed":7},"authoring":{"secret":"hidden"}});
        d["tests"]=json!((0..5).map(|i|json!({"id":format!("t{i}"),"input":"","answer":"","visibility":if i<3{"sample"}else{"private"},"provenance":{"secret":"x"}})).collect::<Vec<_>>());
        d["progress_key"] = json!("0123456789abcdef0123456789abcdef");
        let contest = export_document(d.clone(), "contest").unwrap();
        assert_eq!(contest["kind"], "judge");
        assert_eq!(contest["audience"], "contest");
        assert_eq!(contest["progress_key"], d["progress_key"]);
        assert_eq!(contest["solutions"], json!([]));
        assert_eq!(contest["tests"].as_array().unwrap().len(), 5);
        assert!(contest.get("authoring").is_none());
        assert!(contest.get("generator").is_none());
        assert!(contest["tests"][4].get("provenance").is_none());
        let student = export_document(d.clone(), "student").unwrap();
        assert_eq!(student["progress_key"], d["progress_key"]);
        assert_eq!(student["tests"].as_array().unwrap().len(), 3);
        assert_eq!(student["solutions"], json!([]));
        assert!(student.get("generator").is_none());
        assert!(student.get("authoring").is_none());
        assert!(student["tests"][0].get("provenance").is_none());
        d["tests"][0]["visibility"] = json!("private");
        assert!(export_document(d, "student").is_err());
    }
}
