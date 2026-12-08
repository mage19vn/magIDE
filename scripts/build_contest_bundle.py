"""Prepare one local contest folder for the next application release."""
import argparse
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.test_m1 import Peer
from apps.desktop.package_io import MAX_MGJ, unpack


def build_contest(identifier,title,sources,output,core,description=""):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",identifier) or not title.strip():
        raise ValueError("Contest cần mã 1–64 chữ/số/_/- và tên không rỗng.")
    if not 1<=len(sources)<=500:
        raise ValueError("Chọn 1..500 gói đề giáo viên.")
    output=Path(output).resolve()
    output.mkdir(parents=True,exist_ok=True)
    destination=output/identifier
    if destination.exists():
        raise ValueError(f"Thư mục đã tồn tại: {destination}. Chọn mã contest mới để giữ bản cũ.")
    peer=Peer([str(core)])
    try:
        with tempfile.TemporaryDirectory(prefix=".contest-build-",dir=output) as temporary:
            staging=Path(temporary)
            entries=[]
            seen=set()
            for index,source in enumerate(sources):
                source=Path(source)
                with source.open("rb") as file:
                    data=file.read(MAX_MGJ+1)
                document=json.loads(unpack(data,core,required=source.suffix.lower()==".mgj"))
                artifact=staging/f"artifact-{index}.bin"
                request=peer.request("author",dict(mode="export",audience="contest",document=document,package_encoding="mgj-v2",artifact_file=str(artifact)))
                event,_=peer.until(lambda e:e.get("request_id")==request and e.get("event")in("finished","failed"),seconds=60)
                result=event["result"]
                if event["event"]!="finished" or result.get("status")!="ok":
                    raise ValueError(result.get("message","Không xuất được đề luyện tập"))
                problem_id=document["id"]
                if problem_id.casefold() in seen:
                    raise ValueError(f"Trùng mã đề: {problem_id}")
                seen.add(problem_id.casefold())
                filename=problem_id+".mgj"
                artifact.rename(staging/filename)
                entry=dict(id=problem_id,title=document["title"],file=filename)
                if "difficulty_stars" in document:
                    entry["difficulty_stars"]=document["difficulty_stars"]
                entries.append(entry)
            manifest=dict(format="magide.contest",schema_version=1,id=identifier,title=title,description=description,problems=entries)
            (staging/"contest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            # Both directory move targets must be direct children of the chosen output root.
            if staging.resolve().parent!=output or destination.resolve().parent!=output:
                raise ValueError("Contest destination is outside the selected output directory")
            staging.rename(destination)
        return destination
    finally:
        peer.close()
        for stream in(peer.process.stdin,peer.process.stdout,peer.process.stderr):stream.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id",required=True)
    parser.add_argument("--title",required=True)
    parser.add_argument("--description",default="")
    parser.add_argument("--problem",type=Path,action="append",required=True)
    parser.add_argument("--output",type=Path,default=ROOT/"examples/contests")
    parser.add_argument("--core",type=Path,default=ROOT/"target/debug/magide-core.exe")
    args=parser.parse_args()
    try:
        destination=build_contest(args.id,args.title,args.problem,args.output,args.core.resolve(),args.description)
        print(f"Prepared local contest: {destination}")
    except(ValueError,OSError) as error:
        parser.exit(1,f"{error}\n")
