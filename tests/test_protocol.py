"""Protocol tests — plain unittest, no Home Assistant needed.

Run:  python3 -I tests/test_protocol.py
"""
import importlib.util
import pathlib
import sys
import unittest
from datetime import datetime, time, timezone

PKG = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "pet_piano"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


protocol = _load("protocol")
feeding = _load("feeding")

# Real captures from the author's device (wall powered, 12 portions, Normal mode)
REAL = {"c1": 0x00833FD0, "c4": 0x294B2711, "c2": 0x6965C3AB, "c3": 0x00163998}


class DecodeRealCapture(unittest.TestCase):
    def setUp(self):
        self.s = protocol.decode_state(REAL, timezone.utc)

    def test_char1(self):
        self.assertEqual(self.s.device_portions, 12)
        self.assertEqual(self.s.max_portions, 255)
        self.assertEqual(self.s.volume, 2)
        self.assertEqual(self.s.mode, protocol.MODE_NORMAL)
        self.assertFalse(self.s.motor_jam)

    def test_char4(self):
        self.assertEqual((self.s.birth_year, self.s.birth_month, self.s.birth_day), (19, 8, 17))
        self.assertEqual(self.s.meal_size, {1: 5, 2: 5, 3: 5})

    def test_char2(self):
        self.assertEqual(self.s.rtc, datetime(2026, 5, 18, 12, 14, 43, tzinfo=timezone.utc))

    def test_char3(self):
        self.assertEqual(self.s.meal_time[1], time(6, 0))
        self.assertEqual(self.s.meal_time[3], time(18, 0))
        self.assertFalse(self.s.battery_powered)


class RoundTrip(unittest.TestCase):
    def test_every_field_isolated(self):
        fields = [v for k, v in vars(protocol).items() if isinstance(v, protocol.Field)]
        for f in fields:
            for val in (0, f.max):
                word = protocol.set_field(0xFFFFFFFF if val == 0 else 0, f, val)
                self.assertEqual(protocol.get_field(word, f), val)
                other = word & ~f.mask
                self.assertEqual(other, 0xFFFFFFFF & ~f.mask if val == 0 else 0)

    def test_no_overlap_within_characteristic(self):
        groups = {"C1": [], "C2": [], "C3": [], "C4": []}
        for k, v in vars(protocol).items():
            if isinstance(v, protocol.Field):
                groups[k[:2]].append((k, v.mask))
        for name, items in groups.items():
            seen = 0
            for k, m in items:
                self.assertEqual(seen & m, 0, f"{name}: {k} overlaps")
                seen |= m

    def test_clamp(self):
        self.assertEqual(protocol.get_field(protocol.set_field(0, protocol.C1_VOLUME, 99), protocol.C1_VOLUME), 7)

    def test_bytes_big_endian(self):
        self.assertEqual(protocol.int_to_bytes(0x01020304), b"\x01\x02\x03\x04")
        self.assertEqual(protocol.bytes_to_int(b"\x01\x02\x03\x04"), 0x01020304)

    def test_meal_time_roundtrip(self):
        for h in range(24):
            for q in range(4):
                t = time(h, protocol.QUARTERS[q])
                qi, h12, pm = protocol.meal_time_fields(t)
                w = protocol.set_field(0, protocol.MEALS[2].minute, qi)
                w = protocol.set_field(w, protocol.MEALS[2].hour, h12)
                w = protocol.set_field(w, protocol.MEALS[2].pm, pm)
                s = protocol.decode_state({"c1": 0, "c2": 0, "c3": w, "c4": 0})
                self.assertEqual(s.meal_time[2], t)

    def test_rtc_hour12(self):
        self.assertEqual(protocol.hour24_to_12(0), (12, 0))
        self.assertEqual(protocol.hour24_to_12(12), (12, 1))
        self.assertEqual(protocol.hour24_to_12(23), (11, 1))

    def test_unset_clock_is_none(self):
        self.assertIsNone(protocol.decode_rtc(0, None))


class Tracker(unittest.TestCase):
    def t(self, h, d=1):
        return datetime(2026, 5, d, h, 0)

    def test_baseline_then_deltas(self):
        tr = feeding.FeedingTracker()
        self.assertEqual(tr.update(3, self.t(8)), 0)
        self.assertEqual(tr.update(3, self.t(9)), 0)
        self.assertEqual(tr.update(5, self.t(10)), 2)
        self.assertEqual((tr.today, tr.total, tr.last_fed), (5, 5, self.t(10)))

    def test_device_reset_counts_new_value(self):
        tr = feeding.FeedingTracker()
        tr.update(9, self.t(22))
        self.assertEqual(tr.update(2, self.t(7, 2)), 2)
        self.assertEqual((tr.today, tr.total), (2, 11))

    def test_midnight_rollover_without_device_reset(self):
        tr = feeding.FeedingTracker()
        tr.update(4, self.t(20))
        tr.update(4, self.t(1, 2))
        self.assertEqual(tr.today, 0)
        self.assertEqual(tr.update(5, self.t(8, 2)), 1)
        self.assertEqual((tr.today, tr.total), (1, 5))

    def test_persistence(self):
        tr = feeding.FeedingTracker()
        tr.update(1, self.t(8))
        tr.update(2, self.t(9))
        tr2 = feeding.FeedingTracker(tr.as_dict())
        self.assertEqual(tr2.update(4, self.t(10)), 2)
        self.assertEqual(tr2.total, 4)


if __name__ == "__main__":
    unittest.main()
