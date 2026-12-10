import json
import re
import unittest
from pathlib import Path
from threading import Thread
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen

from course_library import get_card, get_course
from server import make_server


ROOT = Path(__file__).resolve().parents[1]


class CourseLibraryTests(unittest.TestCase):
    def setUp(self):
        self.course = get_course()

    def test_all_original_cards_keep_order_and_separate_coach_material(self):
        identifiers = [
            f"{prefix}{number:02}"
            for prefix, last in (("S", 84), ("W", 12), ("X", 12))
            for number in range(1, last + 1)
        ]
        cards = self.course["cards"]
        self.assertEqual([card["id"] for card in cards], identifiers)
        self.assertEqual({card["group"] for card in cards}, {group["id"] for group in self.course["groups"]})
        self.assertEqual(len(self.course["groups"]), 16)
        cards_by_group = {group["id"]: group["path"] for group in self.course["groups"]}
        for card in cards:
            with self.subTest(card=card["id"]):
                source = (ROOT / cards_by_group[card["group"]]).read_text(encoding="utf-8")
                block = re.search(rf"^## {card['id']} (.+?)(?=^## |\Z)", source, re.M | re.S).group(1)
                fields = dict(re.findall(r"^\*\*(\w+)\*\*: (.+)$", block, re.M))
                for field in ("Role", "Audience", "Facts", "Task", "Focus", "Transfer", "Variant"):
                    self.assertEqual(card[field.lower()], fields[field])
                self.assertEqual(card["probes"], fields["Probe"].split("|"))
                self.assertEqual(card, get_card(card["id"]))
        self.assertIsNone(get_card("S99"))
        lighthouse = get_card("X01")
        self.assertIn("两晚", lighthouse["facts"])
        self.assertEqual(len(lighthouse["probes"]), 3)
        self.assertTrue(lighthouse["stakes"] and lighthouse["success"])

    def test_agendas_keep_every_original_time_allocation(self):
        for mode, source in (("standard", "session-protocol"), ("evening", "evening-program")):
            contents = (ROOT / "references" / (source + ".md")).read_text(encoding="utf-8")
            original = dict(re.findall(r"<!-- timing:(\d+)=([\d,]+) -->", contents))
            plans = self.course["plans"][mode]
            self.assertEqual(set(plans), {"15", "30", "60", "120"})
            for duration, steps in plans.items():
                with self.subTest(mode=mode, duration=duration):
                    minutes = [step["minutes"] for step in steps]
                    self.assertEqual(minutes, list(map(int, original[duration].split(","))))
                    self.assertEqual(sum(minutes), int(duration))
                    self.assertEqual(len(steps), len({step["id"] for step in steps}))
                    self.assertTrue(all(step["title"] and step["instruction"] for step in steps))

    def test_curriculum_and_reassessment_preserve_actual_course_order(self):
        self.assertEqual(self.course["first"]["cardId"], "S07")
        self.assertEqual(self.course["first"]["prepareSeconds"], 60)
        self.assertEqual(self.course["first"]["answerSeconds"], 90)
        for key in ("weeks", "eveningWeeks"):
            self.assertEqual([week["week"] for week in self.course[key]], list(range(1, 13)))
        for key in ("schedule", "eveningSchedule"):
            self.assertEqual([day["day"] for day in self.course[key]], list(range(1, 15)))
            self.assertEqual(self.course[key][6]["cardIds"], ["S07", "S11"])
            self.assertEqual(self.course[key][13]["cardIds"], ["S44", "S48"])
        self.assertEqual(self.course["review"]["every"], 7)
        self.assertEqual([step["id"] for step in self.course["review"]["steps"]], ["old", "new", "compare"])
        self.assertEqual([step["minutes"] for step in self.course["review"]["plan"]], [20, 25, 20, 25, 20, 10])

    def test_games_offer_ordered_concrete_tasks_and_keep_scoring_separate(self):
        games = self.course["games"]
        self.assertEqual([game["id"] for game in games], [f"G{number:02}" for number in range(1, 13)])
        for game in games:
            with self.subTest(game=game["id"]):
                steps = game["steps"]
                self.assertGreaterEqual(len(steps), 2)
                self.assertEqual(len(steps), len({step["id"] for step in steps}))
                self.assertTrue(all(step["instruction"] and step["title"] for step in steps))
                self.assertTrue(game["scoring"])
                self.assertTrue(game["minutes"] is None or 5 <= game["minutes"] <= 15)
        self.assertIn("又没按时交", games[2]["steps"][0]["instruction"])
        self.assertIn("material", games[1]["steps"][0])
        self.assertIsNone(games[-1]["minutes"])

    def test_original_reference_and_template_pages_are_published_as_markdown(self):
        resources = {item["id"]: item for item in self.course["resources"]}
        paths = [ROOT / "SKILL.md", *ROOT.glob("references/*.md"), *ROOT.glob("assets/*.md")]
        published_paths = {item["path"] for item in resources.values()}
        self.assertEqual(set(resources), {path.stem for path in paths})
        for path in paths:
            item = resources[path.stem]
            self.assertEqual(item["path"], path.relative_to(ROOT).as_posix())
            self.assertTrue(item["title"] and item["category"])
            self.assertIn(item["markdown"], path.read_text(encoding="utf-8"))
            for link in re.findall(r"\]\(([^\s)]+)\)", item["markdown"]):
                target = urlsplit(urljoin(item["path"], link))
                if not (target.scheme or target.netloc):
                    self.assertIn(target.path, published_paths, (item["id"], link))
        self.assertEqual([row["number"] for row in self.course["world"]["events"]], list(range(1, 13)))
        self.assertEqual([row["id"] for row in self.course["scaffolds"]], [f"H{n}" for n in range(5)])
        self.assertEqual({row["id"] for row in self.course["modalities"]}, {"text", "audio", "video"})

    def test_course_endpoint_is_available_from_the_site(self):
        with make_server("127.0.0.1", 0) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
            worker.start()
            try:
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/course", timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers.get_content_type(), "application/json")
                    self.assertEqual(json.load(response), self.course)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
