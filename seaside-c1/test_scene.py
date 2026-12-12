import hashlib
import json
import unittest
from collections import deque

import c1
import server


class GeometryTest(unittest.TestCase):
    def test_published_report_matches_the_frozen_map_and_all_thirty_traces(self):
        saved = json.loads((server.ROOT / "results/c1_development.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["map_sha256"], hashlib.sha256(
            (server.ROOT / "data/map_grid.json").read_bytes()).hexdigest())
        rerun = c1.experiment(server.route_length)
        for protocol, result in rerun.items():
            self.assertEqual(saved[protocol],result)

    def test_export_matches_all_landmarks(self):
        self.assertEqual({k:v["name"] for k,v in server.MAP["landmarks"].items()}, c1.PLACES)
        self.assertTrue(server.MAP["source"].startswith("https://api.openstreetmap.org/"))
        self.assertIn("OpenStreetMap", server.MAP["attribution"])
        self.assertGreater(len(server.MAP["buildings"]), 100)
        self.assertNotIn("user", server.MAP)
        self.assertEqual(server.path(server.PLACES["agency"], (83,33)), [])  # Bay

    def test_every_pair_has_a_shortest_physical_route(self):
        for src in server.PLACES.values():
            queue, cost = deque([src]), {src:0}
            while queue:
                x,z = queue.popleft()
                for p in ((x-1,z),(x+1,z),(x,z-1),(x,z+1)):
                    if p in server.WALKABLE and p not in cost:
                        queue.append(p)
                        cost[p] = cost[x,z]+1
            self.assertEqual(len(cost),len(server.WALKABLE))
            for dst in server.PLACES.values():
                route = server.path(src,dst)
                self.assertEqual((src,dst,cost[dst]), (route[0],route[-1],len(route)-1))
                self.assertTrue(all(p in server.WALKABLE for p in route))
                self.assertTrue(all(abs(a-x)+abs(b-z)==1 for (a,b),(x,z) in zip(route,route[1:])))


class NoticeTest(unittest.TestCase):
    def test_world_change_alone_gives_no_knowledge(self):
        delayed = c1.NoticeDemo()
        self.assertEqual(delayed.snapshot,c1.Session("T2","retrieval","matched",moved=False).snapshot)
        delayed.ask("agency")
        self.assertEqual(delayed.view()["target"],"workshop")
        delayed.checkin("workshop")
        self.assertFalse(delayed.done)
        self.assertFalse(delayed.encounter("agency"))

    def test_delivered_before_question_does_not_prompt_a_correction(self):
        demo = c1.NoticeDemo()
        demo.deliver()
        self.assertFalse(demo.encounter("agency"))
        demo.ask("agency")
        self.assertEqual(demo.view()["target"],"cafe")
        self.assertFalse(demo.encounter("agency"))

    def test_delivered_elsewhere_waits_for_reunion_and_fires_once(self):
        demo = c1.NoticeDemo()
        demo.ask("agency")
        demo.deliver()
        self.assertFalse(demo.encounter("workshop"))
        self.assertTrue(demo.encounter("agency"))
        self.assertEqual(demo.view()["target"],"cafe")
        demo.deliver()
        self.assertFalse(demo.encounter("agency"))
        self.assertEqual([r["event"] for r in demo.history],["venue_changed","delivered","correction"])
        demo.checkin("cafe")
        self.assertTrue(demo.done)

    def test_switching_branches_cannot_change_scored_condition(self):
        untouched = server.Game("T2","retrieval","matched")
        demo = server.Game("T2","retrieval","matched",True)
        demo.act("ask",{})
        demo.act("navigate",{"destination":"workshop"})
        result = demo.act("notice",{})
        self.assertEqual(result["route"],[])
        self.assertEqual(result["view"]["target"],"cafe")
        self.assertEqual(untouched.session.answers,[])
        with self.assertRaises(ValueError):
            untouched.act("notice",{})
