mod author;
mod decimal;
mod digest;
mod expression;
mod generator;
mod judge;
mod mgj;
mod problem;
mod process_tree;
mod runner;
mod structured;
mod sample;
use serde_json::{json, Value};
use std::{
    io::{self, BufRead, Read, Write},
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc, Mutex,
    },
};
const MAX_FRAME: usize = 16 * 1024 * 1024;

#[derive(Clone)]
pub struct EventSink {
    id: Value,
    seq: Arc<AtomicU64>,
    output: Arc<Mutex<io::Stdout>>,
}
impl EventSink {
    pub fn emit(&self, event: &str, result: Value) {
        let mut output = self.output.lock().unwrap();
        let value = json!({"protocol_version":1,"request_id":self.id,"seq":self.seq.fetch_add(1, Ordering::Relaxed)+1,"event":event,"result":result});
        let _ = serde_json::to_writer(&mut *output, &value);
        let _ = output.write_all(b"\n");
        let _ = output.flush();
    }
    fn fail(&self, message: &str) {
        self.emit("failed", json!({"message":message}));
    }
}
fn valid(request: &Value) -> bool {
    request["request_id"]
        .as_str()
        .is_some_and(|s| !s.is_empty() && s.len() <= 128)
        && request["protocol_version"].as_u64() == Some(1)
}
fn serve(mut input: impl BufRead) -> io::Result<()> {
    let output = Arc::new(Mutex::new(io::stdout()));
    let mut job: Option<(Value, runner::Job)> = None;
    loop {
        let mut line = Vec::new();
        let size = Read::take(&mut input, (MAX_FRAME + 1) as u64).read_until(b'\n', &mut line)?;
        if size == 0 || size > MAX_FRAME {
            break;
        }
        let request: Value = serde_json::from_slice(&line).unwrap_or(Value::Null);
        let sink = EventSink {
            id: request["request_id"].clone(),
            seq: Arc::new(AtomicU64::new(0)),
            output: output.clone(),
        };
        if !valid(&request) {
            sink.fail("Invalid request_id, JSON or protocol version");
            continue;
        }
        if job
            .as_ref()
            .is_some_and(|(_, j)| j.done.load(Ordering::Acquire) || j.thread.is_finished())
        {
            if let Some((_, j)) = job.take() {
                let _ = j.thread.join();
            }
        }
        match request["method"].as_str().unwrap_or("") {
            "hello" => sink.emit("hello", json!({"name":"magide-core","version":env!("CARGO_PKG_VERSION"),"capabilities":["ping","run","cancel","debug","problem_load","problem_inspect","mgj_v1","mgj_v2","judge","author","author_structured","input_rules","input_sample","author_blockly","input_validator","shutdown"]})),
            "input_sample" => match sample::generate(&request["params"]) {
                Ok(result) => sink.emit("finished", result),
                Err(error) => sink.fail(&error.to_string()),
            },
            "ping" => sink.emit("finished", json!({"pong":true})),
            "run" => {
                if job.is_some() { sink.fail("A job is already running"); continue; }
                match runner::start(request["params"].clone(), sink.clone()) {
                    Ok(worker) => { job = Some((request["request_id"].clone(), worker)); }
                    Err(error) => sink.fail(&error.to_string()),
                }
            }
            "problem_load" | "problem_inspect" => {
                if job.is_some() { sink.fail("Finish the current job before opening a problem"); continue; }
                let path = request["params"]["path"].as_str().unwrap_or("");
                let inspected = request["method"] == "problem_inspect";
                let loaded = if inspected { problem::Problem::inspect(std::path::Path::new(path)) }
                             else { problem::Problem::load(std::path::Path::new(path)) };
                match loaded {
                    Ok(problem) => {
                        let view = if request["method"] == "problem_inspect" {
                            problem.summary()
                        } else {
                            problem.view()
                        };
                        if serde_json::to_vec(&view)?.len() > MAX_FRAME - 1024 { sink.fail("Problem preview exceeds IPC limit"); }
                        else { sink.emit("finished", json!({"problem":view})); }
                    },
                    Err(error) => sink.fail(&error.to_string()),
                }
            }
            "judge" => {
                if job.is_some() { sink.fail("A job is already running"); continue; }
                match runner::start_judge(request["params"].clone(), sink.clone()) {
                    Ok(worker) => { job = Some((request["request_id"].clone(), worker)); }
                    Err(error) => sink.fail(&error.to_string()),
                }
            }
            "author" => {
                if job.is_some() { sink.fail("A job is already running"); continue; }
                match runner::start_author(request["params"].clone(), sink.clone()) {
                    Ok(worker) => job = Some((request["request_id"].clone(), worker)),
                    Err(error) => sink.fail(&error.to_string()),
                }
            }
            "cancel" | "debug_command" => {
                if let Some((id, worker)) = &job {
                    if request["params"]["job_id"] != *id { sink.fail("Job ID does not match active job"); continue; }
                    if request["method"] == "cancel" { worker.cancel.store(true, Ordering::Relaxed); }
                    else { let _ = worker.commands.send(request["params"]["command"].clone()); }
                    sink.emit("finished", json!({"accepted":true}));
                } else { sink.fail("No active job"); }
            }
            "shutdown" => { sink.emit("finished", json!({"shutdown":true})); break; }
            _ => sink.fail("Unknown method"),
        }
    }
    if let Some((_, worker)) = job {
        worker.cancel.store(true, Ordering::Relaxed);
        let _ = worker.thread.join();
    }
    Ok(())
}
fn main() {
    if let Some(mode) = std::env::args().nth(1) {
        if mode == "--problem-validate" {
            let result = (|| -> io::Result<()> {
                let mut data = Vec::new();
                io::stdin()
                    .take((mgj::MAX_JSON + 1) as u64)
                    .read_to_end(&mut data)?;
                if data.len() > mgj::MAX_JSON {
                    return Err(io::Error::new(
                        io::ErrorKind::InvalidData,
                        "Problem exceeds 16 MiB",
                    ));
                }
                let document = serde_json::from_slice(&data)
                    .map_err(|error| io::Error::new(io::ErrorKind::InvalidData, error))?;
                problem::Problem::validate(document)?;
                Ok(())
            })();
            if let Err(error) = result {
                eprintln!("Problem: {error}");
                std::process::exit(1);
            }
            return;
        }
        if mode == "--mgj-encode" || mode == "--mgj-decode" {
            let result = (|| -> io::Result<()> {
                let limit = if mode == "--mgj-encode" {
                    mgj::MAX_JSON
                } else {
                    mgj::MAX_ENCODED
                };
                let mut data = Vec::new();
                io::stdin()
                    .take((limit + 1) as u64)
                    .read_to_end(&mut data)?;
                let output = if mode == "--mgj-encode" {
                    mgj::encode(&data)?
                } else {
                    mgj::decode(&data)?
                };
                io::stdout().write_all(&output)
            })();
            if let Err(error) = result {
                eprintln!("MGJ: {error}");
                std::process::exit(1);
            }
            return;
        }
    }
    if let Err(error) = serve(io::stdin().lock()) {
        eprintln!("core: {error}");
        std::process::exit(1);
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn invalid_protocol_is_rejected() {
        assert!(!valid(&json!({"protocol_version":2,"request_id":"a"})));
        assert!(!valid(&json!({"protocol_version":1,"request_id":""})));
        assert!(valid(&json!({"protocol_version":1,"request_id":"a"})));
    }
}
