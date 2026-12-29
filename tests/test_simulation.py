"""Tests for the telemetry format, replay, calculations and events. No model needed."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.context.telemetry import describe_snapshot
from backend.app.main import SCENARIO_DIR
from backend.app.simulation.analysis import analyse_span, heading_difference, total_turn
from backend.app.simulation.events import detect_events
from backend.app.simulation.scenario import (
    KEYS, ScenarioError, load_scenario, load_scenarios, parse_scenario,
)
from backend.app.simulation.state import PositionError, take_snapshot


def make_data(rows, basis="synthetic_time", **changes):
    """A scenario file. Each row is (time, altitude, airspeed, vertical speed, heading)."""
    return {
        "format_version": 1, "id": "test", "title": "Test", "origin": "synthetic",
        "partition": "development", "aircraft_type": "Test", "time_basis": basis,
        "source": {"dataset": "Test", "licence": "None", "attribution": "Test",
                   "flight_id": "test", "duplicate_group": "test"},
        "columns": ["time_s", *KEYS],
        "rows": [[t, alt, ias, vs, 0.0, 0.0, hdg] for t, alt, ias, vs, hdg in rows], **changes,
    }


def climb(count=80, basis="synthetic_time"):
    return make_data([(float(i) if basis != "index_only" else None, 1000 + 10 * i, 90, 600, 90)
                      for i in range(count)], basis)


def change(span, key):
    return next(c for c in span.changes if c.variable == key)


class FormatTests(unittest.TestCase):
    def assert_rejected(self, data, text):
        with self.assertRaisesRegex(ScenarioError, text):
            parse_scenario(data)

    def test_times_must_be_valid_and_increase(self):
        self.assert_rejected(make_data([(0.0, 1, 1, 1, 1), (0.0, 1, 1, 1, 1)]), "does not increase")
        self.assert_rejected(make_data([(5.0, 1, 1, 1, 1), (2.0, 1, 1, 1, 1)]), "does not increase")
        self.assert_rejected(make_data([(None, 1, 1, 1, 1)]), "no valid time")

    def test_index_only_source_cannot_have_times(self):
        self.assert_rejected(make_data([(0.0, 1, 1, 1, 1)], "index_only"), "source has none")

    def test_implausible_values_are_rejected_but_missing_ones_are_kept(self):
        self.assert_rejected(make_data([(0.0, 1000, 90, 0, 400)]), "heading_deg is not plausible")
        self.assert_rejected(make_data([(0.0, float("nan"), 90, 0, 1)]), "altitude_ft is not")
        scenario = parse_scenario(make_data([(0.0, 1000, None, 0, 1)]))
        self.assertIsNone(scenario.observations[0].values["airspeed_kt"])

    def test_provenance_and_modifications_are_required(self):
        data = climb(3)
        del data["source"]["licence"]
        self.assert_rejected(data, "licence is missing")
        self.assert_rejected({**climb(3), "origin": "modified_recording"}, "must list its changes")

    def test_a_held_value_must_repeat_the_old_one(self):
        rows = [(0.0, 1000, 90, 0, 90), (1.0, 1010, 90, 0, 90)]
        parse_scenario(make_data(rows, last_updated={"1": {"heading_deg": 0}}))
        self.assert_rejected(make_data(rows, last_updated={"1": {"altitude_ft": 0}}), "differs")
        self.assert_rejected(make_data(rows, last_updated={"1": {"heading_deg": 1}}), "invalid")

    def test_application_scenarios(self):
        scenarios = load_scenarios(SCENARIO_DIR)
        self.assertGreaterEqual(len(scenarios), 7)
        self.assertEqual({s.origin for s in scenarios.values()},
                         {"recorded_flight", "recorded_simulator", "synthetic",
                          "modified_recording"})

    def test_a_held_out_scenario_cannot_be_loaded_by_the_application(self):
        data = json.loads((SCENARIO_DIR / "climb-level-off.json").read_text("utf-8"))
        with TemporaryDirectory() as folder:
            (Path(folder) / "climb-level-off.json").write_text(
                json.dumps(data | {"partition": "held_out"}), "utf-8")
            with self.assertRaisesRegex(ScenarioError, "held_out partition"):
                load_scenarios(Path(folder))


class CalculationTests(unittest.TestCase):
    def test_heading_difference_wraps_around(self):
        for start, end, expected in ((350, 10, 20), (10, 350, -20), (0, 360, 0), (90, 270, 180),
                                     (359, 0, 1), (180, 181, 1), (1, 182, -179)):
            self.assertEqual(heading_difference(start, end), expected, (start, end))

    def test_long_turn_is_added_up(self):
        self.assertEqual(total_turn([0, 80, 160, 240, 320]), 320)
        self.assertEqual(total_turn([20, 300, 220]), -160)
        self.assertIsNone(total_turn([0, 170]))  # could be either way

    def span(self, *rows, basis="synthetic_time", **changes):
        return analyse_span(parse_scenario(make_data(rows, basis, **changes)).observations)

    def test_change_time_and_rate(self):
        span = self.span((0.0, 1000, 90, 600, 350), (20.0, 1200, 85, 600, 10))
        self.assertEqual((span.elapsed_s, span.average_altitude_rate_fpm), (20, 600))
        self.assertEqual(change(span, "airspeed_kt").difference, -5)
        self.assertEqual(change(span, "airspeed_kt").direction, "decrease")
        self.assertEqual(change(span, "heading_deg").direction, "right")

    def test_irregular_times_are_used_as_recorded(self):
        span = self.span((0.0, 1000, 90, 0, 0), (1.0, 1010, 90, 0, 0), (4.0, 1040, 90, 0, 0))
        self.assertEqual((span.elapsed_s, span.longest_gap_s), (4, 3))
        self.assertEqual(span.average_altitude_rate_fpm, 600)

    def test_no_time_gives_no_rate(self):
        span = self.span((None, 1000, 90, 0, 0), (None, 1200, 90, 0, 0), basis="index_only")
        self.assertEqual(change(span, "altitude_ft").difference, 200)
        self.assertIsNone(span.elapsed_s)
        self.assertIsNone(span.average_altitude_rate_fpm)

    def test_missing_and_old_values_are_not_calculated(self):
        span = self.span((0.0, None, 90, 0, 90), (1.0, 1000, None, 0, 90),
                         last_updated={"1": {"heading_deg": 0}})
        self.assertEqual(change(span, "altitude_ft").reason, "earlier value not available")
        self.assertEqual(change(span, "airspeed_kt").reason, "current value not available")
        self.assertEqual(change(span, "heading_deg").reason, "current value was not refreshed")
        self.assertIsNone(span.average_altitude_rate_fpm)


class ReplayTests(unittest.TestCase):
    def test_same_position_gives_same_state(self):
        scenario = parse_scenario(climb())
        self.assertEqual(take_snapshot(scenario, 40), take_snapshot(scenario, 40))

    def test_no_future_information(self):
        """Changing everything after the position must not change the state."""
        original = climb()
        changed = copy.deepcopy(original)
        for row in changed["rows"][41:]:
            row[1:] = [9999, 200, -5000, -40, 60, 270]
        a, b = (take_snapshot(parse_scenario(d), 40) for d in (original, changed))
        self.assertEqual(a, b)
        self.assertLessEqual(max(o.index for o in (*a.history, a.current)), 40)

    def test_real_scenarios_do_not_leak_either(self):
        for scenario in load_scenarios(SCENARIO_DIR).values():
            for position in range(0, len(scenario.observations), 13):
                snapshot = take_snapshot(scenario, position)
                used = [*(o.index for o in snapshot.history), *(e.index for e in snapshot.events),
                        *(s.end_index for s in snapshot.spans)]
                self.assertLessEqual(max(used, default=0), position)

    def test_history_is_bounded(self):
        snapshot = take_snapshot(parse_scenario(climb()), 79)
        self.assertEqual([s.elapsed_s for s in snapshot.spans], [10, 30, 60])
        self.assertEqual(len(snapshot.history), 6)
        self.assertEqual(snapshot.history[0].index, 19)

    def test_start_of_the_replay(self):
        scenario = parse_scenario(climb())
        first = take_snapshot(scenario, 0)
        self.assertEqual((first.history, first.spans), ((), ()))
        self.assertEqual([s.elapsed_s for s in take_snapshot(scenario, 5).spans], [5])
        self.assertEqual([s.elapsed_s for s in take_snapshot(scenario, 20).spans], [10, 20])

    def test_position_outside_the_scenario(self):
        scenario = parse_scenario(climb(5))
        for position in (-1, 5):
            with self.assertRaises(PositionError):
                take_snapshot(scenario, position)


class EventTests(unittest.TestCase):
    def codes(self, data):
        return [e.code for e in detect_events(parse_scenario(data).observations)]

    def test_level_off_after_a_climb(self):
        rows = [(float(i), 1000 + 10 * min(i, 40), 90, 600 if i < 40 else 0, 90)
                for i in range(60)]
        events = detect_events(parse_scenario(make_data(rows)).observations)
        self.assertEqual([e.code for e in events], ["level_off"])
        self.assertTrue(40 < events[0].index <= 50)

    def test_no_event_in_steady_flight_or_climb(self):
        self.assertEqual(self.codes(climb()), [])
        self.assertEqual(self.codes(make_data([(float(i), 3000, 90, 0, 90) for i in range(60)])),
                         [])

    def test_opposite_vertical_speed(self):
        rows = [(None, 3000 - 10 * i, 90, 600, 90) for i in range(30)]
        self.assertEqual(self.codes(make_data(rows, "index_only")), ["opposite_vertical_speed"])
        rows[-1] = (None, 2710, 90, None, 90)
        self.assertEqual(self.codes(make_data(rows[-10:], "index_only")), [])  # value missing


class DescriptionTests(unittest.TestCase):
    def describe(self, data, position=None, history=True):
        scenario = parse_scenario(data)
        snapshot = take_snapshot(scenario, len(scenario.observations) - 1
                                 if position is None else position)
        return describe_snapshot(snapshot, {o.index: o for o in scenario.observations}, history)

    def test_current_state_only_contains_nothing_from_history(self):
        text = self.describe(climb(), history=False)
        self.assertIn("Altitude: 1790 ft", text)
        self.assertNotIn("Earlier", text)
        self.assertNotIn("Changes", text)

    def test_missing_and_old_values_are_stated_without_a_verdict(self):
        rows = [(float(i), 1000, 90 if i < 5 else None, 0, 90) for i in range(12)]
        text = self.describe(make_data(rows, last_updated={
            str(i): {"heading_deg": 3} for i in range(4, 12)}))
        self.assertIn("Indicated airspeed: not available", text)
        self.assertIn("Heading: 090 deg (last updated at time 3 s)", text)
        self.assertIn("heading not calculated (current value was not refreshed)", text)
        for word in ("stale", "conflict", "synthetic", "Test"):
            self.assertNotIn(word, text)

    def test_unknown_time_is_never_described_in_seconds(self):
        text = self.describe(climb(basis="index_only"))
        self.assertIn("The time between observations is not known.", text)
        self.assertNotRegex(text, r"\d s\b")
        self.assertNotIn("average rate", text)

    def test_events_titles_and_sources_never_reach_the_model(self):
        for path in SCENARIO_DIR.glob("*.json"):
            scenario = load_scenario(path)
            snapshot = take_snapshot(scenario, len(scenario.observations) - 1)
            text = describe_snapshot(snapshot, {o.index: o for o in scenario.observations}).lower()
            hidden = [scenario.title, scenario.id, scenario.aircraft_type,
                      scenario.source["dataset"], *(e.title for e in snapshot.events)]
            for value in hidden:
                self.assertNotIn(value.lower(), text)


if __name__ == "__main__":
    unittest.main()
