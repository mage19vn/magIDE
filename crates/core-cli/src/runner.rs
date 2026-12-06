use crate::{process_tree::Tree, EventSink};
use serde_json::{json, Value};
use std::{
    fs::{self, File},
    io::{self, Read, Write},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
const OUTPUT_LIMIT: u64 = 8 * 1024 * 1024;
const PREVIEW_LIMIT: u64 = 256 * 1024;
pub struct Job {
    pub cancel: Arc<AtomicBool>,
    pub done: Arc<AtomicBool>,
    pub commands: mpsc::Sender<Value>,
    pub thread: thread::JoinHandle<()>,
}
pub(crate) struct Workspace(pub PathBuf);
impl Workspace {
    pub(crate) fn new(prefix: &str) -> io::Result<Self> {
        let stamp = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let workspace = Self(
            std::env::temp_dir().join(format!("magide-{prefix}-{}-{stamp}", std::process::id())),
        );
        fs::create_dir(&workspace.0)?;
        Ok(workspace)
    }
}
impl Drop for Workspace {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
pub fn start(params: Value, sink: EventSink) -> io::Result<Job> {
    start_mode(params, sink, "run")
}
pub fn start_judge(params: Value, sink: EventSink) -> io::Result<Job> {
    start_mode(params, sink, "judge")
}
pub fn start_author(params: Value, sink: EventSink) -> io::Result<Job> {
    start_mode(params, sink, "author")
}
fn start_mode(params: Value, sink: EventSink, mode: &'static str) -> io::Result<Job> {
    if mode != "author" {
        if !["cpp", "python"].contains(&params["language"].as_str().unwrap_or("")) {
            return Err(io::Error::other("Choose cpp or python"));
        }
        for (name, limit) in [("source", 5 * 1024 * 1024), ("input", 1024 * 1024)] {
            if mode == "judge" && name == "input" {
                continue;
            }
            if params[name].as_str().is_none_or(|s| s.len() > limit) {
                return Err(io::Error::other(format!(
                    "Invalid {name} or size limit exceeded"
                )));
            }
        }
    }
    let cancel = Arc::new(AtomicBool::new(false));
    let worker_cancel = cancel.clone();
    let done = Arc::new(AtomicBool::new(false));
    let worker_done = done.clone();
    let (sender, receiver) = mpsc::channel();
    let thread = thread::spawn(move || {
        let started = Instant::now();
        let result = if mode == "author" {
            crate::author::run(&params, &sink, worker_cancel, receiver)
        } else if mode == "judge" {
            crate::judge::run(&params, &sink, worker_cancel, receiver)
        } else {
            run(&params, &sink, worker_cancel, receiver)
        };
        worker_done.store(true, Ordering::Release);
        match result {
            Ok(mut result) => { result["total_ms"] = json!(started.elapsed().as_millis()); sink.emit("finished", result); }
            Err(error) => sink.emit("finished", json!({"status":"system_error", "message":error.to_string(), "total_ms":started.elapsed().as_millis()})),
        }
    });
    Ok(Job {
        cancel,
        done,
        commands: sender,
        thread,
    })
}
pub(crate) fn tool(params: &Value, name: &str, fallback: &str) -> String {
    params["tools"][name]
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(fallback)
        .to_string()
}
/// MinGW tools and compiled programs need the compiler's runtime DLLs on PATH.
pub(crate) fn add_tool_path(command: &mut Command, program: &str) {
    if let Some(parent) = Path::new(program).parent().filter(|p| p.is_absolute()) {
        let inherited = command.get_envs()
            .find(|(key, _)| key.to_string_lossy().eq_ignore_ascii_case("PATH"))
            .and_then(|(_, value)| value.map(|v| v.to_os_string()))
            .unwrap_or_else(|| std::env::var_os("PATH").unwrap_or_default());
        let paths = std::iter::once(parent.to_path_buf()).chain(std::env::split_paths(&inherited));
        if let Ok(path) = std::env::join_paths(paths) {
            command.env("PATH", path);
        }
    }
}
/// Keep compiling the editor snapshot, while resolving headers beside its original file.
pub(crate) fn add_cpp_include_dir(command: &mut Command, params: &Value) {
    if let Some(directory) = params["source_dir"].as_str().filter(|s| !s.is_empty()) {
        command.arg("-I").arg(directory);
    }
}
fn run(
    params: &Value,
    sink: &EventSink,
    cancel: Arc<AtomicBool>,
    controls: mpsc::Receiver<Value>,
) -> io::Result<Value> {
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let workspace =
        Workspace(std::env::temp_dir().join(format!("magide-{}-{stamp}", std::process::id())));
    fs::create_dir(&workspace.0)?;
    let root = &workspace.0;
    let cpp = params["language"] == "cpp";
    let debug = params["debug"] == true;
    let mut compile_ms = 0;
    let source = root.join(if cpp { "main.cpp" } else { "main.py" });
    let executable = root.join(if cfg!(windows) {
        "program.exe"
    } else {
        "program"
    });
    fs::write(&source, params["source"].as_str().unwrap())?;
    fs::write(root.join("stdin.txt"), params["input"].as_str().unwrap())?;
    if cpp {
        sink.emit("phase", json!({"phase":"compile"}));
        let mut command = Command::new(tool(params, "cpp", "g++"));
        command.args([
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-fdiagnostics-color=never",
        ]);
        if debug {
            command.args(["-g", "-O0"]);
        } else {
            command.arg("-O2");
        }
        add_cpp_include_dir(&mut command, params);
        // Relative names also work with MinGW builds that cannot decode Unicode argv paths.
        command
            .arg("main.cpp")
            .arg("-o")
            .arg(executable.file_name().unwrap())
            .current_dir(root);
        let compiled = supervise(
            command,
            root,
            "compile",
            30_000,
            false,
            sink,
            &cancel,
            &controls,
            Policy::default(),
        )?;
        compile_ms = compiled["elapsed_ms"].as_u64().unwrap_or(0);
        if compiled["status"] != "ok" {
            let mut result = compiled;
            store_output(&mut result, root, params, stamp)?;
            return Ok(result);
        }
    }
    if cancel.load(Ordering::Relaxed) {
        return Ok(json!({"status":"cancelled"}));
    }
    sink.emit("phase", json!({"phase":if debug {"debug"} else {"run"}}));
    let mut command;
    if debug {
        let helper = params["debug_helper"]
            .as_str()
            .ok_or_else(|| io::Error::other("Missing debug helper"))?;
        if !Path::new(helper).is_file() {
            return Err(io::Error::other("Debug helper does not exist"));
        }
        let config = root.join("debug-config.json");
        fs::write(
            &config,
            serde_json::to_vec(
                &json!({"language":params["language"], "source":source, "executable":executable, "root":root, "breakpoints":params["breakpoints"], "gdb":tool(params,"gdb","gdb")}),
            )?,
        )?;
        command = Command::new(tool(params, "python", "python"));
        command.arg("-u").arg(helper).arg(config);
    } else if cpp {
        command = Command::new(&executable);
    } else {
        command = Command::new(tool(params, "python", "python"));
        command.arg("-u").arg(&source);
    }
    if cpp {
        add_tool_path(&mut command, &tool(params, "cpp", "g++"));
    }
    command
        .current_dir(root)
        .env("PYTHONIOENCODING", "utf-8")
        .env("PYTHONUTF8", "1");
    let timeout = if debug {
        30 * 60 * 1000
    } else {
        params["wall_ms"]
            .as_u64()
            .unwrap_or(3000)
            .clamp(100, 60_000)
    };
    let mut result = supervise(
        command,
        root,
        "run",
        timeout,
        debug,
        sink,
        &cancel,
        &controls,
        Policy::default(),
    )?;
    result["compile_ms"] = json!(compile_ms);
    store_output(&mut result, root, params, stamp)?;
    Ok(result)
}
fn store_output(result: &mut Value, root: &Path, params: &Value, stamp: u128) -> io::Result<()> {
    let phase = result["phase"].as_str().unwrap_or("run");
    let stdout = root.join(format!("{phase}-stdout.bin"));
    let stderr = root.join(format!("{phase}-stderr.bin"));
    let size = stdout.metadata()?.len() + stderr.metadata()?.len();
    result["preview_truncated"] = json!(size > PREVIEW_LIMIT);
    if let Some(folder) = params["result_dir"].as_str() {
        let folder = Path::new(folder);
        fs::create_dir_all(folder)?;
        let mut remaining = OUTPUT_LIMIT;
        for (file, key) in [(&stdout, "output_file"), (&stderr, "error_file")] {
            let destination = folder.join(format!("{stamp}-{key}.bin"));
            let mut output = File::create(&destination)?;
            let count = io::copy(&mut File::open(file)?.take(remaining), &mut output)?;
            remaining -= count;
            result[key] = json!(destination);
        }
        result["raw_truncated"] = json!(size > OUTPUT_LIMIT);
    }
    Ok(())
}
pub(crate) struct Policy<'a> {
    pub limit: u64,
    pub emit_output: bool,
    pub file_output: Option<&'a Path>,
    pub directory_limit: Option<u64>,
}
impl Default for Policy<'_> {
    fn default() -> Self {
        Self {
            limit: OUTPUT_LIMIT,
            emit_output: true,
            file_output: None,
            directory_limit: None,
        }
    }
}
fn directory_size(root: &Path) -> io::Result<u64> {
    let mut pending = vec![root.to_path_buf()];
    let mut size = 0u64;
    let mut entries = 0usize;
    while let Some(dir) = pending.pop() {
        for entry in fs::read_dir(dir)? {
            entries += 1;
            if entries > 2000 {
                return Ok(u64::MAX);
            }
            let entry = entry?;
            let metadata = fs::symlink_metadata(entry.path())?;
            if metadata.file_type().is_symlink() {
                return Ok(u64::MAX);
            }
            if metadata.is_dir() {
                pending.push(entry.path());
            } else {
                size = size.saturating_add(metadata.len());
            }
        }
    }
    Ok(size)
}
fn captured_size(stdout: &Path, stderr: &Path, extra: Option<&Path>) -> io::Result<u64> {
    let mut size = stdout.metadata()?.len() + stderr.metadata()?.len();
    if let Some(path) = extra {
        match path.metadata() {
            Ok(meta) => size = size.saturating_add(meta.len()),
            Err(e) if e.kind() == io::ErrorKind::NotFound => (),
            Err(e) => return Err(e),
        }
    }
    Ok(size)
}
pub(crate) fn supervise(
    mut command: Command,
    root: &Path,
    phase: &str,
    timeout: u64,
    debug: bool,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
    policy: Policy<'_>,
) -> io::Result<Value> {
    let stdout = root.join(format!("{phase}-stdout.bin"));
    let stderr = root.join(format!("{phase}-stderr.bin"));
    // Regular files avoid pipe deadlocks and retain the original output bytes.
    // ponytail: disk output can overshoot by one polling interval; use backpressured
    // pipes if a future judge requires a strict disk-byte ceiling.
    let protocol = root.join("debug.jsonl");
    for path in [&stdout, &stderr] {
        File::create(path)?;
    }
    command.stdin(if debug {
        Stdio::piped()
    } else {
        File::open(root.join("stdin.txt"))?.into()
    });
    command.stdout(File::create(if debug { &protocol } else { &stdout })?);
    command.stderr(File::create(&stderr)?);
    let program = command.get_program().to_string_lossy().into_owned();
    add_tool_path(&mut command, &program);
    let (mut child, tree) = Tree::spawn(&mut command).map_err(|error| {
        let hint = if error.kind() == io::ErrorKind::NotFound {
            " Không tìm thấy chương trình. Mở Chạy → Cấu hình công cụ để chọn công cụ đã cài (C++17 cần g++.exe của MinGW-w64)."
        } else { "" };
        io::Error::new(error.kind(), format!("Không khởi động được '{program}' (bước {phase}): {error}.{hint}"))
    })?;
    let mut out = File::open(&stdout)?;
    let mut err = File::open(&stderr)?;
    let mut events = if debug {
        Some(File::open(&protocol)?)
    } else {
        None
    };
    let mut event_buffer = Vec::new();
    let start = Instant::now();
    let mut bytes = 0;
    let mut status = None;
    let code;
    loop {
        if cancel.load(Ordering::Relaxed) {
            status.get_or_insert("cancelled");
        }
        if start.elapsed().as_millis() >= timeout as u128 {
            status.get_or_insert("timeout");
        }
        if captured_size(&stdout, &stderr, policy.file_output)? > policy.limit {
            status.get_or_insert("output_limit");
        }
        if let Some(limit) = policy.directory_limit {
            if directory_size(root)? > limit {
                status.get_or_insert("output_limit");
            }
        }
        if status.is_some() {
            tree.kill();
            let exit = child.wait()?;
            code = exit.code();
            break;
        }
        if debug {
            for control in controls.try_iter() {
                if let Some(input) = child.stdin.as_mut() {
                    serde_json::to_writer(&mut *input, &control)?;
                    input.write_all(b"\n")?;
                    input.flush()?;
                }
            }
            if let Some(reader) = events.as_mut() {
                read_debug_events(reader, &mut event_buffer, sink)?;
            }
        }
        if policy.emit_output {
            drain(&mut out, "stdout", phase, sink, &mut bytes)?;
            drain(&mut err, "stderr", phase, sink, &mut bytes)?;
        }
        if let Some(exit) = child.try_wait()? {
            code = exit.code();
            tree.kill();
            break;
        }
        thread::sleep(Duration::from_millis(10));
    }
    tree.kill();
    if let Some(reader) = events.as_mut() {
        while read_debug_events(reader, &mut event_buffer, sink)? {}
    }
    // Drain all remaining bounded data after exit, including fast programs with large output.
    while policy.emit_output {
        let before = bytes;
        drain(&mut out, "stdout", phase, sink, &mut bytes)?;
        drain(&mut err, "stderr", phase, sink, &mut bytes)?;
        if bytes == before || bytes >= OUTPUT_LIMIT {
            break;
        }
    }
    let output_bytes = captured_size(&stdout, &stderr, policy.file_output)?;
    if let Some(limit) = policy.directory_limit {
        if directory_size(root)? > limit {
            status.get_or_insert("output_limit");
        }
    }
    if output_bytes > policy.limit {
        status.get_or_insert("output_limit");
    }
    let status = status.unwrap_or(if code == Some(0) {
        "ok"
    } else if phase == "compile" {
        "compile_error"
    } else {
        "runtime_error"
    });
    Ok(
        json!({"status":status,"exit_code":code,"phase":phase,"elapsed_ms":start.elapsed().as_millis(),"output_bytes":output_bytes}),
    )
}
fn read_debug_events(file: &mut File, buffer: &mut Vec<u8>, sink: &EventSink) -> io::Result<bool> {
    let mut chunk = [0; 65536];
    let count = file.read(&mut chunk)?;
    buffer.extend_from_slice(&chunk[..count]);
    if buffer.len() > 1024 * 1024 {
        return Err(io::Error::other("Debugger event exceeds 1 MiB"));
    }
    while let Some(end) = buffer.iter().position(|b| *b == b'\n') {
        let line: Vec<_> = buffer.drain(..=end).collect();
        let value = serde_json::from_slice::<Value>(&line).map_err(io::Error::other)?;
        sink.emit("debug", value);
    }
    Ok(count > 0)
}
fn drain(
    file: &mut File,
    stream: &str,
    phase: &str,
    sink: &EventSink,
    total: &mut u64,
) -> io::Result<()> {
    let mut chunk = [0; 4096];
    // Bounded work per poll keeps cancellation responsive during output floods.
    for _ in 0..16 {
        let count = file.read(&mut chunk)?;
        if count == 0 {
            break;
        }
        let keep = count.min(PREVIEW_LIMIT.saturating_sub(*total) as usize);
        if keep > 0 {
            sink.emit(
                "output",
                json!({"stream":stream,"phase":phase,"bytes":&chunk[..keep]}),
            );
        }
        *total += count as u64;
        if *total >= OUTPUT_LIMIT {
            break;
        }
    }
    Ok(())
}
