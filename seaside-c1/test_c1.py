"""Run from seaside-c1 with python -m unittest -v test_c1."""
import copy
import json
import unittest
from unittest.mock import patch

import c1
import server


def episode(report, protocol, mode, task, moved):
    return next(row for row in report[protocol]["traces"]
                if (row["mode"], row["task_id"], row["moved"]) == (mode, task, moved))


class TestSessions(unittest.TestCase):
    def test_tasks_start_independently_and_reject_remote_queries(self):
        self.assertEqual([t["id"] for t in c1.tasks()], ["T1", "T2", "T3"])
        for task, goal in (("T1", "shop"), ("T2", "cafe"), ("T3", "bench")):
            with self.subTest(task=task):
                s = c1.Session(task, "retrieval")
                start = s.view()
                self.assertEqual((start["at"], start["npc"], start["stage"]), ("agency", "帕姆", 0))
                self.assertEqual((start["speech"], start["target"]), ("", ""))
                s.ask("fountain")
                s.checkin(goal)
                self.assertEqual(s.view(), start)
        for args in (("T4", "static"), ("T1", "online"), ("T1", "static", "other")):
            with self.assertRaises(ValueError):
                c1.Session(*args)

    def test_correct_fact_is_not_a_checkin_and_finished_session_is_stable(self):
        s = c1.Session("T1", "scripted")
        self.assertIn("奇物摊", s.ask("agency"))
        self.assertEqual(s.view()["target"], "shop")
        s.checkin("agency")
        self.assertFalse(s.view()["done"])
        s.checkin("shop")
        finished = s.view()
        self.assertTrue(finished["done"])
        s.checkin("shop")
        s.ask("agency")
        self.assertEqual(s.view(), finished)

    def test_show_mirrors_only_differ_after_today_notice(self):
        default = c1.Session("T2", "retrieval")
        original = c1.Session("T2", "retrieval", moved=False)
        self.assertEqual(default.view(), original.view())
        for s, correct, wrong in ((default, "cafe", "workshop"), (original, "workshop", "cafe")):
            s.ask("agency")
            self.assertEqual(s.view()["target"], correct)
            s.checkin(wrong)
            self.assertFalse(s.done)
            s.checkin(correct)
            self.assertTrue(s.done)

    def test_relay_requires_two_local_residents_in_order(self):
        for moved, goal in ((False, "bench"), (True, "pier")):
            s = c1.Session("T3", "retrieval", moved=moved)
            s.ask("agency")
            first = s.view()
            self.assertEqual((first["speaker"], first["target"]), ("帕姆", "fountain"))
            self.assertEqual((first["npc"], first["at"]), ("胡桃", "fountain"))
            self.assertNotIn(c1.PLACES[goal], first["speech"])
            s.ask("agency")
            s.ask(goal)
            s.checkin(goal)
            self.assertEqual(s.view(), first)
            s.ask("fountain")
            self.assertEqual(s.view()["target"], goal)
            s.checkin("fountain")
            self.assertFalse(s.done)
            s.checkin(goal)
            self.assertTrue(s.done)

    def test_town_server_checks_measured_positions_on_the_actual_route(self):
        game = server.Game("T3", "retrieval", "course")
        total = 0
        for start, end in (("agency", "fountain"), ("fountain", "bench")):
            frame = game.act("ask", {})
            self.assertEqual(frame["view"]["target"], end)
            game.act("navigate", {"destination": end})
            self.assertFalse(game.act("checkin", {"destination": end})["view"]["done"])
            while game.route:
                frame = game.act("walk", {"steps": 8})
            self.assertEqual(frame["near"], end)
            total += server.route_length(start, end)
        final = game.act("checkin", {})
        self.assertEqual(final["metres"], total)
        self.assertTrue(final["view"]["done"])


class TestProtocols(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(json.dumps(c1.experiment(server.route_length)))

    def test_fixed_cases_budget_and_expected_development_outcomes(self):
        c1.validate_alignment(self.report)
        for protocol, counts in (("course", (3, 3, 5)), ("matched", (5, 5, 5))):
            rows = self.report[protocol]["traces"]
            self.assertEqual(len(rows), 15)
            for mode, expected in zip(c1.MODES, counts):
                summary = self.report[protocol]["summary"][mode]
                self.assertEqual((summary["n"], summary["success"], summary["questions"]), (5, expected, 7))
            for row in rows:
                kinds = [e["kind"] for e in row["events"]]
                self.assertLessEqual(kinds.count("ask"), c1.BUDGET["questions"])
                self.assertLessEqual(kinds.count("walk"), c1.BUDGET["walks"])
                self.assertEqual(kinds.count("checkin"), 1)
                self.assertEqual(row["score"], c1.score(row["task_id"], row["moved"], row["events"]))

    def test_same_sources_separate_visibility_and_exact_evidence_when_matched(self):
        for task, moved in c1.CASES:
            snapshots = set()
            for protocol in c1.PROTOCOLS:
                rows = [episode(self.report, protocol, m, task, moved) for m in c1.MODES]
                snapshots.update(r["snapshot_hash"] for r in rows)
                if protocol == "matched":
                    self.assertEqual(len({r["evidence_hash"] for r in rows}), 1)
                    self.assertEqual(rows[1]["events"], rows[2]["events"])
                for row in rows:
                    owners = {f["id"]: f["owner"] for f in row["snapshot"]["facts"]}
                    for ask in (e for e in row["events"] if e["kind"] == "ask"):
                        self.assertEqual({owners[key] for key in ask["evidence_ids"]}, {ask["npc"]})
            self.assertEqual(len(snapshots), 1)
        for mode in c1.MODES:
            trip = episode(self.report, "matched", mode, "T3", True)
            self.assertNotIn("meeting.today", trip["evidence_ids"][0])
            self.assertIn("meeting.today", trip["evidence_ids"][1])

    def test_alignment_refuses_missing_or_changed_arms(self):
        for mistake in ("absent", "duplicate", "fact", "question", "hash", "ids", "source"):
            with self.subTest(mistake=mistake), self.assertRaises(ValueError):
                changed = copy.deepcopy(self.report)
                rows = changed["matched"]["traces"]
                row = episode(changed, "matched", "static", "T3", True)
                if mistake == "absent":
                    rows.pop()
                elif mistake == "duplicate":
                    rows[0] = rows[1]
                elif mistake == "fact":
                    row["snapshot"]["facts"][-1]["text"] += "！"
                elif mistake == "question":
                    row["events"][0]["question"] = "换一种问法？"
                elif mistake == "hash":
                    row["evidence_hash"] = "invalid"
                elif mistake == "ids":
                    row["events"][0]["evidence_ids"].append("meeting.today")
                else:
                    row["events"][0]["used_id"] = "meeting.today"
                c1.validate_alignment(changed)

    def test_wrong_turns_stay_in_the_trace_and_contribute_actual_distance(self):
        record = episode(self.report, "course", "static", "T3", True)
        score = record["score"]
        self.assertTrue(score["action_valid"])
        self.assertFalse(score["fact_correct"] or score["action_correct"] or score["arrived"] or score["success"])
        self.assertEqual(score["final_place"], "bench")
        self.assertEqual(score["distance_m"], server.route_length("agency", "fountain")
                         + server.route_length("fountain", "bench"))
        self.assertEqual(record["events"][-1]["at"], "bench")

    def test_changing_checker_destination_cannot_steer_the_player(self):
        with patch.object(c1, "_destination", return_value="shop"):
            altered = c1.experiment(server.route_length)
        first = episode(self.report, "course", "retrieval", "T3", True)
        other = episode(altered, "course", "retrieval", "T3", True)
        self.assertEqual(first["events"][:-1], other["events"][:-1])
        self.assertFalse(other["score"]["success"])

    def test_checker_ignores_feedback_and_rejects_shortcuts(self):
        events = episode(self.report, "course", "retrieval", "T3", True)["events"]
        first, leg1, second, leg2, receipt = events
        self.assertTrue(c1.score("T3", True, events[:-1] + [dict(receipt, feedback="失败")])["success"])
        for changed in (
            [first, dict(leg2, **{"from": "agency"}), receipt],
            [first, second, leg1, leg2, receipt],
            [first, leg1, dict(second, npc="帕姆"), leg2, receipt],
            [first, leg1, dict(second, speech="去观海木栈道"), leg2, receipt],
            [first, leg1, dict(second, target="bench"), leg2, receipt],
            [first, leg1, second, dict(leg2, arrived=False), receipt],
            events[:-1], [],
        ):
            self.assertFalse(c1.score("T3", True, changed)["success"])

    def test_disconnected_path_never_teleports_a_player_to_the_second_question(self):
        def missing(start, end):
            raise ValueError("unreachable")

        row = episode(c1.experiment(missing), "course", "retrieval", "T3", True)
        self.assertEqual([e["kind"] for e in row["events"]], ["ask", "walk"])
        self.assertEqual(row["score"]["final_place"], "agency")
        self.assertFalse(row["score"]["arrived"] or row["score"]["success"])


if __name__ == "__main__":
    unittest.main()
