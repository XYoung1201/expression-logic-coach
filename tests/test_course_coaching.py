import re
import json
import unittest
from pathlib import Path

from coach_engine import Coach
from coach_prompts import model_messages
from coach_protocol import COMPLETION
from course_coaching import TRANSFERS, get_course_lesson, get_course_scene
from course_library import card_library
from training_curriculum import curriculum


ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "web/catalog.json").read_text(encoding="utf-8"))
FIRST_ANSWER = "我先说听众现在需要了解的事。"
RETRY_ANSWER = "我会把当前情况和正在等的消息说清楚。"


def practice(card_id, stage, answer, history=(), variant="base"):
    return {
        "sceneId": card_id,
        "teacherId": "zhou",
        "task": "scene",
        "word": "场景表达",
        "stage": stage,
        "answer": answer,
        "history": list(history),
        "transferVariant": variant,
    }


def prior(stage, answer, response):
    return {"stage": stage, "answer": answer, "next": response["next"]}


class CourseCoachingTests(unittest.TestCase):
    def setUp(self):
        self.coach = Coach(CATALOG, env={})

    def test_all_cards_are_connected_to_distinct_base_transfers_and_goal_alternatives(self):
        _, cards = card_library()
        objectives, _, _ = curriculum()
        self.assertEqual(len(cards), 108)
        self.assertEqual(set(TRANSFERS), set(cards))
        self.assertEqual({transfer.objective for transfer in TRANSFERS.values()}, set(objectives))
        self.assertEqual(len({transfer.prompt for transfer in TRANSFERS.values()}), len(cards))

        for card_id, card in cards.items():
            with self.subTest(card=card_id):
                scene = get_course_scene(card_id)
                self.assertEqual(scene["id"], card_id)
                self.assertEqual(scene["title"], card["title"])
                self.assertIn(card["role"], scene["setting"])
                self.assertIn(card["facts"], scene["setting"])
                self.assertEqual([term["word"] for term in scene["terms"]], ["场景表达"])
                if card_id != "X10":
                    self.assertEqual(scene["listener"], card["audience"])
                    self.assertEqual(scene["opening"], card["task"])
                    self.assertIn(scene["probe"], card["probes"])

                base = get_course_lesson(self.coach.parse(practice(card_id, "first", FIRST_ANSWER)))
                parallel = get_course_lesson(self.coach.parse(
                    practice(card_id, "first", FIRST_ANSWER, variant="parallel")
                ))
                self.assertEqual(base.objective, parallel.objective)
                self.assertEqual(base.criterion, parallel.criterion)
                self.assertEqual(scene["objective"], base.objective)
                self.assertEqual(base.transfer_prompt, scene["transfer"])
                self.assertEqual(parallel.transfer_prompt, objectives[base.objective]["parallel"]["prompt"])
                self.assertNotEqual(base.transfer_prompt, parallel.transfer_prompt)
                for lesson in (base, parallel):
                    # One request: a question, or a plain "用三四句话…" passage task.
                    self.assertLessEqual(re.sub(r"「[^」]*」", "", lesson.transfer_prompt).count("？"), 1)
                    self.assertTrue(lesson.transfer_prompt.endswith("？") or re.search(r"[两三四五]+句话", lesson.transfer_prompt))
                    self.assertNotIn(lesson.transfer_prompt, scene["setting"])
                    self.assertTrue(lesson.transfer_example.strip())
                    self.assertNotIn(lesson.transfer_example, lesson.transfer_prompt)

    def test_all_card_turns_release_question_and_example_in_order(self):
        for card_id, transfer in TRANSFERS.items():
            with self.subTest(card=card_id):
                first = self.coach.run(practice(card_id, "first", FIRST_ANSWER))
                self.assertIn(first["quote"], FIRST_ANSWER)
                self.assertNotIn(transfer.prompt, first["next"])
                self.assertNotIn(transfer.example, first["feedback"])

                history = [prior("first", FIRST_ANSWER, first)]
                retry = self.coach.run(practice(card_id, "retry", RETRY_ANSWER, history))
                self.assertIn(retry["quote"], RETRY_ANSWER)
                self.assertEqual(retry["next"], transfer.prompt)
                self.assertNotIn(transfer.example, retry["feedback"])

                history.append(prior("retry", RETRY_ANSWER, retry))
                completed = self.coach.run(practice(card_id, "transfer", transfer.example, history))
                self.assertIn(completed["quote"], transfer.example)
                self.assertIn(transfer.example, completed["feedback"])
                self.assertEqual(completed["next"], COMPLETION)

    def test_representative_transfers_stay_with_the_new_audience_and_facts(self):
        cases = (
            ("S03", "word-use", ("公式", "谢谢"), ("志愿者", "替岗")),
            ("S07", "action", ("讲义", "场地"), ("12份", "关键数据")),
            ("S27", "mechanism", ("参考音", "手指"), ("温控器", "温度")),
            ("W03", "definition", ("两小时", "回复时间"), ("30分钟", "15人")),
            ("X04", "evidence", ("名单", "签到表"), ("鱼货", "冷库")),
        )
        for card_id, objective, transfer_facts, original_facts in cases:
            with self.subTest(card=card_id):
                lesson = self.coach.parse(practice(card_id, "first", FIRST_ANSWER)).lesson
                self.assertEqual(lesson.objective, objective)
                for fact in transfer_facts:
                    self.assertIn(fact, lesson.transfer_example)
                for fact in original_facts:
                    self.assertNotIn(fact, lesson.transfer_example)

    def test_w05_explores_first_and_requests_a_choice_in_revision(self):
        scene = get_course_scene("W05")
        self.assertIn("暂不评价", scene["opening"])
        answer = "可以书面更新、限时口头说，或者只在例会上讨论要决定的事。"
        first = self.coach.run(practice("W05", "first", answer))
        self.assertIn("探索阶段", first["feedback"])
        self.assertIn("试行", first["next"])
        self.assertIn("标准", first["next"])
        self.assertNotIn(TRANSFERS["W05"].prompt, first["next"])

    def test_x10_begins_with_one_audience_and_changes_audience_after_first_turn(self):
        answer = "风暴前我叫邻居一起换了磨损的缆绳，第二天船没被冲走。"
        payload = practice("X10", "first", answer)
        _, message = model_messages(self.coach.parse(payload), "unit-model")
        context = json.loads(message)["context"]
        self.assertEqual(context["listener"], "学徒·小满")
        self.assertNotIn("面试官", json.dumps(context, ensure_ascii=False))
        self.assertNotIn("港务长", json.dumps(context, ensure_ascii=False))

        first = self.coach.run(payload)
        self.assertIn("港务长", first["next"])
        self.assertNotIn("面试官", first["next"])
        retry = self.coach.run(practice("X10", "retry", answer, [prior("first", answer, first)]))
        self.assertIn("故事集", retry["next"])
        self.assertNotIn("缆绳", retry["next"])

    def test_unknown_and_noncanonical_card_ids_are_ignored(self):
        for card_id in (None, [], "S00", "S85", "W13", "X13", "s07", " S07", "coffee"):
            with self.subTest(card=card_id):
                self.assertIsNone(get_course_scene(card_id))


if __name__ == "__main__":
    unittest.main()
