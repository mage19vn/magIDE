"""Publish the standalone pet, without touching MagIDE or user profiles."""
import hashlib
import argparse
import json
from pathlib import Path
import shutil
import zipfile
import sys


ROOT = Path(__file__).resolve().parents[2]


def main():
    sys.path.insert(0,str(ROOT))
    from apps.bay_mo import VERSION
    parser=argparse.ArgumentParser()
    parser.add_argument("--original-snapshot",type=Path,help="Explicit before-build snapshot when the historical Gam baseline already differs")
    parser.add_argument("--defaults",type=Path,default=ROOT/"Bầy Mo 1.4.4/config.json",help="Config used as this build's first-run defaults")
    args=parser.parse_args()
    source = ROOT / f"build/baymo-dist-v{VERSION.replace('.','')}/BayMo"
    target = ROOT / f"Bầy Mo {VERSION}"
    archive = ROOT / f"BayMo-v{VERSION}-config-v3.zip"
    assert source.is_dir() and (source / "BayMo.exe").is_file()
    if any(path.name in ("sharing-consent.dat", "preferences.ini", "chat.json", ".env") for path in source.rglob("*")):
        raise RuntimeError("Release contains a recipient profile or private local consent")
    for path in (target, archive):
        assert path.resolve().parent == ROOT.resolve()
        if path.exists():
            raise FileExistsError(f"Release already exists: {path}")
    baseline = json.loads((ROOT / "docs/bay-mo/original-baseline.json").read_text(encoding="utf-8"))
    historical_differences = [name for name, digest in baseline.items()
               if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest]
    reference=baseline
    if args.original_snapshot:
        reference=json.loads(args.original_snapshot.read_text(encoding="utf-8"))
        if set(reference)!=set(baseline):raise RuntimeError("Original snapshot must cover exactly the historical files")
    changed = [name for name, digest in reference.items()
               if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest]
    if changed:
        raise RuntimeError(f"Original files changed: {changed}")
    if not (source/"config.json").read_bytes()==args.defaults.read_bytes():
        raise RuntimeError("Packaged V3 config differs from the current release")
    if not (source/"gift.json").read_bytes()==(args.defaults.parent/"gift.json").read_bytes():
        raise RuntimeError("Packaged V3 gift differs from the current release")
    shutil.copytree(source, target)
    (target/"VONG-QUAY-CUA-MO.txt").write_text(
        f"VÒNG QUAY CỦA MO — BẦY MO {VERSION}\n\n"
        "Thoát Mo cũ, rồi mở BayMo.exe trong thư mục này.\n"
        "Chuột phải vào Mo → Vòng quay của Mo. Menu khay và dấu ··· trong chat cũng có.\n"
        "Quay số: nhập Từ số / Đến số → Quay cùng Mo. Lấy cả hai đầu, hỗ trợ số âm.\n"
        "Chọn trong nhóm: dán mỗi lựa chọn một dòng, hoặc ngăn bằng dấu phẩy/chấm phẩy → Quay cùng Mo.\n"
        "Mục trùng được gộp; mỗi mục khác nhau cùng cơ hội. Tối đa 500 mục, 160 ký tự/mục.\n"
        "Sau mỗi lượt, mục/số trúng tự loại khỏi các lượt sau. Lựa chọn cuối cùng vẫn quay được; hết thì dừng.\n"
        "Kết quả vẫn hiện để xem/sao chép. Đổi khoảng số hoặc dán nhóm mới để bắt đầu lại.\n"
        "Bấm Mo ở tâm vòng quay hoặc Ctrl+Enter cũng quay được.\n"
        "Âm thanh bật/tắt ngay góc trên, được nhớ cho lần sau.\n"
        "Danh sách/khoảng số nhớ trong phiên Mo; không lưu vào gói gửi đi.\n"
        "Chuyển động nhẹ hơn trong Cài đặt cũng áp dụng cho vòng quay.\n"
        "Quay thêm hoặc Sao chép kết quả ngay trong khung.\n",
        encoding="utf-8-sig")
    files = sorted(path for path in target.rglob("*") if path.is_file())
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in files:
            bundle.write(path, path.relative_to(ROOT))
    with zipfile.ZipFile(archive) as bundle:
        broken = bundle.testzip()
        if broken:
            raise RuntimeError(f"ZIP verification failed: {broken}")
    with archive.open("rb") as archive_file:
        archive_digest = hashlib.file_digest(archive_file, "sha256").hexdigest()
    report = {
        "folder": str(target), "archive": str(archive), "files": len(files),
        "folder_bytes": sum(path.stat().st_size for path in files),
        "archive_bytes": archive.stat().st_size,
        "archive_sha256": archive_digest,
        "version":VERSION,"config_v3_bytes_preserved":True,"gift_v3_bytes_preserved":True,
        "defaults_source":str(args.defaults),
        "original_files_unchanged": len(reference), "zip_integrity": "ok",
        "original_reference":str(args.original_snapshot) if args.original_snapshot else "historical baseline",
        "preexisting_historical_baseline_differences":historical_differences,
    }
    (ROOT / f"build/baymo-release-v{VERSION.replace('.','')}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
