import json
import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "web/catalog.json"
SCENE_FIELDS = {
    "id", "title", "group", "category", "description", "minutes", "difficulty",
    "art", "listener", "setting", "goal", "opening", "probe", "transfer",
    "focus", "terms",
}
TERM_FIELDS = {"word", "meaning", "example", "visual", "challenge"}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(CATALOG.is_file(), "web/catalog.json must be available to the app")
        self.catalog = json.loads(CATALOG.read_text(encoding="utf-8"))

    def test_filter_groups_and_teacher_portraits_resolve(self):
        self.assertEqual(set(self.catalog), {"groups", "teachers", "scenes"})
        groups = self.catalog["groups"]
        self.assertEqual(groups, [
            {"id": "social", "label": "日常社交"},
            {"id": "work", "label": "职场沟通"},
            {"id": "public", "label": "公共表达"},
            {"id": "concept", "label": "概念思辨"},
            {"id": "island", "label": "回声群岛"},
        ])
        self.assertEqual({scene["group"] for scene in self.catalog["scenes"]}, {
            group["id"] for group in groups
        })
        teachers = self.catalog["teachers"]
        self.assertEqual(
            [(teacher["id"], teacher["name"], teacher["portrait"]) for teacher in teachers],
            [("lin", "林老师", 0), ("zhou", "周老师", 1),
             ("qiao", "乔老师", 2), ("shen", "沈老师", 3)],
        )
        for teacher in teachers:
            with self.subTest(teacher=teacher["id"]):
                self.assertEqual(set(teacher), {
                    "id", "name", "role", "description", "style", "portrait",
                })
                self.assertIs(type(teacher["portrait"]), int)
                for field in ("role", "description", "style"):
                    self.assertIsInstance(teacher[field], str)
                    self.assertTrue(teacher[field].strip())

    def test_scene_order_matches_illustrations_and_featured_scene(self):
        scenes = self.catalog["scenes"]
        self.assertEqual([scene["art"] for scene in scenes], list(range(24)))
        self.assertEqual([scene["id"] for scene in scenes], [
            "coffee", "dinner", "street", "bookstore", "progress", "market",
            "defense", "fairness", "family", "community", "overtime", "garden",
            "interview", "station", "neighbors", "speech", "causality", "reading",
            "teammate", "resources", "harbor", "archive", "harbor-request", "storytelling",
        ])
        self.assertEqual(len({scene["title"] for scene in scenes}), 24)
        self.assertEqual([scene["title"] for scene in scenes[:5]], [
            "咖啡馆里的重逢", "晚宴上的分寸", "街角的偶遇", "书店里的陌生人", "把进度说清楚",
        ])
        hero = scenes[20]
        self.assertEqual(
            (hero["id"], hero["title"], hero["group"]),
            ("harbor", "初抵回声群岛", "island"),
        )

    def test_scene_rounds_have_single_prompts_and_explicit_training_facts(self):
        for scene in self.catalog["scenes"]:
            with self.subTest(scene=scene["id"]):
                self.assertEqual(set(scene), SCENE_FIELDS)
                for field in SCENE_FIELDS - {"minutes", "art", "terms"}:
                    self.assertIsInstance(scene[field], str)
                    self.assertTrue(scene[field].strip(), field)
                self.assertRegex(scene["id"], r"^[a-z][a-z0-9-]*$")
                self.assertIs(type(scene["art"]), int)
                self.assertIs(type(scene["minutes"]), int)
                self.assertGreater(scene["minutes"], 0)
                self.assertIn(scene["difficulty"], {"入门", "进阶", "挑战"})
                # Plain situation text: no internal labels such as 训练设定.
                self.assertNotRegex(scene["setting"], r"^\S{2,6}：")
                self.assertLessEqual(scene["opening"].count("？"), 1)
                self.assertGreaterEqual(scene["probe"].count("？"), 1)
                self.assertTrue(scene["probe"].endswith(("？", "？」")))
                # Opening and transfer ask for a short connected passage, not one line.
                for field in ("opening", "transfer"):
                    self.assertRegex(scene[field], r"[两三四五]+句话", field)
                    self.assertLessEqual(scene[field].count("？"), 1, field)
                self.assertEqual(len({scene[key] for key in ("opening", "probe", "transfer")}), 3)

    def test_vocabulary_cards_have_distinct_visuals_examples_and_exercises(self):
        prompts = set()
        visuals = set()
        for scene in self.catalog["scenes"]:
            terms = scene["terms"]
            self.assertGreaterEqual(len(terms), 4, scene["id"])
            self.assertEqual(len({term["word"] for term in terms}), len(terms), scene["id"])
            for term in terms:
                with self.subTest(scene=scene["id"], word=term["word"]):
                    self.assertEqual(set(term), TERM_FIELDS)
                    for value in term.values():
                        self.assertIsInstance(value, str)
                        self.assertTrue(value.strip())
                    self.assertIn(term["word"], term["example"])
                    self.assertNotEqual(term["word"], term["meaning"])
                    self.assertLessEqual(len(term["visual"]), 30)
                    self.assertNotIn(term["visual"], visuals)
                    self.assertNotIn(term["challenge"], prompts)
                    self.assertEqual(term["challenge"].count("？"), 1)
                    self.assertTrue(term["challenge"].endswith("？"))
                    visuals.add(term["visual"])
                    prompts.add(term["challenge"])


class SourceSkillTests(unittest.TestCase):
    def test_skill_entry_keeps_its_name_and_agent_metadata(self):
        entry = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = re.match(r"\A---\n(.*?)\n---\n", entry, re.DOTALL)
        self.assertIsNotNone(frontmatter)
        values = dict(line.split(": ", 1) for line in frontmatter.group(1).splitlines())
        self.assertEqual(set(values), {"name", "description"})
        self.assertEqual(values["name"], ROOT.name)
        self.assertTrue(values["description"].strip())
        self.assertTrue((ROOT / "agents/openai.yaml").is_file())

    def test_source_links_resolve(self):
        files = [ROOT / "SKILL.md", *ROOT.glob("references/*.md"), *ROOT.glob("assets/*.md")]
        for source in files:
            body = source.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^\s)]+)\)", body):
                url = urlsplit(link)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(source=source.relative_to(ROOT), link=link):
                    target = source.parent / unquote(url.path) if url.path else source
                    self.assertTrue(target.is_file(), "missing linked file")
                    if url.fragment and target.suffix == ".md":
                        headings = re.findall(
                            r"^#{1,6}\s+(.+)$", target.read_text(encoding="utf-8"), re.MULTILINE
                        )
                        slugs = {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
                                 for heading in headings}
                        self.assertIn(unquote(url.fragment), slugs, "missing linked heading")

    def test_original_scenario_cards_are_complete_and_in_their_original_volumes(self):
        ranges = [
            (f"scenarios-{volume:02}.md", "S", volume * 6 - 5, volume * 6)
            for volume in range(1, 15)
        ] + [("scenarios-work.md", "W", 1, 12), ("scenarios-world.md", "X", 1, 12)]
        for filename, prefix, first, last in ranges:
            body = (ROOT / "references" / filename).read_text(encoding="utf-8")
            cards = list(re.finditer(r"^## ([SWX]\d{2}) .+$", body, re.MULTILINE))
            with self.subTest(file=filename):
                self.assertEqual(
                    [card.group(1) for card in cards],
                    [f"{prefix}{number:02}" for number in range(first, last + 1)],
                )
            fields = {"Role", "Audience", "Facts", "Task", "Focus", "Probe", "Transfer", "Variant"}
            if prefix == "X":
                fields.update({"Stakes", "Success"})
            for index, card in enumerate(cards):
                stop = cards[index + 1].start() if index + 1 < len(cards) else len(body)
                content = body[card.end():stop]
                actual = re.findall(r"^\*\*([A-Za-z]+)\*\*:\s*(\S.*)$", content, re.MULTILINE)
                with self.subTest(card=card.group(1), file=filename):
                    self.assertCountEqual([field for field, _ in actual], fields)

    def test_original_session_time_budgets_add_up(self):
        for filename in ("session-protocol.md", "evening-program.md"):
            body = (ROOT / "references" / filename).read_text(encoding="utf-8")
            budgets = re.findall(r"<!-- timing:(\d+)=([\d,]+) -->", body)
            with self.subTest(file=filename):
                self.assertCountEqual([minutes for minutes, _ in budgets], ["120", "60", "30", "15"])
            for minutes, parts in budgets:
                with self.subTest(file=filename, minutes=minutes):
                    self.assertEqual(sum(map(int, parts.split(","))), int(minutes))


if __name__ == "__main__":
    unittest.main()
