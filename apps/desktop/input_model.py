"""Ordered, scoped NoCode fields. IDs live in editor metadata, never in generated data."""
from copy import deepcopy
import re
from uuid import uuid4

from PySide6.QtCore import QObject, Signal

from .author_model import compare_integer_bounds, integer_bound_json
from .generation_model import walk
from .math_input import bounded_math, normalize_math, parse_math

labels = dict(int="Số nguyên", array="Dãy số", string="Chuỗi", matrix="Ma trận",
              permutation="Hoán vị", tree="Cây", graph="Đồ thị", records="Truy vấn", repeat="Khối lặp")
dimensions = dict(array="length", string="length", permutation="length", matrix="rows",
                  tree="vertices", graph="vertices", records="count", repeat="count")
titles = dict(lhs="vế trái", rhs="vế phải", length="độ dài", rows="số hàng", cols="số cột", vertices="số đỉnh",
              edges="số cạnh", count="số lần lặp", min="cận dưới", max="cận trên")
token = re.compile(r"\b[A-Za-z][A-Za-z0-9_]*\b(?!\s*\()")


def expression_keys(field):
    keys = [k for k in (*titles, "start") if k in field]
    if field.get("weight"):
        keys.extend(["weight.min", "weight.max"])
    for i,rule in enumerate(field.get("rules",[])):
        keys.extend(f"rules.{i}.{side}" for side in ("lhs","rhs") if side in rule)
    return keys


def slot(field, key):
    if key.startswith("rules."):
        _,i,side=key.split(".")
        return field["rules"][int(i)],side
    return (field["weight"], key[7:]) if key.startswith("weight.") else (field, key)


def new_field(kind, name):
    data = dict(int=dict(min=1, max=10), array=dict(length=5, min=1, max=10),
                string=dict(length=5, alphabet="abcdefghijklmnopqrstuvwxyz"),
                matrix=dict(rows=3, cols=4, min=1, max=10), permutation=dict(length=5, start=1),
                graph=dict(vertices=5, edges=4), tree=dict(vertices=5),
                repeat=dict(count=2, fields=[dict(name="x", type="int", min=1, max=10)]),
                records=dict(count=3, variants=[dict(prefix="", fields=[
                    dict(name="l", type="int", min=1, max=10),
                    dict(name="r", type="int", min="l", max=10)])]))
    return dict(type=kind, name=name, **data[kind])


def normalized(value, key):
    if key in ("lhs","rhs"):
        text,_,_=parse_math(value)
        if len(text)>256:
            raise ValueError("Biểu thức tối đa 256 ký tự.")
        return text
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?[0-9]+", text):
        text, _, names = parse_math(text)
        if names and key != "start":
            if len(text) > 256:
                raise ValueError("Biểu thức phụ thuộc biến tối đa 256 ký tự.")
            return text
    if key in ("min", "max", "start"):
        return integer_bound_json(normalize_math(text))
    return bounded_math(text)


class InputBuilderModel(QObject):
    changed = Signal()
    selection = Signal()
    warning = Signal(str)

    def __init__(self, fields, budgets=None, ids=()):
        super().__init__()
        self.fields, self.budgets = deepcopy(fields), deepcopy(budgets or {})
        self.selected = None
        self.past, self.future = [], []
        for f, uid in zip(walk(self.fields), ids):
            if isinstance(uid, str) and re.fullmatch("[0-9a-f]{32}", uid):
                f["_id"] = uid
        for f in walk(self.fields):
            # Only recover editor spelling if it matches the stored engine value.
            for path in expression_keys(f):
                obj,key = slot(f,path)
                raw = f.get("math",{}).get(key)
                if raw is not None:
                    try:
                        if str(normalized(raw,key)) == str(obj[key]):
                            obj[key] = raw
                    except ValueError:
                        pass
            f.pop("math",None)
        self.index()

    def get(self, uid):
        return self.lookup.get(uid)

    def sources(self, uid):
        return list(self.scopes[uid].values())

    def is_column(self, uid):
        return uid in self.columns

    def select(self, uid):
        if uid in self.lookup and self.selected != uid:
            self.selected = uid
            self.selection.emit()

    def index(self):
        self.rows = list(walk(self.fields))
        self.lookup, self.errors = {}, {}
        self.groups, self.scopes, self.context, self.columns = {}, {}, {}, set()
        for f in self.rows:
            if not f.get("_id") or f["_id"] in self.lookup:
                f["_id"] = uuid4().hex
            self.lookup[f["_id"]] = f
        if self.selected not in self.lookup:
            self.selected = next(iter(self.lookup), None)
        if len(self.rows) > 256:
            self.errors[self.rows[-1]["_id"]] = "Cấu trúc tối đa 256 trường."
        self._block(self.fields, {}, "", 0, False)
        # Resolve even when a different cell in the same row has a syntax error.
        # Forward edges are diagnostic only, never exposed as valid sources.
        self.edges = []
        adjacency = {}
        locals_by_group = {}
        for f in self.rows:
            uid = f["_id"]
            if f["type"]=="int":
                locals_by_group.setdefault(id(self.groups[uid]),{})[f["name"]]=f
        for f in self.rows:
            uid = f["_id"]
            for path in expression_keys(f):
                obj,key = slot(f,path)
                for name in sorted(set(token.findall(str(obj[key])))):
                    if "lhs" in obj and name==f["name"]:
                        continue
                    source = self.scopes[uid].get(name)
                    if source:
                        self.edges.append((source["_id"],uid,path))
                    else:
                        source = locals_by_group.get(id(self.groups[uid]),{}).get(name)
                    if source:
                        adjacency.setdefault(uid,set()).add(source["_id"])
        active, done = set(), set()
        def visit(uid):
            if uid in active:
                self.errors[uid] = f"{self.get(uid)['name']} · Phụ thuộc vòng. Chọn biến nguồn khai báo trước."
            elif uid not in done:
                active.add(uid)
                for other in adjacency.get(uid,()):
                    visit(other)
                active.remove(uid)
                done.add(uid)
        if len(self.rows)<=256:
            for uid in adjacency:
                visit(uid)

    def _block(self, group, scope, context, depth, column):
        local = set()
        for i, field in enumerate(group):
            uid, name, kind = field["_id"], field["name"], field["type"]
            self.groups[uid], self.scopes[uid], self.context[uid] = group, scope.copy(), context
            if column:
                self.columns.add(uid)
            try:
                if i >= 64 or depth > 6:
                    raise ValueError("Tối đa 64 trường mỗi khối và 6 mức lồng.")
                if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,39}", name):
                    raise ValueError("Tên bắt đầu bằng chữ, chỉ dùng chữ không dấu, số, _ (tối đa 40 ký tự).")
                if name in local:
                    raise ValueError("Tên bị trùng trong cùng khối.")
                if not column and field.get("join_previous") and (not i or group[i-1]["type"] in ("records","repeat","matrix","tree","graph")):
                    raise ValueError("Chỉ có thể nối với biến một dòng phía trước.")
                if name in self.budgets:
                    if kind!="int" or column:
                        raise ValueError("Tổng tối đa chỉ áp dụng cho số nguyên ngoài bảng.")
                    bounded_math(self.budgets[name],0,1000000)
                self._check(field, scope)
            except ValueError as exc:
                self.errors[uid] = f"{context}{name or '?'} · {exc}"
            local.add(name)
            if kind == "int":
                scope[name] = field
            if kind == "repeat":
                self._block(field["fields"], scope.copy(), context + name + ".", depth+1, False)
            for j, variant in enumerate(field.get("variants", [])):
                self._block(variant["fields"], scope.copy(), context + f"{name}[{j+1}].", depth+1, True)

    def _check(self, field, scope):
        uid, kind = field["_id"], field["type"]
        vals = {}
        rules=field.get("rules",[])
        if len(rules)>32:
            raise ValueError("Tối đa 32 ràng buộc trên mỗi biến.")
        ops={r["op"] for r in rules}
        if {"odd","even"} <= ops:
            raise ValueError("Không thể vừa chẵn vừa lẻ.")
        for r in rules:
            if r["op"]=="multiple" and not token.search(str(r["rhs"])):
                bounded_math(r["rhs"],1,2**63-1)
        for path in expression_keys(field):
            obj, key = slot(field, path)
            try:
                value = normalized(obj[key], key)
            except ValueError as exc:
                raise ValueError(f"{titles.get(key,key)} · {exc}") from exc
            vals[path] = value
            for name in sorted(set(token.findall(str(value)))):
                if "lhs" in obj and name==field["name"]:
                    continue
                if name not in scope:
                    msg = "Phụ thuộc vòng" if name == field["name"] else "Chưa khai báo hoặc sai phạm vi"
                    raise ValueError(f"{msg} · {name} trong {titles.get(key,key)}. Cần số nguyên khai báo trước.")

        for prefix in ("", "weight."):
            lo, hi = (str(vals.get(prefix+k)) for k in ("min","max"))
            if all(re.fullmatch("-?[0-9]+", s) for s in (lo,hi)) and compare_integer_bounds(lo,hi)>0:
                raise ValueError("Cận dưới lớn hơn cận trên.")
        def limit(key):
            v = vals.get(key)
            if isinstance(v, int):
                return v
            if v in scope and not scope[v].get("rules"):
                try:
                    return bounded_math(scope[v]["max"], 0, 2**63-1)
                except ValueError:
                    return None
        for k in ("rows","cols","length","vertices","edges","count"):
            if (limit(k) or 0) > 100000:
                raise ValueError(f"{titles[k]} vượt 100000.")
        if kind in ("array","matrix") and field.get("unique") and all(isinstance(vals[k],int) for k in ("min","max")):
            if (limit("length") or (limit("rows") or 0)*(limit("cols") or 0)) > vals["max"]-vals["min"]+1:
                raise ValueError("Miền quá nhỏ để sinh dãy không trùng.")
        if kind == "matrix" and (limit("rows") or 0)*(limit("cols") or 0)>100000:
            raise ValueError("Ma trận tối đa 100000 ô.")
        if kind == "string" and not 1 <= len(field.get("alphabet","")) <= 256:
            raise ValueError("Bảng chữ cái cần 1..256 ký tự.")
        n, m = limit("vertices"), limit("edges")
        if n == 0:
            raise ValueError("Cần ít nhất một đỉnh.")
        if n and m is not None:
            capacity = n*(n-1)//(1 if field.get("directed") and not field.get("dag") else 2)
            if m > capacity or (field.get("connected") and m < n-1):
                raise ValueError("Số cạnh không phù hợp với số đỉnh và kiểu đồ thị.")
        if kind == "repeat" and not field["fields"]:
            raise ValueError("Cần thêm trường vào khối lặp.")
        if kind == "records":
            if any(len(v.get("prefix","").encode())>64 for v in field["variants"]):
                raise ValueError("Tiền tố truy vấn tối đa 64 byte.")
            if not 1 <= len(field["variants"]) <= 16:
                raise ValueError("Cần 1..16 loại truy vấn.")
            for v in field["variants"]:
                if not v["fields"] and not v.get("prefix"):
                    raise ValueError("Dạng truy vấn trống. Hãy thêm cột hoặc tiền tố.")

    def export(self):
        if not self.rows:
            raise ValueError("Thêm biến đầu tiên để tạo Input.")
        if self.errors:
            raise ValueError(next(iter(self.errors.values())))
        result = deepcopy(self.fields)
        for f in walk(result):
            f.pop("_id")
            for path in expression_keys(f):
                obj, key = slot(f, path)
                raw = str(obj[key]).strip()
                obj[key] = normalized(raw, key)
                if str(obj[key]) != raw:
                    f.setdefault("math",{})[key] = raw
        return result, deepcopy(self.budgets)

    def snapshot(self):
        return deepcopy((self.fields, self.budgets, self.selected))

    def _finish(self, before, protect=False):
        prior = set(self.edges)
        self.index()
        if protect and prior - set(self.edges):
            source, target, key = next(iter(prior - set(self.edges)))
            self.fields, self.budgets, self.selected = before
            self.index()
            self.warning.emit(f"{self.get(target)['name']} dùng {self.get(source)['name']} làm {titles.get(key,key)}. Hãy đổi nguồn trước.")
            return False
        if before[:2] != (self.fields, self.budgets):
            self.past.append(before)
            del self.past[:-80]
            self.future.clear()
            self.changed.emit()
        return True

    def history(self, redo=False):
        src, dst = (self.future,self.past) if redo else (self.past,self.future)
        if src:
            dst.append(self.snapshot())
            self.fields, self.budgets, self.selected = src.pop()
            self.index()
            self.changed.emit()

    def replace(self, fields, budgets, remember=True):
        before = self.snapshot()
        self.fields, self.budgets = deepcopy(fields), deepcopy(budgets)
        if remember:
            self._finish(before)
        else:
            self.index()

    def edit(self, uid, key, value):
        f = self.get(uid)
        if not f:
            return False
        old = f["name"]
        before = self.snapshot()
        if key == "name":
            value = value.strip()
            if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,39}",value) or any(
                    g is not f and g["name"] == value for g in self.groups[uid]):
                self.warning.emit("Tên trùng hoặc sai. Dùng chữ không dấu, số, _ và bắt đầu bằng chữ (tối đa 40 ký tự).")
                return False
            for rule in f.get("rules",[]):
                if "lhs" in rule:
                    for k in ("lhs","rhs"):
                        rule[k]=token.sub(lambda m:value if m[0]==old else m[0],rule[k])
            for src, dest, path in self.edges:
                if src == uid:
                    obj, attr = slot(self.get(dest), path)
                    obj[attr] = token.sub(lambda m: value if m[0] == old else m[0], str(obj[attr]))
            if old in self.budgets:
                if value != old and (value in self.budgets or any(g is not f and g["name"] == old for g in self.rows)):
                    self.fields, self.budgets, self.selected = before
                    self.index()
                    self.warning.emit("Hãy bỏ giới hạn tổng dùng chung trước khi đổi tên.")
                    return False
                self.budgets[value] = self.budgets.pop(old)
            f[key] = value
        elif key == "type":
            if f["type"] == value:
                return True
            if any(s==uid for s,t,k in self.edges):
                self.warning.emit("Biến đang được tham chiếu. Hãy đổi nguồn trước khi đổi kiểu.")
                return False
            replacement = new_field(value, old)
            replacement.update({k:f[k] for k in ("description","_id") if k in f})
            children = list(walk([f]))
            f.clear()
            f.update(replacement)
            keep = {g["name"] for g in walk(self.fields) if g["type"]=="int"}
            for child in children:
                if child["name"] not in keep:
                    self.budgets.pop(child["name"],None)
        elif key=="weight" and value is None and f.get("rules"):
            self.warning.emit("Hãy bỏ ràng buộc trọng số trước khi tắt trọng số.")
            return False
        elif key == "dag":
            f["dag"] = value
            if value:
                f["directed"] = True
        elif key == "budget":
            if value is None:
                self.budgets.pop(old,None)
            else:
                self.budgets[old] = value
        else:
            obj, attr = slot(f,key)
            if value is None:
                obj.pop(attr,None)
            else:
                obj[attr] = value
        return self._finish(before, protect=key=="name")

    def suggest(self, base):
        names = {f["name"] for f in self.rows}
        if base not in names:
            return base
        i = 2
        while base[:36]+str(i) in names:
            i += 1
        return base[:36]+str(i)

    def add(self, kind="int", after=None, group=None, clone=None, before_row=False):
        before = self.snapshot()
        if group is None:
            group = self.groups[after] if after else self.fields
        if clone:
            f = deepcopy(self.get(clone))
            old=f["name"]
            f["name"] = self.suggest(old)
            for rule in f.get("rules",[]):
                if "lhs" in rule:
                    for k in ("lhs","rhs"):
                        rule[k]=token.sub(lambda m:f["name"] if m[0]==old else m[0],rule[k])
            for child in walk([f]):
                child.pop("_id",None)
        else:
            base = dict(int="n",array="A",matrix="M",string="s",permutation="p",
                        tree="tree",graph="edges",records="queries",repeat="cases")[kind]
            f = new_field(kind,self.suggest(base))
        self.selected = f["_id"] = uuid4().hex
        group.insert(group.index(self.get(after)) + (not before_row) if after else len(group),f)
        self._finish(before)

    def add_child(self, parent_id, kind, variant_index=None):
        parent = self.get(parent_id)
        if variant_index is not None:
            parent = parent["variants"][variant_index]
        self.add(kind,group=parent["fields"])

    def add_variant(self, uid):
        before = self.snapshot()
        variants = self.get(uid)["variants"]
        if len(variants)>=16:
            self.warning.emit("Tối đa 16 dạng truy vấn.")
            return
        variants.append(dict(prefix=str(len(variants)+1), fields=[new_field("int","i")]))
        self._finish(before)

    def remove_variant(self, uid, index):
        before = self.snapshot()
        variants = self.get(uid)["variants"]
        if len(variants)>1:
            variants.pop(index)
            self._finish(before)

    def prefix(self, uid, index, text):
        before = self.snapshot()
        self.get(uid)["variants"][index]["prefix"] = text
        self._finish(before)

    def remove(self):
        if not self.selected:
            return
        before = self.snapshot()
        f = self.get(self.selected)
        removed = {g["_id"] for g in walk([f])}
        for s,t,k in self.edges:
            if s in removed and t not in removed:
                self.warning.emit(f"{self.get(t)['name']} dùng {self.get(s)['name']} làm {titles.get(k,k)}. Hãy đổi nguồn trước khi xóa.")
                return
        i = self.rows.index(f)
        group=self.groups[self.selected]
        group.remove(f)
        if group and group[0].get("join_previous"):
            group[0]["join_previous"]=False
        remaining = list(walk(self.fields))
        for child in walk([f]):
            if not any(g["name"]==child["name"] for g in remaining):
                self.budgets.pop(child["name"],None)
        self.selected = remaining[min(i,len(remaining)-1)]["_id"] if remaining else None
        self._finish(before)

    def move(self, offset):
        if not self.selected:
            return False
        group = self.groups[self.selected]
        i = group.index(self.get(self.selected))
        if not 0 <= i+offset < len(group):
            return False
        before = self.snapshot()
        group.insert(i+offset,group.pop(i))
        if group[0].get("join_previous"):
            group[0]["join_previous"]=False
        return self._finish(before,protect=True)
