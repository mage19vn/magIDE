"""Live document registry with movable tabs and a serializable splitter tree."""
from pathlib import Path
import uuid

from PySide6.QtCore import QMimeData, Qt, QTimer, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QApplication, QMenu, QRubberBand, QSplitter,
                              QTabBar, QTabWidget, QVBoxLayout, QWidget)

from .ui_config import ui_config, ui_text

MIME = 'application/x-magide-document-tab'


class DocumentBar(QTabBar):
    def mousePressEvent(self, event):
        self.origin = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton and hasattr(self, 'origin')
                and (event.position().toPoint() - self.origin).manhattanLength()
                >= QApplication.startDragDistance()):
            group = self.parentWidget()
            document = group.widget(self.tabAt(self.origin))
            owner = group.owner
            if document in owner.documents and owner.enabled:
                owner.dragged = document
                mime = QMimeData()
                mime.setData(MIME, owner.token.encode())
                drag = QDrag(self)
                drag.setMimeData(mime)
                drag.exec(Qt.DropAction.MoveAction)
                owner.dragged = None
                for item in owner.groups():
                    item.indicator.hide()
                return
        super().mouseMoveEvent(event)


class DocumentGroup(QTabWidget):
    def __init__(self, owner, key):
        super().__init__()
        self.owner, self.key = owner, key
        self.setObjectName('documentGroup_' + key)
        self.setTabBar(DocumentBar(self))
        self.setDocumentMode(True)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setAcceptDrops(True)
        self.indicator = QRubberBand(QRubberBand.Shape.Rectangle, self)
        self.currentChanged.connect(self.selected)
        self.tabCloseRequested.connect(self.close_requested)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)

    def selected(self, index):
        self.owner.activate(self.widget(index))
        self.owner.panelChanged.emit()

    def close_requested(self, index):
        document = self.widget(index)
        if document in self.owner.documents:
            self.owner.tabCloseRequested.emit(self.owner.indexOf(document))

    def menu(self, position):
        document = self.currentWidget()
        if not self.owner.enabled or document not in self.owner.documents:
            return
        menu = QMenu(self)
        for edge, label in [('left', 'Chia sang trái'), ('right', 'Chia sang phải'),
                            ('top', 'Chia lên trên'), ('bottom', 'Chia xuống dưới')]:
            menu.addAction(ui_text(label), lambda e=edge: self.owner.move(document, self, e))
        for group in self.owner.groups():
            if group is not self:
                menu.addAction(ui_text('Chuyển tới nhóm ') + group.key,
                               lambda checked=False, g=group: self.owner.move(document, g))
        menu.exec(self.mapToGlobal(position))

    def edge(self, point):
        x, y = point.x() / max(1, self.width()), point.y() / max(1, self.height())
        distance, edge = min((x, 'left'), (1-x, 'right'), (y, 'top'), (1-y, 'bottom'))
        return edge if distance < ui_config().data['workspace']['split']['drop_edge_percent'] / 100 else 'center'

    def accepts(self, event):
        return (self.owner.enabled and event.mimeData().hasFormat(MIME)
                and bytes(event.mimeData().data(MIME)) == self.owner.token.encode()
                and self.owner.dragged in self.owner.documents)

    def dragEnterEvent(self, event):
        if self.accepts(event):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not self.accepts(event):
            event.ignore()
            return
        rect = self.rect()
        edge = self.edge(event.position().toPoint())
        if edge == 'left': rect.setWidth(rect.width() // 2)
        elif edge == 'right': rect.setLeft(rect.width() // 2)
        elif edge == 'top': rect.setHeight(rect.height() // 2)
        elif edge == 'bottom': rect.setTop(rect.height() // 2)
        self.indicator.setGeometry(rect)
        self.indicator.show()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.indicator.hide()
        event.accept()

    def dropEvent(self, event):
        self.indicator.hide()
        if self.accepts(event):
            self.owner.move(self.owner.dragged, self, self.edge(event.position().toPoint()))
            event.acceptProposedAction()


class DocumentWorkspace(QWidget):
    """Indices refer to documents, never to the group currently holding them."""
    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)
    panelChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.documents = []
        self.active = None
        self.dragged = None
        self.enabled = False
        self.changing = False
        self.token = uuid.uuid4().hex
        self.saved = {}
        self.mode = 'single'
        self.layout_root = QVBoxLayout(self)
        self.layout_root.setContentsMargins(0, 0, 0, 0)
        self.root = self.new_group('code')
        self.layout_root.addWidget(self.root)
        QApplication.instance().focusChanged.connect(self.focus_changed)

    def new_group(self, key=None):
        return DocumentGroup(self, key or uuid.uuid4().hex[:8])

    def groups(self):
        def walk(node):
            if isinstance(node, DocumentGroup): return [node]
            return [g for i in range(node.count()) for g in walk(node.widget(i))]
        return walk(self.root)

    def group_for(self, widget):
        return next((g for g in self.groups() if g.indexOf(widget) >= 0), None)

    def focus_changed(self, old, current):
        while current is not None and current is not self:
            if current in self.documents:
                self.activate(current)
                return
            current = current.parentWidget()

    def activate(self, document):
        if not self.changing and document in self.documents and self.active is not document:
            self.active = document
            self.currentChanged.emit(self.indexOf(document))

    def count(self): return len(self.documents)
    def widget(self, index): return self.documents[index] if 0 <= index < self.count() else None
    def indexOf(self, widget): return self.documents.index(widget) if widget in self.documents else -1
    def currentIndex(self): return self.indexOf(self.active)
    def currentWidget(self): return self.active

    def addTab(self, widget, *args):
        self.documents.append(widget)
        group = (next((g for g in self.groups() if g.key == 'code'), None)
                 if self.mode == 'sublime' else self.group_for(self.active)) or self.groups()[0]
        group.addTab(widget, *args)
        if self.active is None: self.activate(widget)
        return self.indexOf(widget)

    def setCurrentIndex(self, index):
        document = self.widget(index)
        if document is not None:
            self.group_for(document).setCurrentWidget(document)
            self.activate(document)
            document.setFocus()

    def setCurrentWidget(self, widget): self.setCurrentIndex(self.indexOf(widget))

    def tabText(self, index):
        widget = self.widget(index)
        group = self.group_for(widget)
        return group.tabText(group.indexOf(widget)) if group else ''

    def setTabText(self, index, text):
        widget = self.widget(index)
        group = self.group_for(widget)
        if group: group.setTabText(group.indexOf(widget), text)

    def setTabToolTip(self, index, text):
        widget = self.widget(index)
        group = self.group_for(widget)
        if group: group.setTabToolTip(group.indexOf(widget), text)

    def removeTab(self, index):
        widget = self.widget(index)
        if widget is None: return
        group = self.group_for(widget)
        self.changing = True
        group.removeTab(group.indexOf(widget))
        self.documents.remove(widget)
        self.changing = False
        self.prune(group)
        if self.active is widget:
            self.active = None
            if self.documents: self.setCurrentIndex(min(index, self.count()-1))

    def split(self, group, edge):
        if len(self.groups()) >= ui_config().data['workspace']['split']['max_groups']: return group
        parent = group.parentWidget()
        index = parent.indexOf(group) if isinstance(parent, QSplitter) else 0
        sizes = parent.sizes() if isinstance(parent, QSplitter) else None
        if group is self.root: self.layout_root.removeWidget(group)
        group.setParent(self)
        splitter = QSplitter(Qt.Orientation.Horizontal if edge in ('left', 'right') else Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        if isinstance(parent, QSplitter):
            parent.insertWidget(index, splitter)
            parent.setSizes(sizes)
        else:
            self.layout_root.addWidget(splitter)
            self.root = splitter
        new = self.new_group()
        for item in ([new, group] if edge in ('left', 'top') else [group, new]):
            splitter.addWidget(item)
            item.show()
        splitter.setSizes([500, 500])
        splitter.show()
        return new

    def move(self, widget, target, edge='center'):
        source = self.group_for(widget)
        if source is None or widget not in self.documents: return
        if source is target and (edge == 'center' or source.count() == 1): return
        self.changing = True
        index = source.indexOf(widget)
        title, icon, tip = source.tabText(index), source.tabIcon(index), source.tabToolTip(index)
        if edge != 'center': target = self.split(target, edge)
        source.removeTab(source.indexOf(widget))
        index = target.addTab(widget, icon, title)
        target.setTabToolTip(index, tip)
        target.setCurrentWidget(widget)
        self.changing = False
        self.prune(source)
        self.activate(widget)
        widget.setFocus()

    def prune(self, group):
        if (group.count() or group is self.root or group.key in ('input', 'output')
                or self.mode == 'sublime' and group.key == 'code'): return
        parent = group.parentWidget()
        group.setParent(self)
        group.hide()
        group.deleteLater()
        while isinstance(parent, QSplitter) and parent.count() == 1:
            child = parent.widget(0)
            ancestor = parent.parentWidget()
            index = ancestor.indexOf(parent) if isinstance(ancestor, QSplitter) else 0
            sizes = ancestor.sizes() if isinstance(ancestor, QSplitter) else None
            child.setParent(self)
            if parent is self.root: self.layout_root.removeWidget(parent)
            parent.setParent(self)
            parent.hide()
            if isinstance(ancestor, QSplitter):
                ancestor.insertWidget(index, child)
                ancestor.setSizes(sizes)
            else:
                self.root = child
                self.layout_root.addWidget(child)
            child.show()
            parent.deleteLater()
            parent = ancestor

    def snapshot(self):
        state = getattr(self, '_focus_regions', None) or getattr(self, '_pending_sizes', None) or []
        original_sizes = {node: sizes for node, visible, sizes in state if sizes is not None}
        def encode(node):
            if isinstance(node, DocumentGroup):
                return dict(group=node.key, files=[str(Path(w.property('filePath')).resolve()) for w in
                            [node.widget(i) for i in range(node.count())] if w in self.documents and w.property('filePath')])
            return dict(orientation='h' if node.orientation() == Qt.Orientation.Horizontal else 'v',
                        sizes=original_sizes.get(node, node.sizes()), children=[encode(node.widget(i)) for i in range(node.count())])
        return encode(self.root)

    def focus_region(self, enabled):
        def nodes(node):
            return [node] + ([child for i in range(node.count()) for child in nodes(node.widget(i))]
                             if isinstance(node, QSplitter) else [])
        live = nodes(self.root)
        if not enabled:
            state = getattr(self, '_focus_regions', None)
            if state:
                self._pending_sizes = state
                for node, visible, sizes in state:
                    if node in live: node.setVisible(visible)
                for node, visible, sizes in reversed(state):
                    if node in live and sizes is not None: node.setSizes(sizes)
                # Qt settles nested splitter visibility on the next layout pass.
                def restore_sizes():
                    if self._pending_sizes is state: self._pending_sizes = None
                    if self._focus_regions is not None or self.root is not state[0][0]: return
                    current = nodes(self.root)
                    for node, visible, sizes in reversed(state):
                        if node in current and sizes is not None: node.setSizes(sizes)
                QTimer.singleShot(0, self, restore_sizes)
            self._focus_regions = None
            return
        selected = self.group_for(self.active)
        if selected is None: return
        self._focus_regions = [(node, not node.isHidden(), node.sizes() if isinstance(node, QSplitter) else None)
                               for node in live]
        def keep(node):
            visible = node is selected
            if isinstance(node, QSplitter):
                visible = any([keep(node.widget(i)) for i in range(node.count())])
            node.setVisible(visible)
            return visible
        keep(self.root)

    def configure(self, mode, *, reset=False, force=False):
        if mode == self.mode and not reset and not force: return
        if mode != self.mode or not force:
            self.saved[self.mode] = self.snapshot()
        state = None if reset else self.saved.get(mode)
        self.mode, self.enabled = mode, mode in ('sublime', 'free')
        active = self.active
        titles = [(w, self.tabText(i), self.group_for(w).tabIcon(self.group_for(w).indexOf(w)),
                   self.group_for(w).tabToolTip(self.group_for(w).indexOf(w)))
                  for i, w in enumerate(self.documents)]
        self.changing = True
        for group in self.groups():
            while group.count():
                child = group.widget(0)
                group.removeTab(0)
                child.setParent(self)
        self.layout_root.removeWidget(self.root)
        self.root.hide()
        self.root.deleteLater()
        keys = set()
        def decode(node, depth=0):
            if not isinstance(node, dict) or depth > 8: raise ValueError('Invalid layout')
            if 'group' in node:
                key = node['group']
                if not isinstance(key, str) or key in keys or len(keys) >= 16: raise ValueError('Invalid group')
                keys.add(key)
                return self.new_group(key)
            children = node.get('children', [])
            sizes = node.get('sizes', [])
            if (node.get('orientation') not in ('h', 'v') or not isinstance(children, list)
                    or not isinstance(sizes, list) or not 2 <= len(children) <= 16
                    or len(sizes) != len(children) or any(type(s) is not int or not 0 <= s <= 100000 for s in sizes)):
                raise ValueError('Invalid splitter')
            splitter = QSplitter(Qt.Orientation.Horizontal if node['orientation'] == 'h' else Qt.Orientation.Vertical)
            splitter.setChildrenCollapsible(False)
            try:
                for child in children: splitter.addWidget(decode(child, depth+1))
            except (ValueError, TypeError):
                splitter.deleteLater()
                raise
            splitter.setSizes(sizes)
            return splitter
        options = ui_config().data['workspace']['split']
        code, inp = options['code_percent'], options['input_percent']
        default = (dict(orientation='h', sizes=[code*10, (100-code)*10], children=[dict(group='code'),
                   dict(orientation='v', sizes=[inp*10, (100-inp)*10], children=[dict(group='input'), dict(group='output')])])
                   if mode == 'sublime' else dict(group='code'))
        try:
            self.root = decode(state or default)
            if mode == 'sublime' and not {'code', 'input', 'output'} <= keys:
                self.root.deleteLater()
                raise ValueError('Missing Sublime groups')
        except (ValueError, TypeError):
            keys.clear()
            state = None
            self.root = decode(default)
        self.layout_root.addWidget(self.root)
        self.root.show()
        for widget, title, icon, tip in titles:
            group = self.groups()[0]
            index = group.addTab(widget, icon, title)
            group.setTabToolTip(index, tip)
        self.changing = False
        if state:
            placements = {}
            def collect(node):
                if 'group' in node:
                    for path in node.get('files', []) if isinstance(node.get('files', []), list) else []:
                        if isinstance(path, str): placements[path] = node['group']
                else:
                    for child in node['children']: collect(child)
            collect(state)
            self.placements = placements
        else: self.placements = {}
        for widget in self.documents: self.route(widget)
        if active in self.documents: self.setCurrentWidget(active)

    def route(self, widget):
        if not self.enabled: return
        path = widget.property('filePath') or ''
        key = getattr(self, 'placements', {}).get(str(Path(path).resolve()) if path else '')
        if self.mode == 'sublime' and Path(path).suffix.lower() in ('.inp', '.out'):
            key = 'input' if Path(path).suffix.lower() == '.inp' else 'output'
        elif self.mode == 'sublime' and key is None:
            key = 'code'
        target = next((g for g in self.groups() if g.key == key), None)
        if target: self.move(widget, target)

    def add_panel(self, widget, key, title):
        group = next((g for g in self.groups() if g.key == key), None)
        if group:
            group.insertTab(0, widget, ui_text(title))
            group.tabBar().setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
            widget.show()
