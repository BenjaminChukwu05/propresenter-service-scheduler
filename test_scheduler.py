import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import propresenter_scheduler as scheduler


class ScheduleTests(unittest.TestCase):
    def load(self, rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "schedule.csv"
            path.write_text("service,start,end,label\n" + rows, encoding="utf-8")
            return scheduler.load_schedule(path)

    def test_adjacent_items_are_allowed(self):
        result = self.load("First,07:00,07:15,Word\nFirst,07:15,07:20,Offering\n")
        self.assertEqual(len(result["First"]), 2)

    def test_overlap_across_services_is_rejected(self):
        with self.assertRaisesRegex(SystemExit, "Overlapping"):
            self.load("First,07:00,07:15,Word\nSecond,07:10,07:20,Prayer\n")

    def test_empty_label_is_rejected(self):
        with self.assertRaisesRegex(SystemExit, "must not be empty"):
            self.load("First,07:00,07:15,\n")

    def test_non_padded_hours_are_normalized(self):
        result = self.load("First,9:50,10:10,Word\n")
        self.assertEqual(result["First"][0][0], "09:50")

    def test_end_before_start_for_unordered_rows(self):
        rows = {"First": [("07:15", "07:20", "Offering"),
                          ("07:00", "07:15", "Word")]}
        with patch.object(scheduler, "SERVICES", rows):
            events = scheduler.build_events(date(2026, 12, 6))
        boundary = [description for when, description, _ in events
                    if when.strftime("%H:%M") == "07:15"]
        self.assertIn("END Word", boundary[0])
        self.assertIn("START Offering", boundary[1])

    def test_next_timer_does_not_cancel_time_up(self):
        rows = {"First": [("07:00", "07:15", "Word"),
                          ("07:15", "07:20", "Offering")]}
        with patch.object(scheduler, "SERVICES", rows), \
             patch.object(scheduler, "start_timer") as start, \
             patch.object(scheduler, "stop_flashing") as cancel, \
             patch.object(scheduler, "hide_stage_message") as hide:
            events = scheduler.build_events(date(2026, 12, 6))
            next(fn for _, desc, fn in events if "START Offering" in desc)()
            start.assert_called_once_with(300)
            cancel.assert_not_called()
            hide.assert_not_called()


class FlashTests(unittest.TestCase):
    def tearDown(self):
        scheduler.stop_flashing()

    def test_replacement_joins_previous_worker(self):
        shown = threading.Event()
        with patch.object(scheduler, "show_stage_message",
                          side_effect=lambda text: shown.set()), \
             patch.object(scheduler, "hide_stage_message"):
            scheduler.flash_message("old", 60)
            old = scheduler._flash_thread
            self.assertTrue(shown.wait(2))
            scheduler.flash_message("new", 0)
            self.assertFalse(old.is_alive())
            scheduler.wait_for_flashing()
            self.assertFalse(scheduler._flash_thread.is_alive())
            scheduler.stop_flashing()

    def test_finite_flash_clears_message(self):
        with patch.object(scheduler, "show_stage_message"), \
             patch.object(scheduler, "hide_stage_message") as hide:
            scheduler.flash_message("warning", 0)
            scheduler.wait_for_flashing()
            hide.assert_called_once()
            scheduler.stop_flashing()


if __name__ == "__main__":
    unittest.main()
