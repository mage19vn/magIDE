"""Input recipes and coverage plans shared by the compact generator and its tests."""
from copy import deepcopy
import re

from .author_model import normalize_integer_bound, integer_bound_json, compact_bound
from .author_dialogs import PATTERNS
from .math_input import bounded_math, parse_math


def data_bound(value):
    text = str(value).strip()
    if re.fullmatch(r"[+-]?[0-9]+", text): return integer_bound_json(normalize_integer_bound(text))
    cleaned, _, names = parse_math(text)
    if names:
        if len(cleaned)>256: raise ValueError("Biểu thức phụ thuộc biến tối đa 256 ký tự.")
        return cleaned
    return integer_bound_json(normalize_integer_bound(cleaned))

RECIPES = [
    ("array", "Dãy số", "n và n phần tử"),
    ("scalar", "Số nguyên / BigNum", "Một số nguyên có dấu"),
    ("string", "Chuỗi", "n và chuỗi n ký tự"),
    ("matrix", "Ma trận", "r c và r hàng dữ liệu"),
    ("permutation", "Hoán vị", "n và một hoán vị"),
    ("tree", "Cây", "n và n−1 cạnh"),
    ("graph", "Đồ thị", "n m và m cạnh đơn"),
    ("dag", "Đồ thị có hướng không chu trình", "n m và các cạnh DAG"),
    ("intervals", "Danh sách đoạn", "n q và q dòng l r, l ≤ r"),
    ("queries", "Dãy kèm truy vấn", "Cập nhật điểm và hỏi đoạn"),
    ("tree_queries", "Cây kèm truy vấn đường đi", "Cây và các cặp u v"),
    ("custom", "Cấu trúc đã chỉnh", "Ghép trường, bảng dòng và khối lặp"),
]
STRUCTURE_PATTERNS = [
    ("edge","Phủ biên mở rộng","Cực trị, sát biên, tổ hợp min/max, cấu trúc đặc biệt và kiểm tra trùng."),
    ("tree_path", "Cây đường đi", "Dồn độ sâu vào một đường đi."),
    ("tree_star", "Cây hình sao", "Một đỉnh nối mọi đỉnh còn lại."),
    ("tree_balanced", "Cây nhị phân cân bằng", "Hạn chế độ sâu của cây."),
    ("graph_sparse", "Ít cạnh", "Chọn m nhỏ nhất trong cận phụ thuộc."),
    ("graph_dense", "Nhiều cạnh", "Chọn m lớn nhất còn hợp lệ."),
    ("queries_single", "Đoạn một phần tử", "Mỗi truy vấn l r có l = r."),
    ("queries_full", "Đoạn toàn miền", "Chọn l nhỏ nhất, r lớn nhất cho mỗi truy vấn đoạn."),
]
PATTERN_INFO = {key: (label, hint) for key, label, hint in PATTERNS + STRUCTURE_PATTERNS}
PATTERN_INFO["exhaustive"]=("Liệt kê toàn miền","Tổ hợp các biến số nguyên độc lập")


def defaults():
    return dict(n_min=1, n_max=1000, r_min=1, r_max=20, c_min=1, c_max=20,
                q_min=1, q_max=1000, value_min="-100", value_max="100", alphabet="abcdefghijklmnopqrstuvwxyz",
                unique=False, order="any", start=1, weighted=False, connected=True,
                directed=False, edges_max=300, repeat=False, t_min=1, t_max=10, sum_n=10000, sum_q=10000)


def bounded_int(value, minimum=0, maximum=100000):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"Kích thước cần nằm trong {minimum}..{maximum}.")
    return bounded_math(str(value), minimum, maximum)


def scalar(name, lower, upper, join=False, size=False):
    value = dict(name=name, type="int", min=lower, max=upper)
    if join:
        value["join_previous"] = True
    if size:
        value["role"] = "size"
    return value


def recipe_fields(kind, options):
    p = dict(defaults(), **options)
    for low, high in (("n_min", "n_max"), ("r_min", "r_max"), ("c_min", "c_max"), ("q_min", "q_max"), ("t_min", "t_max")):
        p[low] = bounded_int(p[low]); p[high] = bounded_int(p[high])
        if p[low] > p[high]:
            raise ValueError("Kích thước nhỏ nhất phải ≤ kích thước lớn nhất.")
    lower = data_bound(p["value_min"])
    upper = data_bound(p["value_max"])
    from .author_model import compare_integer_bounds
    if re.fullmatch(r"[+-]?[0-9]+",str(lower)) and re.fullmatch(r"[+-]?[0-9]+",str(upper)) and compare_integer_bounds(str(lower),str(upper)) > 0:
        raise ValueError("Cận dưới dữ liệu phải ≤ cận trên.")
    n = scalar("n", p["n_min"], p["n_max"], size=True)
    q = scalar("q", p["q_min"], p["q_max"], join=True, size=True)
    a = dict(name="a", type="array", length="n", min=lower, max=upper, unique=p["unique"], order=p["order"])
    if kind=="array" and p["unique"] and isinstance(lower,int) and isinstance(upper,int) and upper-lower+1<p["n_max"]:
        raise ValueError(f"Không trùng: cần ít nhất {p['n_max']} giá trị, nhưng miền hiện chỉ có {upper-lower+1}. Mở rộng miền hoặc giảm n.")
    weight = dict(min=lower, max=upper)
    for key in ("sum_n", "sum_q"):
        p[key] = bounded_int(p[key], maximum=1000000)
    if kind == "scalar":
        fields = [scalar("x", lower, upper)]
    elif kind == "array":
        fields = [n, a]
    elif kind == "string":
        if not p["alphabet"] or len(p["alphabet"]) > 256 or any(ord(c) < 32 for c in p["alphabet"]):
            raise ValueError("Chuỗi cần 1..256 ký tự, không xuống dòng.")
        fields = [n, dict(name="s", type="string", length="n", alphabet=p["alphabet"])]
    elif kind == "matrix":
        if p["r_max"] * p["c_max"] > 100000:
            raise ValueError("Ma trận tối đa 100000 ô.")
        fields = [scalar("r", p["r_min"], p["r_max"], size=True), scalar("c", p["c_min"], p["c_max"], join=True, size=True),
                  dict(name="a", type="matrix", rows="r", cols="c", min=lower, max=upper)]
    elif kind == "permutation":
        fields = [n, dict(name="p", type="permutation", length="n", start=p["start"])]
    elif kind in ("tree", "graph", "dag", "tree_queries"):
        if p["n_min"] < 1:
            raise ValueError("Cây/đồ thị cần ít nhất một đỉnh.")
        edge = dict(name="edges", type="tree" if kind in ("tree", "tree_queries") else "graph", vertices="n")
        if p["weighted"]:
            edge["weight"] = weight
        if kind in ("graph", "dag"):
            maximum = bounded_int(p["edges_max"])
            directed = kind == "dag" or p["directed"]
            connected = p["connected"] if kind == "graph" else False
            if connected and maximum < p["n_max"] - 1:
                raise ValueError("Đồ thị liên thông cần trần cạnh ≥ số đỉnh lớn nhất − 1.")
            capacity = "n*(n-1)" + ("" if directed and kind != "dag" else "/2")
            fields = [n, scalar("m", "n-1" if connected else 0, f"min({maximum},{capacity})", join=True, size=True), edge]
            edge.update(edges="m", directed=directed, dag=kind == "dag", connected=connected)
        else:
            fields = [n, edge]
            if kind == "tree_queries":
                fields.insert(1, q)
                fields.append(dict(name="queries", type="records", count="q", variants=[dict(prefix="", fields=[scalar("u", 1, "n"), scalar("v", 1, "n")])]))
    elif kind in ("queries", "intervals"):
        if p["n_min"] < 1:
            raise ValueError("Truy vấn chỉ số cần n ≥ 1.")
        variants = [dict(prefix="2" if kind == "queries" else "", fields=[scalar("l", 1, "n"), scalar("r", "l", "n")])]
        if kind == "queries":
            variants.insert(0, dict(prefix="1", fields=[scalar("p", 1, "n"), scalar("x", lower, upper)]))
        fields = [n, q] + ([a] if kind == "queries" else []) + [dict(name="queries", type="records", count="q", variants=variants)]
    else:
        raise ValueError("Chọn dạng Input hoặc chỉnh cấu trúc đã lưu.")
    budgets = {}
    if p["repeat"]:
        if p["t_min"] < 1:
            raise ValueError("Số case trong Input cần T ≥ 1.")
        if any(f["name"] == "n" for f in fields):
            budgets["n"] = bounded_int(p["sum_n"], maximum=1000000)
            if p["t_max"] * p["n_min"] > p["sum_n"]:
                raise ValueError("T lớn nhất × n nhỏ nhất vượt tổng n. Tăng ngân sách hoặc giảm T.")
        if any(f["name"] == "q" for f in fields):
            budgets["q"] = bounded_int(p["sum_q"], maximum=1000000)
            if p["t_max"] * p["q_min"] > p["sum_q"]:
                raise ValueError("T lớn nhất × q nhỏ nhất vượt tổng q.")
        fields = [scalar("t", p["t_min"], p["t_max"], size=True), dict(name="cases", type="repeat", count="t", fields=fields)]
    check_references(fields)
    return fields, budgets


def walk(fields):
    for field in fields:
        yield field
        yield from walk(field.get("fields", []))
        for variant in field.get("variants", []):
            yield from walk(variant.get("fields", []))


def structured(fields, budgets):
    if budgets:
        return True
    for field in walk(fields):
        if field.get("rules") or field["type"] not in ("int", "array", "string", "matrix"):
            return True
        for key in ("min", "max"):
            if key in field and not re.fullmatch(r"[+-]?[0-9]+", str(field[key])):
                return True
        for key in ("length", "rows", "cols"):
            if key in field and isinstance(field[key], str) and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", field[key]):
                return True
    return False


def compatible_patterns(fields):
    nodes = list(walk(fields))
    kinds = {f["type"] for f in nodes}
    values = ["min", "max", "near_min", "near_max","edge"]
    if "tree" in kinds or any(f.get("connected") for f in nodes if f["type"] == "graph"):
        values += ["tree_path", "tree_star", "tree_balanced"]
    if "graph" in kinds:
        values += ["graph_sparse", "graph_dense"]
    if "records" in kinds and any(f["name"] == "l" for f in nodes):
        values += ["queries_single", "queries_full"]
    if kinds <= {"int", "array", "matrix", "string", "repeat", "permutation"}:
        sequence = [f for f in nodes if f["type"] in ("array", "matrix", "string")]
        if sequence or "permutation" in kinds:
            values += ["ascending", "descending"]
        if sequence:
            unique = any(f.get("unique") for f in sequence)
            ordered = any(f.get("order", "any") != "any" for f in sequence)
            if not unique:
                values += ["equal", "few_distinct"]
                if not ordered:
                    values += ["palindrome", "runs", "alternating"]
            if not ordered:
                values += ["almost_ascending", "almost_descending", "mountain", "valley"]
        numeric = [f for f in nodes if f["type"] in ("array", "matrix") or f["type"] == "int" and f.get("role") != "size"]
        if numeric and "string" not in kinds and "permutation" not in kinds:
            values += ["positive", "negative", "nonzero", "even", "odd"]
            if not any(f.get("unique") for f in numeric):
                values += ["zero", "sparse_zero", "single_nonzero"]
    orders={f.get("order","any") for f in nodes if f["type"] in ("array","matrix")}
    if "ascending" in orders:values=[p for p in values if p!="descending"]
    if "descending" in orders:values=[p for p in values if p!="ascending"]
    if any(f.get("rules") for f in nodes):
        values=[p for p in values if p not in ("sparse_zero","single_nonzero")]
    return list(dict.fromkeys(values))


def coverage(fields, strategy, total):
    if strategy=="edge":
        return [dict(id="edge",pattern="edge",count=total,size_mode="auto")]
    allowed = compatible_patterns(fields)
    if strategy == "random":
        selected = []
    elif strategy == "stress":
        selected = ["max"]
    else:
        preferred = ["min", "max", "tree_path", "tree_star", "tree_balanced", "graph_sparse", "graph_dense", "queries_full", "queries_single", "ascending", "descending", "equal"]
        selected = [p for p in preferred if p in allowed]
        if any(f["type"]=="permutation" for f in walk(fields)):
            selected=[p for p in selected if p!="descending"]
    selected = selected[:max(0, total - 1)]
    groups = [dict(id=p, pattern=p, count=1, size_mode="max" if p not in ("min", "max") else "auto") for p in selected]
    groups.append(dict(id="random", pattern="random", count=total - len(selected), size_mode="max" if strategy == "stress" else "auto"))
    return groups


def description(field):
    kind = field["type"]
    if kind == "int":
        return ("Kích thước" if field.get("role") == "size" else "Số nguyên") + f" · {compact_bound(field['min'])} ≤ {field['name']} ≤ {compact_bound(field['max'])}"
    if kind == "array":
        return f"Dãy {field['length']} phần tử · mỗi phần tử từ {compact_bound(field['min'])} đến {compact_bound(field['max'])}" + (" · không trùng" if field.get("unique") else "") + {"ascending": " · tăng", "descending": " · giảm"}.get(field.get("order"), "")
    if kind == "string":
        return f"{field['length']} ký tự · {field['alphabet']}"
    if kind == "matrix":
        return f"{field['rows']} hàng × {field['cols']} cột · mỗi ô từ {compact_bound(field['min'])} đến {compact_bound(field['max'])}"
    if kind == "permutation":
        return f"{field['length']} số khác nhau từ {field.get('start', 1)}"
    if kind in ("tree", "graph"):
        return f"{field['vertices']} đỉnh · " + (f"{field['vertices']}−1 cạnh" if kind == "tree" else f"{field['edges']} cạnh") + (" · có trọng số" if "weight" in field else "")
    return f"{field['count']} lần · " + ("khối con" if kind == "repeat" else f"{len(field['variants'])} loại dòng")


def layout_text(fields, indent=""):
    lines = []
    for f in fields:
        kind, name = f["type"], f["name"]
        if kind == "repeat":
            lines.append(indent + f"Lặp {f['count']} lần:")
            lines.append(layout_text(f["fields"], indent + "    "))
        elif kind == "records":
            lines.append(indent + f"{f['count']} dòng, mỗi dòng là một trong:")
            for v in f["variants"]:
                lines.append(indent + "    " + " ".join([v.get("prefix", "")] + [c["name"] for c in v["fields"]]).strip())
        elif kind in ("tree", "graph"):
            lines.append(indent + (f"{f['vertices']} − 1" if kind == "tree" else str(f["edges"])) + " dòng: u v" + (" w" if "weight" in f else ""))
        elif kind == "int":
            if f.get("join_previous") and lines:
                lines[-1] += " " + name
            else:
                lines.append(indent + name)
        elif kind in ("array", "permutation"):
            lines.append(indent + f"{name}[1] … {name}[{f['length']}]  ({f['length']} phần tử)")
        elif kind == "matrix":
            lines.append(indent + f"{f['rows']} dòng × {f['cols']} cột: {name}[i,j]")
        else:
            lines.append(indent + name + "  [" + description(f) + "]")
    return "\n".join(lines)


def variables_before(fields, path):
    """Visible integer declarations at a node or insertion point, with lexical scopes."""
    available = {}
    block = fields
    remaining = tuple(path)
    while remaining:
        index, *tail = remaining
        for field in block[:index]:
            if field["type"] == "int":
                available[field["name"]] = field
        if not tail:
            break
        node = block[index]
        if tail[0] == "fields":
            block = node["fields"]
            remaining = tuple(tail[1:])
        else:
            block = node["variants"][tail[1]]["fields"]
            remaining = tuple(tail[3:])
    return available


def check_references(fields, inherited=None, prefix="Input"):
    """Catch unknown/forward references locally; expression evaluation stays in core."""
    available = set(inherited or ())
    local = set()
    for field in fields:
        name, kind = field["name"], field["type"]
        location = f"{prefix} → {name}"
        if name in local:
            raise ValueError(f"{location}: tên biến bị trùng trong cùng khối.")
        local.add(name)
        keys = {"int": ("min", "max"), "array": ("length", "min", "max"),
                "string": ("length",), "matrix": ("rows", "cols", "min", "max"),
                "permutation": ("length",), "tree": ("vertices",),
                "graph": ("vertices", "edges"), "repeat": ("count",), "records": ("count",)}[kind]
        for source, key in [(field, k) for k in keys] + ([(field["weight"], k) for k in ("min", "max")] if "weight" in field else []):
            names = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", str(source.get(key, "")))) - {"min", "max"}
            missing = names - available
            if missing:
                raise ValueError(f"{location}: {key} dùng biến chưa có: {', '.join(sorted(missing))}. Khai báo biến đó trước trong cùng khối hoặc khối cha.")
        if kind == "repeat":
            check_references(field["fields"], available, location)
        elif kind == "records":
            for variant in field["variants"]:
                check_references(variant["fields"], available, location + " → dòng " + (variant.get("prefix") or "không tiền tố"))
        elif kind == "int":
            available.add(name)


def input_template(fields, indent=""):
    """Editable names only; indentation represents repeated blocks, never sample data."""
    lines = []
    for field in fields:
        name, kind = field["name"], field["type"]
        if kind == "repeat":
            lines.append(indent + name + ":")
            lines.append(input_template(field["fields"], indent + "    "))
        elif field.get("join_previous") and lines and kind in ("int", "array", "string", "permutation"):
            lines[-1] += " " + name
        else:
            lines.append(indent + name)
    return "\n".join(lines)


def apply_input_template(fields, source):
    if len(source.encode("utf-8")) > 65536:
        raise ValueError("Khuôn Input tối đa 64 KiB.")
    lines = []
    for number, raw in enumerate(source.expandtabs(4).splitlines(), 1):
        body = raw.strip()
        if not body or body.startswith("#"): continue
        lines.append((len(raw)-len(raw.lstrip()), body, number))
    if not lines: raise ValueError("Nhập tên các biến vào khuôn Input, ví dụ n m rồi xuống dòng a.")
    def block(declarations, at, level):
        lookup = {f["name"]: f for f in declarations}
        used, result = set(), []
        while at < len(lines):
            indent, body, number = lines[at]
            if indent < level: break
            if indent != level: raise ValueError(f"Dòng {number}: chỉ thụt lề bên trong khối lặp (tên_khối:).")
            names = body.split()
            nested = body.endswith(":")
            if nested: names = [body[:-1].strip()]
            for column, token in enumerate(names):
                name = token[1:-1] if token.startswith("{") and token.endswith("}") else token
                if name not in lookup: raise ValueError(f"Dòng {number}: chưa khai báo biến {name} trong khối này.")
                if name in used: raise ValueError(f"Dòng {number}: biến {name} xuất hiện hai lần.")
                used.add(name); field = deepcopy(lookup[name]); kind = field["type"]
                if kind == "repeat":
                    if not nested: raise ValueError(f"Dòng {number}: viết {name}: rồi thụt lề các biến con.")
                    if at+1 >= len(lines) or lines[at+1][0] <= level: raise ValueError(f"Dòng {number}: khối {name} chưa có biến con.")
                    field["fields"], at = block(field["fields"], at+1, lines[at+1][0])
                    result.append(field); break
                if nested: raise ValueError(f"Dòng {number}: {name} không phải khối lặp.")
                if kind in ("matrix", "tree", "graph", "records") and len(names) != 1:
                    raise ValueError(f"Dòng {number}: {name} sinh nhiều dòng, hãy đặt riêng một dòng trong khuôn.")
                if kind in ("int", "array", "string", "permutation"):
                    field["join_previous"] = column > 0
                result.append(field)
            else:
                at += 1; continue
            # The recursive block already consumed the repeated section.
        missing = lookup.keys()-used
        if missing: raise ValueError("Khuôn Input còn thiếu biến: " + ", ".join(sorted(missing)) + ".")
        return result, at
    if lines[0][0]: raise ValueError("Dòng đầu của Input không thụt lề.")
    result, end = block(fields, 0, 0)
    if end != len(lines): raise ValueError(f"Dòng {lines[end][2]}: thụt lề không khớp khối.")
    check_references(result)
    return result


def infer(config):
    ui = config.get("ui", {})
    if ui.get("preset") in {r[0] for r in RECIPES} and ui.get("parameters") is not None:
        return ui["preset"], dict(defaults(), **ui["parameters"])
    fields = config.get("fields", [])
    if len(fields) == 2 and fields[0].get("name") == "n" and fields[0].get("type") == "int" and fields[1].get("length") == "n":
        kind = fields[1].get("type")
        if kind in ("array", "string"):
            p = defaults(); p.update(n_min=fields[0]["min"], n_max=fields[0]["max"])
            if kind == "array":
                p.update(value_min=str(fields[1]["min"]), value_max=str(fields[1]["max"]), unique=fields[1].get("unique", False), order=fields[1].get("order", "any"))
            else:
                p["alphabet"] = fields[1]["alphabet"]
            return kind, p
    return "custom", defaults()
