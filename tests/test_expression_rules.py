"""Expression constraints: verbatim quotes, context exemptions and the review payload."""
import json
import unittest

from coach_engine import Coach
from coach_prompts import FeedbackFormatError, model_messages, validate_output
from expression_rules import RULES, check, compare
from tests.test_server import CATALOG, submission


WORK = {"task": "scene", "stage": "first", "group": "work", "objective": "evidence"}


def flags(answer, context=WORK):
    return {item["id"]: item for item in check(answer, context) if item["status"] == "flag"}


class ConstraintTest(unittest.TestCase):
    def test_flags_cite_verbatim_quotes_with_reason_and_fix(self):
        answer = "这个事情我们需要尽快推进一下，然后然后我们再看，然后就好了。大家都同意。"
        found = flags(answer)
        self.assertEqual(set(found), {"absolute", "vague", "dangling", "filler"})
        for item in found.values():
            self.assertIn(item["quote"], answer)
            self.assertEqual(item["why"], RULES[item["id"]].why)
            self.assertTrue(item["fix"])

    def test_clear_report_passes_every_check(self):
        answer = "12份材料里8份已核对，3份没收到，1份缺数据。我今天下午联系对接人，确认能否补齐后再告诉您。"
        results = check(answer, WORK)
        self.assertTrue(results)
        self.assertTrue(all(item["status"] == "pass" for item in results))

    def test_vague_judgement_with_standard_in_same_clause_passes(self):
        self.assertNotIn("vague", flags("新流程更好，平均每单少用10分钟。"))
        self.assertIn("vague", flags("新流程更好，大家用了都说方便。"))

    def test_quoted_and_reported_words_are_not_the_speakers(self):
        self.assertEqual(flags("同事说「所有人都同意」，但我只问了三位，不一定能代表全组。"), {})
        self.assertEqual(flags("对方认为这一定会延期。我先核对了排期表。"), {})

    def test_softened_and_question_forms_are_not_absolute(self):
        self.assertNotIn("absolute", flags("这不一定适合全组。"))
        self.assertNotIn("absolute", flags("大家都能按时到吗？"))

    def test_context_exemptions(self):
        social = {**WORK, "group": "social", "objective": "listening"}
        self.assertNotIn("vague", flags("最近还行，咖啡挺好喝的。", social))
        causal = {**WORK, "objective": "causal"}
        self.assertNotIn("hedge", flags("可能是天气，也许是促销，大概两者都有。", causal))
        self.assertIn("hedge", flags("可能是天气，也许是促销，大概两者都有。"))
        self.assertNotIn("dangling", flags("这个还要确认。", {**WORK, "stage": "retry"}))

    def test_long_run_without_pause_and_length_budget(self):
        run = "我们在下周之前需要把所有材料整理好并且提交给负责人同时还要确认场地和讲义是否都已经准备齐全以及嘉宾是否按时到达"
        self.assertIn("long", flags(run))
        self.assertIn("length", flags("好的"))
        self.assertIn("length", flags("材料已核对。" * 30, {**WORK, "task": "word"}))

    def test_compare_reports_resolved_remaining_and_added(self):
        before = check("这个方案更好，大家都喜欢。", WORK)
        after = check("方案A每单少用10分钟，大家都喜欢。我先试一周。", WORK)
        self.assertEqual(compare(before, after), {"resolved": ["vague", "dangling"], "remaining": ["absolute"], "added": []})


class ReviewPayloadTest(unittest.TestCase):
    def setUp(self):
        self.coach = Coach(CATALOG, env={})

    def test_every_reply_carries_review_and_at_most_one_wording_focus(self):
        for stage in ("first", "retry", "transfer"):
            result = self.coach.run(submission(stage, task="scene"))
            review = result["review"]
            flagged = [item["id"] for item in review["checks"] if item["status"] == "flag"]
            self.assertEqual(review["focus"], flagged[0] if flagged else None)
            self.assertEqual(review["stats"]["chars"], len(submission(stage)["answer"].replace(" ", "")))
            self.assertEqual("compare" in review, stage == "retry")

    def test_first_answer_flags_are_visible(self):
        review = self.coach.run(submission(task="scene"))["review"]
        flagged = {item["id"] for item in review["checks"] if item["status"] == "flag"}
        self.assertTrue({"vague", "dangling"} <= flagged)


    def test_positive_verdict_is_capped_when_its_quote_breaks_a_meaning_rule(self):
        coffee = {**CATALOG["scenes"][0], "id": "coffee-test", "group": "social"}
        coach = Coach({**CATALOG, "scenes": [coffee]}, env={})
        exercise = coach.parse(submission(task="scene", sceneId="coffee-test",
                                          answer="这个咖啡肯定比你以前喝的好，大家都喜欢手冲。"))
        from expression_rules import build_review
        review = build_review(exercise, "bounded", "这个咖啡肯定比你以前喝的好")
        self.assertEqual(review["verdict"], {"kind": "partial", "label": "部分说清"})
        self.assertEqual(review["capped"], "范围不夸大")
        self.assertNotIn("capped", build_review(exercise, "bounded", "大家"[:0] or "手冲"))

    def test_rule_that_stops_applying_is_not_counted_as_resolved(self):
        first = check("这个方案更好。", WORK)
        retry = check("这个方案更好。", {**WORK, "stage": "retry"})
        self.assertEqual(compare(first, retry)["resolved"], [])


    def test_local_feedback_text_agrees_with_capped_verdict(self):
        from pathlib import Path
        catalog = json.loads((Path(__file__).resolve().parents[1] / "web/catalog.json").read_text(encoding="utf-8"))
        result = Coach(catalog, env={}).run({
            "sceneId": "coffee", "teacherId": "lin", "word": "寒暄", "stage": "first", "task": "scene",
            "answer": "这个咖啡肯定比你以前喝的好，大家都喜欢。",
        })
        self.assertEqual(result["review"]["verdict"]["kind"], "partial")
        self.assertIn("「肯定」", result["feedback"])
        self.assertNotIn("cappedMarker", result["review"])


class ModelContractTest(unittest.TestCase):
    def exercise(self, stage="first"):
        return Coach(CATALOG, env={}).parse(submission(stage, task="scene", provider="openai"))

    def reply(self, **changes):
        base = {"quote": "应该没什么风险", "feedback": "负责人还听不到判断依据。", "next": "请重讲一次，补上你判断风险的依据。"}
        return json.dumps({**base, **changes}, ensure_ascii=False)

    def test_instructions_include_constraints_and_coach_language_rules(self):
        instructions, _ = model_messages(self.exercise(), "gpt-test")
        self.assertIn("表达约束", instructions)
        self.assertIn("空泛夸奖", instructions)

    def test_optional_verdict_is_mapped(self):
        result = validate_output(self.reply(verdict="有缺口"), self.exercise())
        self.assertEqual(result["verdict"], "gap")
        with self.assertRaises(FeedbackFormatError):
            validate_output(self.reply(verdict="优秀"), self.exercise())

    def test_vague_praise_trait_talk_and_vague_advice_are_rejected(self):
        for feedback in ("说得很好，负责人还听不到依据。", "你的表达能力不错。", "这版可以打7分。"):
            with self.subTest(feedback=feedback), self.assertRaises(FeedbackFormatError):
                validate_output(self.reply(feedback=feedback), self.exercise())
        with self.assertRaises(FeedbackFormatError):
            validate_output(self.reply(next="请重讲一次，要更有逻辑地补上依据。"), self.exercise())



class FrontendMirrorTest(unittest.TestCase):
    def test_review_js_labels_match_server_rules(self):
        import re
        from pathlib import Path
        from expression_rules import PRIORITY
        source = (Path(__file__).resolve().parents[1] / "web/review.js").read_text(encoding="utf-8")
        mirrored = re.findall(r"\['([a-z]+)', '([^']+)', '[^']+'\]", source)
        self.assertEqual(mirrored, [(rule, RULES[rule].label) for rule in PRIORITY])


if __name__ == "__main__":
    unittest.main()
