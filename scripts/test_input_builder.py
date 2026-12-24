"""Integration tests against the actual author window and the local Rust core."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_m2 import APP, CORE, SLOT_ERRORS, wait_for
from PySide6.QtCore import Qt, QSettings, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QMenu

from apps.desktop.generation_ui import GenerationDialog
from apps.desktop.input_model import InputBuilderModel, new_field
from apps.desktop.main_window import MainWindow
from apps.desktop.theme import apply_theme


def queries(m):
    m.replace([], {})
    for kind, name, opts in [
        ("int", "n", dict(min=5,max=9)), ("array","A",dict(length="n",min=-10,max=20)),
        ("int","q",dict(min=3,max=5)), ("records","queries",dict(count="q"))
    ]:
        m.add(kind)
        m.edit(m.selected,"name",name)
        for k,v in opts.items():
            m.edit(m.selected,k,v)
    for f in m.rows[-2:]:
        m.edit(f["_id"],"max","n")
    return [f["_id"] for f in m.rows]


class ModelTests(unittest.TestCase):
    def test_dependencies_history_and_capture(self):
        m=InputBuilderModel([])
        n,a,q,table,l,r=queries(m)
        self.assertEqual(len(m.edges),5)
        m.edit(a,"length","min(n, 100)")
        m.edit(n,"name","size")
        self.assertEqual(m.get(a)["length"],"min(size, 100)")
        self.assertEqual(m.get(r)["max"],"size")
        self.assertFalse(m.edit(n,"name","l"))  # Would capture the upper bound of r.
        m.edit(l,"name","left")
        self.assertEqual(m.get(r)["min"],"left")
        m.history()
        self.assertEqual(m.get(r)["min"],"l")
        m.history(True)
        m.select(n)
        self.assertFalse(m.move(1))
        m.remove()
        self.assertIn(n,m.lookup)
        self.assertFalse(m.edit(n,"name","q"))
        self.assertFalse(m.edit(n,"name","2n"))
        self.assertTrue(m.export())

    def test_validation_and_scopes(self):
        m=InputBuilderModel([])
        n,a,q,table,l,r=queries(m)
        for key,value in [("length","n +"),("length","l"),("length","10^6"),("min","30")]:
            m.edit(a,key,value)
            self.assertIn(a,m.errors)
            m.history()
        m.edit(n,"max","q")
        m.edit(q,"max","n")
        self.assertIn("vòng"," ".join(m.errors.values()))
        m.history()
        m.history()
        m.edit(a,"max",-9)
        m.edit(a,"unique",True)
        self.assertIn("không trùng",m.errors[a])
        m.add("graph")
        m.edit(m.selected,"edges",11)
        self.assertIn("cạnh",m.errors[m.selected])

    def test_big_bounds_and_old_math(self):
        m=InputBuilderModel([dict(name="x",type="int",min=0,max=1000,math=dict(max="10^3"))])
        self.assertEqual(m.rows[0]["max"],"10^3")
        m.edit(m.selected,"max","10^100")
        f=m.export()[0][0]
        self.assertEqual(f["max"],"1"+"0"*100)
        self.assertEqual(f["math"]["max"],"10^100")
        self.assertNotIn("_id",f)


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        self.prefpatch=patch("apps.desktop.input_builder.setting",return_value=self.settings)
        self.prefpatch.start()
        self.win=MainWindow(CORE,test_mode=True,recovery_dir=self.root/"recovery")
        self.win.show()
        wait_for(lambda:self.win.core.ready)
        self.editor=self.win.new_problem_editor()
        self.dialog()

    def dialog(self):
        editor=self.editor
        d=self.d=GenerationDialog(editor.draft.payload["generator_settings"],self.win.preferences,editor)
        editor.generation_dialog=d
        d.requested.connect(editor.begin_job)
        d.settings_saved.connect(editor.remember_settings)
        d.cancel_requested.connect(editor.cancel_requested)
        d.show()
        self.m=d.doc
        QTest.qWait(50)

    def tearDown(self):
        if self.editor.busy:
            self.editor.cancel_requested.emit()
            wait_for(lambda:not self.editor.busy)
        if self.d.isVisible():
            self.d.reject()
        self.win.close()
        self.win.deleteLater()
        APP.processEvents()
        self.prefpatch.stop()
        self.temp.cleanup()
        self.assertFalse(SLOT_ERRORS)

    def sample(self):
        live=self.d.live
        wait_for(lambda:not live.timer.isActive() and live.process is None,seconds=6)
        self.assertIn("Seed",live.info.text(),self.d.message.text()+" "+live.info.text())
        return live.text.toPlainText()

    def test_legacy_menu_and_graph_link(self):
        d,m=self.d,self.m
        # Default drafts predate ui.field_ids.
        old=d.settings["nocode"]["fields"]
        self.assertEqual(d.config()["fields"],old)
        b=d.builder
        b.add_menu.actions()[1].trigger()
        new=m.selected
        self.assertEqual(m.get(new)["type"],"array")
        b.populate()
        b.actions.actions()[0].menu().actions()[0].trigger()
        source=m.selected
        self.assertEqual(m.rows[-2]["_id"],source)
        b.tabs.setCurrentIndex(1)
        graph=b.graph
        graph.connect_to(new,graph.mapToGlobal(graph.rect().center()))
        menu=graph.findChild(QMenu)
        menu.actions()[0].trigger()
        menu.close()
        self.assertEqual(m.get(new)["length"],m.get(source)["name"])
        m.select(new)
        m.add(after=new,clone=new)
        self.assertNotEqual(new,m.selected)
        self.assertTrue(m.move(-1))
        m.remove()
        self.assertEqual(len(m.rows),4)
        self.sample()

    def test_native_edit_switch_drag_and_preview(self):
        d,m=self.d,self.m
        self.assertEqual(d.builder.tabs.currentIndex(),0)
        n,a,q,t,l,r=queries(m)
        d.seed.setText("2^10")
        d.live.next_sample()
        self.sample()
        table=d.builder.table
        index=table.model().index(0,1)
        table.setCurrentIndex(index)
        table.edit(index)
        line=table.findChild(QLineEdit)
        line.selectAll()
        QTest.keyClicks(line,"size")
        QTest.keyClick(line,Qt.Key_Return)
        APP.processEvents()
        self.assertEqual(m.get(a)["length"],"size")
        d.builder.undo.click()
        self.assertEqual(m.get(a)["length"],"n")
        d.builder.redo.click()
        d.live.pick(1)
        self.assertEqual(m.selected,a)
        args=d.config(),len(m.past),m.selected
        for i in range(12):
            d.builder.tabs.setCurrentIndex(i%2)
            APP.processEvents()
        self.assertEqual((d.config(),len(m.past),m.selected),args)
        graph=d.builder.graph
        self.assertEqual(len(graph.wires),5)
        graph.nodes[a].setPos(QPointF(100,20))
        self.assertEqual(d.config(),args[0])
        graph.arrange()
        graph.fit()
        before=self.sample()
        m.edit(a,"length","bad")
        self.assertIn("Mẫu cũ",d.live.info.text())
        self.assertEqual(d.live.text.toPlainText(),before)
        m.history()
        self.sample()
        d.reject()
        self.dialog()
        self.assertEqual(self.d.builder.tabs.currentIndex(),1)
        self.assertEqual(self.d.config(),args[0])

    def test_join_matrix_graph_tree_variants_repeat(self):
        m=self.m
        m.replace([dict(name="n",type="int",min=4,max=4),
                   dict(name="c",type="int",min=3,max=3,join_previous=True),
                   dict(new_field("matrix","a"),rows="n",cols="c")],{})
        lines=self.sample().splitlines()
        self.assertEqual(lines[0],"4 3")
        self.assertEqual(len(lines),5)
        self.assertEqual(len(lines[1].split()),3)
        self.d.live.pick(0)
        self.assertEqual(m.selected,m.rows[1]["_id"])
        for kind in ("tree","graph"):
            m.add(kind)
            m.edit(m.selected,"weight",dict(min=2,max=4))
            self.assertTrue(all(len(row.split())==3 for row in self.sample().splitlines()[-4:]))
        m.replace([dict(name="T",type="int",min=2,max=2),
                   dict(new_field("repeat","cases"),count="T")],{})
        m.add_child(m.rows[1]["_id"],"records")
        uid=m.selected
        m.prefix(uid,0,"1")
        m.add_variant(uid)
        m.add_variant(uid)
        m.add_child(uid,"int",2)
        m.add_child(uid,"int",2)
        m.edit(uid,"count",20)
        self.d.live.next_sample()
        rows=self.sample().splitlines()
        self.assertEqual(len(rows),43)
        self.assertEqual({int(x.split()[0]) for x in rows if " " in x},{1,2,3})
        m.remove_variant(uid,2)
        self.assertEqual(len(m.get(uid)["variants"]),2)

    def test_save_close_reopen_real_output_and_validator(self):
        d=self.d
        n,a,*_=queries(self.m)
        self.m.edit(a,"rules",[dict(op="even",rhs="2"),dict(op="sum=",rhs="2*n")])
        d.strategy.setCurrentIndex(d.strategy.findData("edge"))
        self.editor.draft.set_reference("python","input(); print(sum(map(int,input().split())))")
        self.editor.mark_modified()
        d.validator=dict(language="python",source=(
            "n=int(input()); assert len(input().split())==n\n"
            "for _ in range(int(input())):\n"
            " l,r=map(int,input().split()); assert 1<=l<=r<=n\n"))
        d.validator_enabled.setChecked(True)
        d.total_count.setValue(3)
        config=d.config()
        sample=self.sample()
        d.create_button.click()
        wait_for(lambda:not d.isVisible() or (not self.editor.busy and d.message.text() and not d._auto_request),seconds=35)
        self.assertEqual(len(self.editor.draft.tests),3,d.message.text())
        self.assertEqual(self.editor.draft.tests[0]["input"],sample)
        for test in self.editor.draft.tests:
            values=list(map(int,test["input"].splitlines()[1].split()))
            self.assertEqual(int(test["answer"]),sum(values))
            self.assertEqual(sum(values),2*len(values))
            self.assertTrue(all(x%2==0 for x in values))
        path=self.root/"queries.magide.json"
        self.assertTrue(self.win.save_document(path))
        self.win.close_tab(self.win.tabs.indexOf(self.editor))
        self.win.open_problem_editor(path)
        self.editor=self.win.editor
        self.dialog()
        self.assertEqual(self.d.config(),config)
        self.assertEqual(len(self.editor.draft.tests),3)

    def test_limits_and_themes(self):
        self.m.replace([new_field("int",f"x{i}") for i in range(63)] +
                        [dict(new_field("array","a"),length=100000)],{})
        self.assertLessEqual(len(self.sample().encode()),4096)
        self.assertIn("rút gọn",self.d.live.info.text())
        self.d.builder.tabs.setCurrentIndex(1)
        self.assertEqual(len(self.d.builder.graph.nodes),64)
        for theme in ("light","dark"):
            apply_theme(APP,theme)
            self.d.builder.graph.fit()
            APP.processEvents()
            self.assertFalse(self.d.grab().isNull())

    def test_resume_invalid_draft(self):
        m=self.m
        ids=queries(m)
        m.edit(ids[1],"length","n +")
        self.d.reject()
        settings=self.editor.draft.payload["generator_settings"]
        self.assertIn("input_draft",settings)
        self.assertEqual(len(settings["nocode"]["fields"]),2)
        self.dialog()
        self.assertEqual(self.m.get(ids[1])["length"],"n +")
        self.m.edit(ids[1],"length","n")
        self.assertNotIn("input_draft",self.d.settings_snapshot())

    def test_rule_editor_references_and_edge_plan(self):
        from apps.desktop.input_rules import RuleDialog
        d,m=self.d,self.m
        n,a,q,t,l,r=queries(m)
        m.select(a)
        editor=RuleDialog(m,d)
        editor.add(a)
        editor.add(r)
        editor.add(q)
        editor.show()
        QTest.qWait(90)
        for i,(op,text) in enumerate([("even",""),("sum=","2*n"),(">=","l"),("<=","n * 10")]):
            box=editor.grid.cellWidget(i,2)
            box.setCurrentIndex(box.findData(op))
            if text:editor.grid.cellWidget(i,3).setEditText(text)
        editor.grid.cellWidget(3,1).setText("q * n")
        if os.getenv("MAGIDE_CAPTURE_INPUT"):
            APP.processEvents()
            editor.grab().save(str(Path(os.environ["MAGIDE_CAPTURE_INPUT"])/"input-rules.png"))
        editor.accept()
        self.assertTrue(editor.result(),editor.error.text())
        m.edit(n,"name","length")
        self.assertEqual(m.get(a)["rules"][1]["rhs"],"2*length")
        self.assertEqual(m.get(q)["rules"][0]["lhs"],"q * length")
        m.select(l)
        self.assertFalse(m.move(1))
        d.strategy.setCurrentIndex(d.strategy.findData("edge"))
        self.assertEqual(d.config()["groups"][0]["pattern"],"edge")
        rows=self.sample().splitlines()
        values=list(map(int,rows[1].split()))
        self.assertTrue(all(x%2==0 for x in values))
        self.assertEqual(sum(values),2*int(rows[0]))
        d.reject()
        self.dialog()
        self.assertEqual(self.m.get(a)["rules"],m.get(a)["rules"])
        self.assertEqual(self.d.strategy.currentData(),"edge")
        self.assertEqual(self.sample().splitlines(),rows)

    def test_screenshots(self):
        if not os.getenv("MAGIDE_CAPTURE_INPUT"):
            return
        d=self.d
        ids=queries(self.m)
        self.m.select(ids[1])
        d.live.next_sample()
        self.sample()
        for i,theme in enumerate(("light","dark")):
            apply_theme(APP,theme)
            d.builder.tabs.setCurrentIndex(i)
            for w,h in ((1300,870),(910,490),(1092,575),(1280,706)):
                d.resize(w,h)
                QTest.qWait(120)
                if i:
                    d.builder.graph.fit()
                APP.processEvents()
                target=Path(os.environ["MAGIDE_CAPTURE_INPUT"])/f"input-{theme}-{w}.png"
                self.assertTrue(d.grab().save(str(target)))


if __name__=="__main__":
    unittest.main(verbosity=2)
