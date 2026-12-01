"""Wheel fairness/geometry, real Qt interaction and local audio assets; no network."""
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.bay_mo.controller import PetController
from apps.bay_mo.model import THEMES
from apps.bay_mo.wheel import WheelDialog
from apps.bay_mo.wheel_model import MAX_ITEMS, NUMBER_LIMIT, ExhaustedPool, WheelPool

APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
APP.setStyle("Fusion")
ERRORS = []
sys.excepthook = lambda kind, error, tb: ERRORS.append(error)


class PoolTests(unittest.TestCase):
    def test_signed_inclusive_singleton_and_large_ranges(self):
        for low, high in [(-8, 7), (0, 0), (-NUMBER_LIMIT, NUMBER_LIMIT), (9, 9)]:
            pool = WheelPool(low=low, high=high)
            self.assertEqual(pool.value(0), str(low))
            self.assertEqual(pool.value(pool.count - 1), str(high))
            self.assertLessEqual(len(pool.sectors), 24)
            self.assertAlmostEqual(sum(s.span for s in pool.sectors), 360)
        for low, high in [(9, 1), (-NUMBER_LIMIT - 1, 4), (2, NUMBER_LIMIT + 1)]:
            with self.assertRaises(ValueError):
                WheelPool(low=low, high=high)

    def test_paste_separators_blank_lines_unicode_and_exact_duplicates(self):
        pool = WheelPool.from_text("  Mây\n\nMo; Trà sữa, Mây\r\n<b>Ăn ngon</b> ")
        self.assertEqual(pool.items, ("Mây", "Mo", "Trà sữa", "<b>Ăn ngon</b>"))
        self.assertEqual(pool.duplicates, 1)

    def test_invalid_pools_are_rejected_without_silent_truncation(self):
        for text in ("", " ; , \n", "A" * 161 + "\nB", "\n".join(map(str, range(MAX_ITEMS + 1)))):
            with self.assertRaises(ValueError):
                WheelPool.from_text(text)
        self.assertEqual(WheelPool.from_text("\n".join(map(str, range(MAX_ITEMS)))).count, MAX_ITEMS)
        self.assertEqual(WheelPool.from_text("Mo\nMo").items, ("Mo",))

    def test_number_exclusions_keep_every_remaining_ticket_fair_and_bounded(self):
        for low, high, excluded in [(-5, 5, [-5, -4, 0, 2, 5]), (1, 7, [2, 3, 4, 7]), (1, 1, [])]:
            pool = WheelPool(low=low, high=high, excluded=excluded)
            self.assertEqual([int(pool.value(i)) for i in range(pool.count)],
                             [n for n in range(low, high + 1) if n not in excluded])
            self.assertAlmostEqual(sum(s.span for s in pool.sectors), 360)
        pool = WheelPool(low=-NUMBER_LIMIT, high=NUMBER_LIMIT, excluded=[-NUMBER_LIMIT, 0, NUMBER_LIMIT])
        self.assertEqual(pool.value(0), str(-NUMBER_LIMIT + 1))
        self.assertEqual(pool.value(pool.count - 1), str(NUMBER_LIMIT - 1))
        self.assertEqual(pool.count, 2 * NUMBER_LIMIT - 2)
        self.assertLessEqual(len(pool.sectors), 24)
        with self.assertRaises(ExhaustedPool):
            WheelPool(low=1, high=2, excluded=[1, 2])

    def test_every_ticket_can_win_and_pointer_matches_with_wraparound(self):
        class FixedRandom:
            def __init__(self, ticket): self.ticket = ticket
            def randrange(self, count):
                self.count = count
                return self.ticket
            def uniform(self, low, high): return low
        for pool in (WheelPool(low=-11, high=11), WheelPool(low=-100, high=100),
                     WheelPool.from_text("\n".join(f"Mục {i}" for i in range(73)))):
            for ticket in range(pool.count):
                rng = FixedRandom(ticket)
                selected, sector, target = pool.draw(338.7, rng)
                self.assertEqual(rng.count, pool.count)
                self.assertEqual(selected, ticket)
                self.assertEqual(pool.sector_at(target), sector)
                self.assertEqual(pool.sector_at(target % 360), pool.sector_for(ticket))
                self.assertGreater(target, 338.7 + 360 * 6)
        huge = WheelPool(low=-NUMBER_LIMIT, high=NUMBER_LIMIT)
        rng = random.Random(21)
        for _ in range(1000):
            ticket, sector, angle = huge.draw(rng.uniform(0, 360), rng)
            self.assertEqual(huge.sector_at(angle), sector)
            self.assertEqual(huge.sector_for(ticket), sector)

    def test_group_areas_preserve_ticket_proportions(self):
        for count in (25, 73, 500):
            pool = WheelPool(low=1, high=count)
            self.assertEqual(sum(s.count for s in pool.sectors), count)
            for sector in pool.sectors:
                self.assertAlmostEqual(sector.span / 360, sector.count / count)

    def test_original_pcm_effects_exist_and_are_not_clipped(self):
        import struct
        for name in ("tick", "start", "win"):
            with wave.open(str(ROOT / f"apps/bay_mo/assets/sounds/wheel-{name}.wav")) as sound:
                self.assertEqual((sound.getnchannels(), sound.getsampwidth(), sound.getframerate()), (1, 2, 44100))
                samples = struct.unpack("<" + "h" * sound.getnframes(), sound.readframes(sound.getnframes()))
                self.assertGreater(max(samples), 1000)
                self.assertLess(max(abs(v) for v in samples), 32767)


class WheelUITests(unittest.TestCase):
    def setUp(self):
        ERRORS.clear()
        self.tmp = tempfile.TemporaryDirectory(prefix="baymo-wheel-")
        settings = QSettings(str(Path(self.tmp.name) / "prefs.ini"), QSettings.Format.IniFormat)
        self.c = PetController(APP, settings=settings, test_mode=True)
        self.c.show_wheel()
        self.w = self.c.panel
        APP.processEvents()

    def tearDown(self):
        self.c.shutdown()
        APP.processEvents()
        self.tmp.cleanup()
        self.assertFalse(ERRORS, str(ERRORS))

    def finish(self):
        target = self.w.pending[2]
        self.w.canvas.animation.setCurrentTime(self.w.canvas.animation.duration())
        APP.processEvents()
        self.assertAlmostEqual(self.w.canvas.angle, target % 360)
        self.assertEqual(self.w.canvas.winner, self.w.draw_pool.sector_at(target))

    def test_real_paste_and_immediate_click_draw_frozen_pool(self):
        w = self.w
        w.set_mode(1)
        w.editor.setPlainText("Mây\nMo\n<b>Trà sữa</b>")
        QTest.mouseClick(w.spin_button, Qt.MouseButton.LeftButton)
        expected = w.pending_value
        self.assertTrue(w.canvas.busy)
        self.assertFalse(w.pages.isEnabled())
        self.assertFalse(w.mode_buttons[0].isEnabled())
        w.spin()
        self.assertEqual(w.pending_value, expected)
        self.finish()
        self.assertIn(w.result, ("Mây", "Mo", "<b>Trà sữa</b>"))
        self.assertEqual(w.result_label.text(), expected)
        self.assertEqual(w.result_label.textFormat(), Qt.TextFormat.PlainText)
        self.assertEqual(w.canvas.winner, w.draw_pool.sector_for(w.draw_pool.items.index(expected)))
        w.copy_result()
        self.assertEqual(APP.clipboard().text(), expected)
        self.assertTrue(w.pages.isEnabled())
        self.assertNotIn(expected, w.pool.items)
        self.assertNotIn(expected, w.editor.toPlainText().splitlines())

    def test_invalid_to_valid_and_pending_spinbox_edits(self):
        w = self.w
        w.low.setValue(101)
        self.assertFalse(w.spin_button.isEnabled())
        self.assertTrue(w.error.text())
        w.high.lineEdit().setText("121")
        w.spin()
        self.assertEqual(w.draw_pool.high, 121)
        self.finish()
        self.assertTrue(101 <= int(w.result) <= 121)
        w.set_mode(1)
        self.assertFalse(w.spin_button.isEnabled())
        w.editor.setPlainText(" ; \n")
        w.spin()
        self.assertFalse(w.canvas.busy)
        self.assertTrue(w.error.text())

    def test_number_results_are_removed_until_exhausted_then_new_bounds_reset(self):
        w = self.w
        w.low.setValue(-2)
        w.high.setValue(0)
        results = []
        for i in range(3):
            w.spin()
            self.finish()
            results.append(int(w.result))
            self.assertEqual(w.draw_count, i + 1)
        self.assertEqual(sorted(results), [-2, -1, 0])
        self.assertFalse(w.spin_button.isEnabled())
        self.assertFalse(w.canvas.hub.isEnabled())
        self.assertIsNone(w.pool)
        self.assertTrue(w.copy_button.isVisible())
        self.assertEqual(w.result_label.text(), str(results[-1]))
        w.high.setValue(1)
        self.assertTrue(w.spin_button.isEnabled())
        self.assertEqual(w.pool.count, 4)
        self.assertFalse(w.number_excluded)

    def test_group_winners_remove_duplicates_and_final_singleton_can_be_drawn(self):
        w = self.w
        w.set_mode(1)
        w.editor.setPlainText("Mây,Mo; Mây\nTrà sữa\nMo")
        results = []
        for remaining in (2, 1, 0):
            w.spin()
            self.finish()
            results.append(w.result)
            self.assertNotIn(w.result, w.editor.toPlainText().splitlines())
            self.assertEqual(w.pool.count if w.pool else 0, remaining)
            self.assertEqual(w.result_label.text(), w.result)
        self.assertEqual(set(results), {"Mây", "Mo", "Trà sữa"})
        self.assertEqual(len(set(results)), len(results))
        self.assertFalse(w.spin_button.isEnabled())
        self.assertFalse(w.error.text())
        self.assertIn("Đã quay hết", w.summary.text())
        w.spin()
        self.assertEqual(w.draw_count, 3)
        w.editor.setPlainText("Mới\nKhác")
        self.assertTrue(w.spin_button.isEnabled())
        self.assertEqual(w.pool.count, 2)

    def test_number_removals_survive_mode_switch_and_reopen_and_cancel_is_not_draw(self):
        w = self.w
        w.low.setValue(1)
        w.high.setValue(3)
        w.spin()
        self.finish()
        winner = int(w.result)
        w.set_mode(1)
        w.set_mode(0)
        self.assertEqual(w.pool.count, 2)
        self.c.close_panel()
        self.c.show_wheel()
        reopened = self.c.panel
        self.assertEqual(reopened.pool.count, 2)
        self.assertIn(winner, reopened.number_excluded)
        reopened.spin()
        self.c.close_panel()
        self.c.show_wheel()
        self.assertEqual(self.c.panel.pool.count, 2)
        self.assertEqual(self.c.panel.number_excluded, {winner})

    def test_actual_animation_travels_and_lands_on_every_selected_wedge(self):
        w = self.w
        w.set_mode(1)
        for ticket in range(6):
            w.editor.setPlainText("A\nB\nC\nD\nE\nF")
            def draw(pool, current, rng=None):
                return ticket, ticket, current + 2520 + ((-(ticket + .5) * 60 - current) % 360)
            with patch.object(WheelPool, "draw", draw):
                w.spin()
            w.canvas.animation.setCurrentTime(2000)
            self.assertGreater(w.canvas.angle, 100)
            self.finish()
            self.assertEqual(w.canvas.winner, ticket)

    def test_close_during_spin_stops_timers_audio_and_remembers_session_input(self):
        w = self.w
        w.set_mode(1)
        w.editor.setPlainText("Đi dạo\nXem phim")
        w.sound_button.setChecked(False)
        with patch.object(w.sound, "stop") as stop:
            w.spin()
            self.c.close_panel()
            self.assertTrue(w.disposed)
            self.assertFalse(w.canvas.timer.isActive())
            self.assertFalse(w.canvas.busy)
            stop.assert_called()
        self.c.show_wheel()
        reopened = self.c.panel
        self.assertEqual(reopened.mode, 1)
        self.assertEqual(reopened.editor.toPlainText(), "Đi dạo\nXem phim")
        self.assertFalse(reopened.sound_button.isChecked())
        self.assertIsNone(reopened.result)

    def test_reduced_motion_does_not_start_confetti_or_notch_sounds(self):
        self.c.preferences["reduced_motion"] = True
        with patch.object(self.w.sound, "play") as play:
            self.w.spin()
            self.assertLessEqual(self.w.canvas.animation.duration(), 300)
            self.finish()
            self.assertFalse(self.w.canvas.timer.isActive())
            self.assertIsNone(self.w.canvas.party_started)
            self.assertNotIn(("tick",), [call.args for call in play.call_args_list])

    def test_exclusive_panel_all_entry_points_and_shutdown(self):
        w = self.w
        self.c.show_wheel()
        self.assertIs(self.c.panel, w)
        self.assertTrue(any("Vòng quay" in a.text() for a in self.c.menu.actions()))
        pet_menu = self.c.pet.context_menu()
        self.assertTrue(any("Vòng quay" in a.text() for a in pet_menu.actions()))
        self.c.show_chat()
        self.assertIsNone(self.c.panel)
        self.assertTrue(w.disposed)
        self.c.chat.wheel_requested.emit()
        self.assertIsInstance(self.c.panel, WheelDialog)
        self.assertFalse(self.c.chat.isVisible())
        self.c.panel.spin()
        canvas = self.c.panel.canvas
        self.c.shutdown()
        self.assertFalse(canvas.timer.isActive())

    def test_all_themes_render_grouped_large_and_long_labels_at_small_width(self):
        self.c.close_panel()
        for theme in THEMES:
            self.c.preferences["theme"] = theme
            self.c.show_wheel()
            w = self.c.panel
            w.resize(410, 640)
            w.set_mode(1)
            w.editor.setPlainText("Mây " * 39 + "\n" + "\n".join(f"Chọn {i}" for i in range(35)))
            w.refresh()
            APP.processEvents()
            image = w.grab().toImage()
            self.assertFalse(image.isNull())
            self.assertLessEqual(w.controls.width(), w.width())
            w.spin()
            w.canvas.animation.setCurrentTime(w.canvas.animation.duration())
            APP.processEvents()
            self.assertIsNotNone(w.result)
            self.assertFalse(w.grab().isNull())
            self.c.close_panel()


if __name__ == "__main__":
    unittest.main(verbosity=2)
