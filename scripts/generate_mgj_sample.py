"""Generate, export, reload and judge DZERO27 through the real author/core pipeline."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.test_m1 import Peer
from scripts.generate_sample_problem import build_problem, independent_answer, PYTHON_SOLUTION
from apps.desktop.author_model import preset_fields
from apps.desktop.package_io import unpack


def generate(output, core):
    output.mkdir(parents=True, exist_ok=True)
    tools = {"cpp": shutil.which("g++") or "g++", "python": sys.executable}
    peer = Peer([str(core)])
    with tempfile.TemporaryDirectory(prefix="mgj-sample-") as temporary:
        serial = 0
        def request(method, params):
            identifier = peer.request(method, params)
            event, _ = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") in ("finished", "failed"), seconds=180)
            assert event["event"] == "finished", event
            return event["result"]
        def author(**params):
            nonlocal serial
            serial += 1
            artifact = Path(temporary) / f"artifact-{serial}.bin"
            result = request("author", dict(tools=tools, artifact_file=str(artifact), **params))
            assert result["status"] == "ok", result
            return artifact.read_bytes()
        try:
            document = build_problem()
            document["source"]["url"] = "https://oj.uniedu.vn/problem/dzero27"
            config = dict(seed=2027, fields=preset_fields("scalar"), groups=[dict(id="min",pattern="min",count=1), dict(id="max",pattern="max",count=1), dict(id="random",pattern="random",count=18)])
            generated = json.loads(author(mode="nocode", config=config, reference=dict(language="python",source=PYTHON_SOLUTION), io=document["io"]))["tests"]
            for test in generated:
                assert int(test["answer"]) == independent_answer(int(test["input"]))
                test["id"] = "mgj-" + test["id"]
                test["visibility"] = "private"
            document["tests"].extend(generated)
            document["generator"]["mgj_nocode_tests"] = len(generated)
            report = dict(codec="mgj-v2", source_url=document["source"]["url"], statement_source="existing project DZERO27 package transcribed from SampleDe.png; live OJ body unavailable", generated_tests=len(generated), total_tests=len(document["tests"]), exports={}, judge={})
            for audience in ("student", "teacher"):
                destination = output / f"DZERO27-{audience}.mgj"
                previous = destination.read_bytes() if destination.exists() else None
                data = author(mode="export", audience=audience, document=document, destination=str(destination))
                assert data.startswith(b"MGJ2|") and data.count(b"\n") == 2
                assert data.split(b"\n")[0].endswith(b" ") and data.split(b"\n")[1].endswith(b"\t")
                decoded = json.loads(unpack(data, core, required=True))
                if audience == "student":
                    assert decoded["solutions"] == [] and len(decoded["tests"]) == 3
                    assert all(t["visibility"] == "sample" for t in decoded["tests"])
                    assert not any(k in decoded for k in ("authoring", "generator"))
                else:
                    assert decoded == document
                destination.write_bytes(data)
                view = request("problem_load", dict(path=str(destination)))["problem"]
                assert view["id"] == "DZERO27"
                report["exports"][audience] = dict(file=str(destination), bytes=len(data), tests=len(decoded["tests"]), kind=view["kind"])
                if previous is not None and previous.startswith(b"MGJ1\n"):
                    assert unpack(previous,core,required=True) == unpack(data,core,required=True)
                    report["exports"][audience].update(previous_bytes=len(previous), saved_bytes=len(previous)-len(data), saved_percent=round((1-len(data)/len(previous))*100,2))
                if audience == "teacher":
                    for solution in document["solutions"]:
                        result = request("judge", dict(problem_path=str(destination),package_hash=view["package_hash"],language=solution["language"],source=solution["source"],tools=tools))
                        assert result["verdict"] == "AC" and result["passed"] == len(document["tests"]), result
                        report["judge"][solution["language"]] = dict(verdict=result["verdict"],passed=result["passed"],total=result["total"])
            report_path = ROOT / "build/mgj-dzero27-report.json"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
            print(json.dumps(report,ensure_ascii=True,indent=2),flush=True)
            return report
        finally:
            peer.close()
            for stream in (peer.process.stdin,peer.process.stdout,peer.process.stderr):
                stream.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=ROOT/"examples/problems")
    parser.add_argument("--core",type=Path,default=ROOT/"target/debug/magide-core.exe")
    args=parser.parse_args()
    generate(args.output.resolve(),args.core.resolve())
