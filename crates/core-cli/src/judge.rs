use crate::{
    digest::sha256,
    problem::{check, preview, Problem},
    runner::{add_cpp_include_dir, add_tool_path, supervise, tool, Policy, Workspace},
    EventSink,
};
use serde_json::{json, Value};
use std::{
    fs::{self, File},
    io::{self, Read},
    path::{Path, PathBuf},
    process::Command,
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc, Arc,
    },
    time::{SystemTime, UNIX_EPOCH},
};

fn bounded_read(path: &Path, limit: u64) -> io::Result<Vec<u8>> {
    let mut data = Vec::new();
    File::open(path)?.take(limit + 1).read_to_end(&mut data)?;
    Ok(data)
}
fn stop(summary: &mut Value, status: &str, verdict: Option<&str>, message: &str) {
    summary["status"] = json!(status);
    summary["verdict"] = json!(verdict);
    summary["message"] = json!(message);
}
pub fn run(
    params: &Value,
    sink: &EventSink,
    cancel: Arc<AtomicBool>,
    controls: mpsc::Receiver<Value>,
) -> io::Result<Value> {
    let source_hash = sha256(params["source"].as_str().unwrap_or("").as_bytes());
    let loaded = Problem::load(Path::new(params["problem_path"].as_str().unwrap_or("")));
    let problem = match loaded {
        Ok(p) => p,
        Err(e) => {
            return Ok(
                json!({"kind":"judge","status":"data_error","source_hash":source_hash,"message":e.to_string()}),
            )
        }
    };
    let d = &problem.document;
    if d["kind"] != "judge"
        || !d["languages"]
            .as_array()
            .unwrap()
            .contains(&params["language"])
        || params["package_hash"]
            .as_str()
            .is_none_or(|hash| hash != problem.hash)
    {
        return Ok(
            json!({"kind":"judge","status":"data_error","source_hash":source_hash,"package_hash":problem.hash,
                         "message":"Problem is read-only, language is not allowed, or package changed. Open it again before submitting."}),
        );
    }
    let mut summary = json!({"kind":"judge","status":"running","verdict":null,
        "problem_id":d["id"],"problem_title":d["title"],"package_hash":problem.hash,"source_hash":source_hash,
        "language":params["language"],"core_version":env!("CARGO_PKG_VERSION"),"limits":d["limits"],
        "checker":d["checker"],"io":d["io"],"memory_enforced":false,
        "submitted_at_unix_ms":SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_millis(),
        "total":d["tests"].as_array().unwrap().len(),"completed":0,"passed":0,"compile_ms":0,"tests":[]});
    sink.emit("judge_started", summary.clone());
    if let Err(error) = execute(&problem, params, sink, &cancel, &controls, &mut summary) {
        stop(&mut summary, "system_error", None, &error.to_string());
    }
    summary["not_run"] =
        json!(summary["total"].as_u64().unwrap() - summary["completed"].as_u64().unwrap());
    Ok(summary)
}
fn execute(
    problem: &Problem,
    params: &Value,
    sink: &EventSink,
    cancel: &AtomicBool,
    controls: &mpsc::Receiver<Value>,
    summary: &mut Value,
) -> io::Result<()> {
    let workspace = Workspace::new("judge")?;
    let root = &workspace.0;
    let d = &problem.document;
    let cpp = params["language"] == "cpp";
    let source = root.join(if cpp { "main.cpp" } else { "main.py" });
    let executable = root.join(if cfg!(windows) {
        "program.exe"
    } else {
        "program"
    });
    fs::write(&source, params["source"].as_str().unwrap())?;
    fs::write(root.join("stdin.txt"), "")?;
    let program = tool(
        params,
        if cpp { "cpp" } else { "python" },
        if cpp { "g++" } else { "python" },
    );
    let mut version = Command::new(&program);
    version.arg("--version").current_dir(root);
    let probe = supervise(
        version,
        root,
        "version",
        3000,
        false,
        sink,
        cancel,
        controls,
        Policy {
            limit: 64 * 1024,
            emit_output: false,
            file_output: None,
            directory_limit: None,
        },
    )?;
    if probe["status"] == "cancelled" {
        stop(summary, "cancelled", None, "Submission cancelled");
        return Ok(());
    }
    let mut version_bytes = bounded_read(&root.join("version-stdout.bin"), 4096)?;
    version_bytes.extend(bounded_read(&root.join("version-stderr.bin"), 4096)?);
    summary["toolchain"] = json!({"program":program,"version":preview(&version_bytes).trim()});
    sink.emit("phase", json!({"phase":"compile"}));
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
        add_cpp_include_dir(&mut command, params);
    } else {
        command.args([
            "-c",
            "import py_compile; py_compile.compile('main.py', doraise=True)",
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
        30_000,
        false,
        sink,
        cancel,
        controls,
        Policy {
            emit_output: false,
            ..Policy::default()
        },
    )?;
    summary["compile_ms"] = compiled["elapsed_ms"].clone();
    if compiled["status"] != "ok" {
        summary["diagnostic"] = json!(preview(&bounded_read(
            &root.join("compile-stderr.bin"),
            4096
        )?));
        match compiled["status"].as_str().unwrap_or("") {
            "compile_error" => stop(summary, "completed", Some("CE"), "Compilation failed"),
            "cancelled" => stop(summary, "cancelled", None, "Submission cancelled"),
            _ => stop(
                summary,
                "system_error",
                None,
                "Compiler exceeded time/output limits",
            ),
        }
        return Ok(());
    }
    let output_limit = d["limits"]["output_bytes"].as_u64().unwrap();
    let timeout = d["limits"]["wall_ms"].as_u64().unwrap();
    let mut first_failure = None;
    for (index, test) in d["tests"].as_array().unwrap().iter().enumerate() {
        if cancel.load(Ordering::Relaxed) {
            stop(summary, "cancelled", None, "Submission cancelled");
            return Ok(());
        }
        sink.emit(
            "test_started",
            json!({"id":test["id"],"index":index,"total":summary["total"]}),
        );
        let case = root.join(format!("test-{index:04}"));
        fs::create_dir(&case)?;
        fs::write(case.join("stdin.txt"), test["input"].as_str().unwrap())?;
        let mode = d["io"]["mode"].as_str().unwrap();
        let file_output: Option<PathBuf> = if mode != "stdio" {
            fs::write(
                case.join(d["io"]["input_file"].as_str().unwrap()),
                test["input"].as_str().unwrap(),
            )?;
            Some(case.join(d["io"]["output_file"].as_str().unwrap()))
        } else {
            None
        };
        let mut command = if cpp {
            Command::new(&executable)
        } else {
            let mut command = Command::new(&program);
            command.arg("-u").arg(&source);
            command
        };
        add_tool_path(&mut command, &program);
        command
            .current_dir(&case)
            .env("PYTHONIOENCODING", "utf-8")
            .env("PYTHONUTF8", "1");
        let result = supervise(
            command,
            &case,
            "run",
            timeout,
            false,
            sink,
            cancel,
            controls,
            Policy {
                limit: output_limit,
                emit_output: false,
                file_output: file_output.as_deref(),
                directory_limit: None,
            },
        )?;
        if result["status"] == "cancelled" {
            stop(summary, "cancelled", None, "Submission cancelled");
            return Ok(());
        }
        let stdout = case.join("run-stdout.bin");
        let selected = file_output
            .as_ref()
            .filter(|path| path.is_file())
            .unwrap_or(&stdout);
        let invalid_file = file_output
            .as_ref()
            .is_some_and(|path| path.exists() && !path.is_file());
        let missing_file = invalid_file
            || (mode == "files" && file_output.as_ref().is_some_and(|path| !path.is_file()));
        let actual = bounded_read(selected, output_limit)?;
        let verdict = match result["status"].as_str().unwrap_or("") {
            "timeout" => "TLE",
            "output_limit" => "OLE",
            "runtime_error" => "RE",
            "ok" if !missing_file
                && check(
                    &actual,
                    test["answer"].as_str().unwrap().as_bytes(),
                    d["checker"]["type"].as_str().unwrap(),
                ) =>
            {
                "AC"
            }
            "ok" => "WA",
            _ => {
                stop(
                    summary,
                    "system_error",
                    None,
                    "Unexpected supervisor status",
                );
                return Ok(());
            }
        };
        if verdict != "AC" && first_failure.is_none() {
            first_failure = Some(verdict);
        }
        let mut row = json!({"id":test["id"],"visibility":test["visibility"],"verdict":verdict,
                             "elapsed_ms":result["elapsed_ms"],"exit_code":result["exit_code"],"output_bytes":result["output_bytes"]});
        if missing_file {
            row["message"] = json!("Program did not create the required output file");
        }
        summary["tests"].as_array_mut().unwrap().push(row.clone());
        summary["completed"] = json!(index + 1);
        if verdict == "AC" {
            summary["passed"] = json!(summary["passed"].as_u64().unwrap() + 1);
        }
        if test["visibility"] == "sample" {
            row["actual_preview"] = json!(preview(&actual));
            row["actual_truncated"] = json!(actual.len() > 4096);
            let stderr = bounded_read(&case.join("run-stderr.bin"), 4096)?;
            row["stderr_preview"] = json!(preview(&stderr));
            row["stderr_truncated"] = json!(stderr.len() > 4096);
        }
        sink.emit("test_finished", row);
    }
    if cancel.load(Ordering::Relaxed) {
        stop(summary, "cancelled", None, "Submission cancelled");
    } else {
        stop(
            summary,
            "completed",
            Some(first_failure.unwrap_or("AC")),
            "Judging completed",
        );
    }
    Ok(())
}
