"""Variable declarations and Input placement, including real generated line boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

from test_m2 import APP, CORE, TOOLS, SLOT_ERRORS
from test_m1 import Peer
from PySide6.QtWidgets import QDialog
from apps.desktop.author_model import ProblemDraft
from apps.desktop.generation_model import check_references, defaults, layout_text, recipe_fields, scalar, variables_before
from apps.desktop.recipe_editor import NodeDialog, RecipeDialog


class VariableTests(unittest.TestCase):
    def setUp(self):
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close(); dialog.deleteLater()
        APP.processEvents()

    def dialog(self, kind="array", **options):
        fields, budgets = recipe_fields(kind, dict(defaults(), **options))
        dialog = RecipeDialog(fields, budgets); self.dialogs.append(dialog)
        return dialog

    def node(self, *args, **kwargs):
        dialog = NodeDialog(*args, **kwargs); self.dialogs.append(dialog)
        return dialog

    def test_variable_description_and_size_role_survive_edit_and_save(self):
        original = dict(scalar("n", 1, 40, size=True), description="Số học sinh", custom_metadata="keep")
        dialog = self.node(original, available={})
        self.assertIn("Số học sinh", dialog.summary.text())
        self.assertIn("Kích thước", dialog.summary.text())
        dialog.maximum.setText("60"); candidate = dialog.values()
        self.assertEqual(candidate["role"], "size"); self.assertEqual(candidate["custom_metadata"], "keep")
        self.assertEqual(original["max"], 40)
        draft = ProblemDraft(); draft.payload["generator_settings"]["nocode"]["fields"] = [candidate]
        saved = ProblemDraft.from_json(draft.serialize()).payload["generator_settings"]["nocode"]["fields"][0]
        self.assertEqual(saved, candidate)
        dialog.role.setCurrentIndex(0); self.assertNotIn("role", dialog.values())

    def test_array_length_reference_and_big_values_are_explained(self):
        dialog = self.node(dict(name="a", type="array", length="n", min="-1" + "0" * 100, max="1" + "0" * 100), available={"n": scalar("n", 1, 30)})
        self.assertIn("Dãy n phần tử", dialog.summary.text()); self.assertIn("a[n]", dialog.example.text())
        self.assertIn("n (", dialog.reference_hint.text())
        self.assertEqual(dialog.length.completer().model().stringList(), ["n"])
        dialog.length.setText("m"); dialog.accept()
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertIn("m", dialog.message.text())
        dialog.length.setText("n-1"); dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)

    def test_scopes_show_outer_and_previous_columns_but_no_future_or_sibling_variables(self):
        fields, _ = recipe_fields("queries", dict(defaults(), repeat=True))
        # t, cases {n, q, a, queries {1 p x; 2 l r}}
        self.assertEqual(set(variables_before(fields, (1, "fields", 3, "variants", 1, "fields", 1))), {"t", "n", "q", "l"})
        self.assertEqual(set(variables_before(fields, (1, "fields", 3, "variants", 0, "fields", 0))), {"t", "n", "q"})
        self.assertEqual(set(variables_before(fields, (2,))), {"t"})
        check_references(fields)
        fields.append(scalar("outside", 1, "n"))
        with self.assertRaisesRegex(ValueError, "outside.*n"):
            check_references(fields)

    def test_columns_are_always_on_one_line_and_use_left_column_bounds(self):
        dialog = self.node(scalar("r", "l", "n"), only_integer=True, available={"l": scalar("l", 1, "n"), "n": scalar("n", 1, 10)})
        self.assertFalse(dialog.placement.isEnabled()); self.assertIn("cột bên trái", dialog.example.text())
        self.assertEqual(dialog.values()["min"], "l")
        dialog.accept(); self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)

    def test_select_and_change_same_line_updates_template_without_changing_bounds(self):
        composer = self.dialog("matrix")
        composer.tree.setCurrentItem(composer.tree.topLevelItem(1))
        self.assertIn("r c", composer.layout_view.toPlainText()); self.assertTrue(composer.line_mode.isEnabled())
        before = deepcopy(composer.fields[1]); composer.line_mode.setCurrentIndex(0)
        self.assertTrue(composer.layout_view.toPlainText().startswith("r\nc\n"))
        self.assertEqual(composer.fields[1], dict(before, join_previous=False))
        composer.line_mode.setCurrentIndex(1); self.assertTrue(composer.layout_view.toPlainText().startswith("r c\n"))
        composer.tree.setCurrentItem(composer.tree.topLevelItem(0)); self.assertFalse(composer.line_mode.isEnabled())

    def test_add_inserts_after_selected_variable_or_at_root_end(self):
        composer = self.dialog()
        composer.tree.setCurrentItem(composer.tree.topLevelItem(0))
        observed = []
        def enter(dialog):
            observed.append(set(dialog.available)); dialog.name.setText("m" if len(observed) == 1 else "k")
            return QDialog.DialogCode.Accepted
        with patch.object(NodeDialog, "exec", new=enter):
            composer.add(); self.assertEqual([f["name"] for f in composer.fields], ["n", "m", "a"])
            composer.add(at_end=True); self.assertEqual([f["name"] for f in composer.fields], ["n", "m", "a", "k"])
        self.assertEqual(observed, [{"n"}, {"n", "m"}])

    def test_repeat_add_destination_and_cancel_preserve_original(self):
        fields, budgets = recipe_fields("array", dict(defaults(), repeat=True))
        original = deepcopy(fields); composer = RecipeDialog(fields, budgets); self.dialogs.append(composer)
        composer.tree.setCurrentItem(composer.tree.topLevelItem(1))
        self.assertIn("bên trong cases", composer.destination.text())
        def enter(dialog):
            self.assertEqual(set(dialog.available), {"t", "n"}); dialog.name.setText("k")
            return QDialog.DialogCode.Accepted
        with patch.object(NodeDialog, "exec", new=enter): composer.add()
        self.assertEqual(composer.fields[1]["fields"][-1]["name"], "k")
        composer.reject(); self.assertEqual(fields, original)

    def test_reordering_before_dependency_blocks_save_and_can_be_fixed(self):
        composer = self.dialog(); composer.tree.setCurrentItem(composer.tree.topLevelItem(1)); composer.move(-1)
        self.assertEqual(composer.current()[0], (0,)); self.assertIn("chưa có: n", composer.message.text())
        composer.accept(); self.assertNotEqual(composer.result(), QDialog.DialogCode.Accepted)
        composer.move(1); self.assertFalse(composer.message.text())
        composer.accept(); self.assertEqual(composer.result(), QDialog.DialogCode.Accepted)

    def test_small_window_keeps_composition_and_actions_visible(self):
        composer = self.dialog("tree_queries", repeat=True); composer.resize(900, 650); composer.show(); APP.processEvents()
        self.assertGreater(composer.layout_view.width(), 200)
        self.assertGreater(composer.tree.height(), 120)
        self.assertLess(composer.budget_summary.geometry().bottom(), composer.height())

    def test_moving_joined_number_to_start_does_not_join_previous_case_header(self):
        composer = self.dialog("matrix", repeat=True)
        composer.tree.setCurrentItem(composer.tree.topLevelItem(1).child(1)); composer.move(-1)
        self.assertEqual(composer.fields[1]["fields"][0]["name"], "c")
        self.assertFalse(composer.fields[1]["fields"][0]["join_previous"])
        self.assertIn("cases:\n    c\n    r", composer.layout_view.toPlainText())


class CorePlacementTests(unittest.TestCase):
    def test_declared_variables_generate_exact_lines_and_repeat_per_case(self):
        with tempfile.TemporaryDirectory(prefix="magide-m33-") as folder:
            peer = Peer([str(CORE)])
            try:
                for joined in (True, False):
                    fields = [scalar("t", 2, 2), dict(name="cases", type="repeat", count="t", fields=[
                        scalar("n", 4, 4, size=True), scalar("m", 3, 3, join=joined),
                        dict(name="a", type="array", length="n", min=2, max=2, description="Điểm số")])]
                    check_references(fields)
                    path = Path(folder) / (uuid.uuid4().hex + ".json")
                    config = dict(engine="structured-v1", fields=fields, seed=123, groups=[dict(id="r", pattern="random", count=2)])
                    request = peer.request("author", dict(mode="preview", config=config, tools=TOOLS, artifact_file=str(path), batch_id="b0001", reference=dict(language="python", source="print(0)")))
                    event, _ = peer.until(lambda e: e.get("request_id") == request and e.get("event") in ("finished", "failed"), seconds=30)
                    self.assertEqual(event["result"]["status"], "ok", event)
                    data = json.loads(path.read_text(encoding="utf-8"))
                    expected_case = ("4 3\n" if joined else "4\n3\n") + "2 2 2 2\n"
                    for test in data["tests"]: self.assertEqual(test["input"], "2\n" + expected_case * 2)
            finally:
                peer.request("shutdown"); peer.process.wait(timeout=5); peer.close()
                for stream in (peer.process.stdin, peer.process.stdout, peer.process.stderr): stream.close()


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
