"""Validated editor preferences and local code templates (no network required)."""
import json
import sys

from PySide6.QtCore import QSettings


DEFAULTS = {
    "font_family": "Menlo" if sys.platform == 'darwin' else "Consolas", "font_size": 12, "tab_size": 4,
    "auto_indent": True, "auto_pairs": True, "word_wrap": False,
    "show_whitespace": False, "line_ending": "LF", "auto_save": True,
}


def validated_preferences(values, *, use_config_overrides=True):
    result = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        value = values.get(key, default)
        if isinstance(default, bool):
            result[key] = value is True or str(value).lower() == "true"
        elif isinstance(default, int):
            try:
                result[key] = max(1 if key == "tab_size" else 8, min(8 if key == "tab_size" else 32, int(value)))
            except (ValueError, TypeError):
                pass
        elif isinstance(value, str) and value:
            result[key] = value
    if result["line_ending"] not in ("LF", "CRLF"):
        result["line_ending"] = "LF"
    if use_config_overrides:
        from .ui_config import ui_config
        font = ui_config().data['editor_font']
        if font['family'] is not None: result['font_family'] = font['family']
        if font['size'] is not None: result['font_size'] = font['size']
    return result


def load_preferences(settings=None):
    settings = settings or QSettings("Mage", "MagIDE-PySide6")
    return validated_preferences({key: settings.value("editor/" + key, default) for key, default in DEFAULTS.items()})


def save_preferences(values, settings=None):
    settings = settings or QSettings("Mage", "MagIDE-PySide6")
    for key, value in validated_preferences(values).items():
        settings.setValue("editor/" + key, value)


BUILTIN_TEMPLATES = [
    {"id": "cpp-main", "name": "C++17 · Khởi đầu", "language": "cpp", "source":
     '#include <iostream>\nusing namespace std;\n\nint main() {\n\tios::sync_with_stdio(false);\n\tcin.tie(nullptr);\n\n\treturn 0;\n}\n'},
    {"id": "cpp-tests", "name": "C++17 · Nhiều test", "language": "cpp", "source":
     '#include <iostream>\nusing namespace std;\n\nvoid solve() {\n\t// Viết lời giải ở đây\n}\n\nint main() {\n\tios::sync_with_stdio(false);\n\tcin.tie(nullptr);\n\tint t;\n\tcin >> t;\n\twhile (t--) {\n\t\tsolve();\n\t}\n\treturn 0;\n}\n'},
    {"id": "cpp-bfs", "name": "C++17 · BFS đồ thị", "language": "cpp", "source":
     '#include <iostream>\n#include <vector>\n#include <queue>\nusing namespace std;\n\nint main() {\n\tios::sync_with_stdio(false);\n\tcin.tie(nullptr);\n\tint n, m;\n\tcin >> n >> m;\n\tvector<vector<int>> adj(n + 1);\n\twhile (m--) {\n\t\tint u, v;\n\t\tcin >> u >> v;\n\t\tadj[u].push_back(v);\n\t\tadj[v].push_back(u);\n\t}\n\tvector<int> dist(n + 1, -1);\n\tqueue<int> q;\n\tdist[1] = 0;\n\tq.push(1);\n\twhile (!q.empty()) {\n\t\tint u = q.front(); q.pop();\n\t\tfor (int v : adj[u]) {\n\t\t\tif (dist[v] != -1) continue;\n\t\t\tdist[v] = dist[u] + 1;\n\t\t\tq.push(v);\n\t\t}\n\t}\n\tfor (int i = 1; i <= n; ++i) cout << dist[i] << " ";\n\treturn 0;\n}\n'},
    {"id": "python-main", "name": "Python · Khởi đầu", "language": "python", "source":
     'import sys\n\n\ndef solve():\n\tdata = sys.stdin.buffer.read().split()\n\t# Viết lời giải ở đây\n\n\nif __name__ == "__main__":\n\tsolve()\n'},
    {"id": "python-tests", "name": "Python · Nhiều test", "language": "python", "source":
     'import sys\n\n\ndef solve():\n\t# Đọc dữ liệu của một test\n\tpass\n\n\nif __name__ == "__main__":\n\tt = int(sys.stdin.buffer.readline())\n\tfor _ in range(t):\n\t\tsolve()\n'},
]


def load_templates(settings=None):
    settings = settings or QSettings("Mage", "MagIDE-PySide6")
    try:
        values = json.loads(settings.value("templates/custom", "[]"))
        if not isinstance(values, list):
            return []
        return [dict(id=v["id"], name=v["name"], language=v["language"], source=v["source"])
                for v in values if isinstance(v, dict)
                and all(isinstance(v.get(k), str) for k in ("id", "name", "language", "source"))
                and v["language"] in ("cpp", "python") and v["name"].strip()
                and not v["id"].startswith(("cpp-", "python-"))]
    except (ValueError, TypeError):
        return []


def save_templates(values, settings=None):
    settings = settings or QSettings("Mage", "MagIDE-PySide6")
    settings.setValue("templates/custom", json.dumps(values, ensure_ascii=False))


def load_quick_template(language, settings=None):
    settings = settings or QSettings("Mage", "MagIDE-PySide6")
    value = settings.value('templates/quick/' + language, '')
    return value if isinstance(value, str) else ''


def save_quick_template(language, identifier, settings=None):
    settings = settings or QSettings("Mage", "MagIDE-PySide6")
    settings.setValue('templates/quick/' + language, identifier)
