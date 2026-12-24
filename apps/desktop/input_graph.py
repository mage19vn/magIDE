"""Dependency graph for NoCode. Coordinates never participate in serialization."""
from collections import defaultdict
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsScene, QGraphicsView,
                               QHBoxLayout, QMenu, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

from .icons import icon
from .input_model import expression_keys, labels, slot, titles
from .theme_tokens import colors, events


_KEYS = {
    **{key: text.capitalize() for key, text in titles.items()},
    "weight.min": "Trọng số nhỏ nhất", "weight.max": "Trọng số lớn nhất",
}


def _summary(field):
    parts = [f"{len(field['rules'])} điều kiện"] if field.get("rules") else []
    for key, unit in (("length", "phần tử"), ("rows", "hàng"), ("cols", "cột"),
                      ("vertices", "đỉnh"), ("edges", "cạnh"), ("count", "lần")):
        if key in field:
            if field["type"] == "string":
                unit = "ký tự"
            elif field["type"] == "records":
                unit = "dòng"
            parts.append(f"{field[key]} {unit}")
    if "min" in field:
        parts.append(f"{field['min']} … {field.get('max', '')}")
    if "weight" in field:
        parts.append("Có trọng số")
    if field.get("unique"):
        parts.append("Không trùng")
    return " · ".join(parts)


class _Node(QGraphicsItem):
    def __init__(self, graph, field, number, source):
        super().__init__()
        self.graph, self.uid = graph, field["_id"]
        self.source = source
        self.number = str(number).zfill(2)
        kind = "DAG" if field.get("dag") else labels[field["type"]]
        self.title = f"{graph.model.context[self.uid]}{field['name']} · {kind}"
        self.summary = _summary(field)
        self.error = graph.model.errors.get(self.uid)
        self.setToolTip("<br>".join(escape(s) for s in
                        (self.title, self.summary, self.error) if s))
        self.setFlags(self.GraphicsItemFlag.ItemIsMovable |
                      self.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def boundingRect(self):
        return QRectF(0, 0, self.graph.width_node, self.graph.height_node)

    def paint(self, painter, option, widget=None):
        c = colors()
        selected = self.graph.model.selected == self.uid
        frame = self.boundingRect().adjusted(1, 1, -1, -1)
        border = "error" if self.error else "accent" if selected else "line"
        painter.setPen(QPen(QColor(c[border]), 2 if selected else 1))
        painter.setBrush(QColor(c["selection" if selected else "raised"]))
        painter.drawRoundedRect(frame, 5, 5)
        font = self.graph.font()
        painter.setFont(font)
        painter.setPen(QColor(c["error" if self.error else "accent"]))
        painter.drawText(QRectF(0, 0, 36, frame.height()), Qt.AlignCenter,
                         "!" if self.error else self.number)
        badge = 61 if self.source else 0
        if self.source:
            painter.setPen(QColor(c["builtin"]))
            painter.drawText(QRectF(frame.width()-badge, 0, badge, frame.height()),
                             Qt.AlignCenter, "Nguồn")
        font.setBold(True)
        painter.setFont(font)
        for i, (text, key) in enumerate(((self.title, "text"), (self.summary, "muted"))):
            if i:
                font.setBold(False)
                painter.setFont(font)
            h = self.graph.fontMetrics().height()+2
            line = QRectF(36, 6+i*h, frame.width()-44-badge, h)
            painter.setPen(QColor(c[key]))
            painter.drawText(line, Qt.AlignVCenter | Qt.AlignLeft,
                             painter.fontMetrics().elidedText(text, Qt.ElideMiddle, int(line.width())))

    def itemChange(self, change, value):
        if change == self.GraphicsItemChange.ItemPositionHasChanged and self.scene():
            self.graph.positions[self.uid] = value
            for wire in self.graph.incident[self.uid]:
                wire.route()
        return super().itemChange(change, value)


class _Wire:
    """Share one path for all parameters from the same source to the same target."""
    def __init__(self, graph, source, target, keys, lane, offset):
        self.source, self.target = source, target
        self.lane, self.offset = lane, offset
        self.item = graph.scene.addPath(QPainterPath())
        self.item.setToolTip(" · ".join(_KEYS.get(key, key) for key in keys))
        self.item.setAcceptedMouseButtons(Qt.NoButton)
        self.route()

    def route(self):
        a, b = self.source.sceneBoundingRect(), self.target.sceneBoundingRect()
        start = QPointF(a.left(), a.center().y()-8)
        end = QPointF(b.left(), b.center().y()+self.offset)
        x = min(start.x(), end.x()) - 16 - self.lane * 9
        path = QPainterPath(start)
        path.lineTo(x, start.y())
        path.lineTo(x, end.y())
        path.lineTo(end)
        path.lineTo(end + QPointF(-6, -4))
        path.moveTo(end)
        path.lineTo(end + QPointF(-6, 4))
        self.item.setPath(path)

    def highlight(self, selected):
        active = selected in (self.source.uid, self.target.uid)
        self.item.setZValue(-1 if active else -2)
        pen = QPen(QColor(colors()["accent" if active else "muted"]), 2.5 if active else 1.3)
        pen.setJoinStyle(Qt.RoundJoin)
        self.item.setPen(pen)


class _Canvas(QGraphicsView):
    def __init__(self, graph):
        super().__init__(graph.scene, graph)
        self.graph = graph
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(self.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setToolTip("Kéo nền để di chuyển · Ctrl + cuộn để thu phóng")

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.zoom(1.2 if event.angleDelta().y() > 0 else 1/1.2)
            event.accept()
        else:
            super().wheelEvent(event)

    def zoom(self, factor):
        scale = self.transform().m11()
        step = min(4, max(.015, scale * factor)) / scale
        self.scale(step, step)

    def mousePressEvent(self, event):
        node = self.itemAt(event.position().toPoint())
        if isinstance(node, _Node) and event.button() == Qt.LeftButton:
            if self.graph.link.isChecked():
                self.graph.link.setChecked(False)
                self.graph.connect_to(node.uid, event.globalPosition().toPoint())
                event.accept()
                return
            self.graph.model.select(node.uid)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.graph.bounds()


class GraphView(QWidget):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model = model
        self.scene = QGraphicsScene(self)
        self.canvas = _Canvas(self)
        self.nodes, self.positions, self.wires = {}, {}, []
        self.incident = defaultdict(list)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        layout.addLayout(tools)
        layout.addWidget(self.canvas, 1)

        def button(image, hint, callback):
            widget = QToolButton()
            widget.setToolTip(hint)
            widget.setAccessibleName(hint)
            widget.setIcon(icon(image))
            widget.clicked.connect(callback)
            tools.addWidget(widget)
            return widget

        button("minus", "Thu nhỏ", lambda: self.canvas.zoom(1/1.2))
        button("plus", "Phóng to", lambda: self.canvas.zoom(1.2))
        button("expand", "Vừa khung", self.fit)
        button("panels", "Tự sắp xếp theo thứ tự Input", self.arrange)
        tools.addStretch()
        self.link = button("forward", "Chọn số nguyên nguồn rồi bấm biến đích",
                           lambda checked: self.link.setText("Chọn đích…" if checked else "Nối biến"))
        self.link.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.link.setCheckable(True)
        events.changed.connect(self.highlight)

    def connect_to(self, target, point):
        self.link.setText("Nối biến")
        source = self.model.selected
        available = {f["_id"]: f["name"] for f in self.model.sources(target)}
        if source not in available:
            QToolTip.showText(point, "Nguồn phải ở trước biến đích và cùng phạm vi để tránh phụ thuộc vòng.", self)
            return
        field = self.model.get(target)
        menu = QMenu(self)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        for key in expression_keys(field):
            if key.startswith("rules."): continue
            if key == "start":  # Permutation start is a constant, not a binding.
                continue
            owner, name = slot(field, key)
            current = owner[name]
            label = _KEYS.get(key, key)
            action = menu.addAction(f"{field['name']} · {label} = {available[source]}")
            action.setToolTip(f"Thay thế {current}")
            action.triggered.connect(lambda checked=False, k=key:
                                     self.model.edit(target, k, available[source]))
        menu.setToolTipsVisible(True)
        menu.popup(point)

    def rebuild(self):
        self.scene.clear()
        self.nodes.clear()
        self.wires.clear()
        self.incident.clear()
        self.height_node = 2*self.fontMetrics().height()+16
        self.width_node = max(242, self.fontMetrics().horizontalAdvance("M")*22)
        routes = defaultdict(list)
        destinations = defaultdict(list)
        lanes = {}
        for source, target, key in self.model.edges:
            if (source, target) not in routes:
                destinations[target].append(source)
            lanes.setdefault(source, len(lanes) % 8)
            routes[source, target].append(key)
        for i, field in enumerate(self.model.rows):
            uid = field["_id"]
            node = self.nodes[uid] = _Node(self, field, i+1, uid in lanes)
            node.setPos(self.positions.get(uid, QPointF(0, i*(self.height_node+14))))
            self.scene.addItem(node)
        for (source, target), keys in routes.items():
            if source not in self.nodes or target not in self.nodes:
                continue
            incoming = destinations[target]
            offset = (incoming.index(source) - (len(incoming)-1)/2)*min(10, 34/len(incoming))
            wire = _Wire(self, self.nodes[source], self.nodes[target], keys, lanes[source], offset)
            self.wires.append(wire)
            self.incident[source].append(wire)
            self.incident[target].append(wire)
        self.bounds()
        self.highlight()

    def bounds(self):
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-8, -8, 8, 8))

    def highlight(self):
        uid = self.model.selected
        self.scene.setBackgroundBrush(QColor(colors()["bg"]))
        for wire in self.wires:
            wire.highlight(uid)
        self.scene.update()
        self.link.setEnabled((self.model.get(uid) or {}).get("type") == "int")
        if not self.link.isEnabled():
            self.link.setChecked(False)
            self.link.setText("Nối biến")
        if uid in self.nodes and not self.canvas.mouseGrabber():
            self.canvas.ensureVisible(self.nodes[uid], 6, 8)

    def fit(self):
        if self.nodes:
            self.canvas.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)
            if self.canvas.transform().m11() > 1.25:
                self.canvas.setTransform(self.canvas.transform().fromScale(1.25, 1.25))

    def arrange(self):
        self.positions.clear()
        self.canvas.resetTransform()
        self.rebuild()
