from pathlib import Path
from types import SimpleNamespace
import json
import unittest

from logic_feedback import coach_logic


ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "web/catalog.json").read_text(encoding="utf-8"))
SCENES = {s["id"]: s for s in CATALOG["scenes"]}
GOALS = json.loads((ROOT / "training/objectives.json").read_text(encoding="utf-8"))


def feedback(scene_id, answer, *, previous=None, transfer=False, shown=None, parallel=False,
             mode="open", teacher="zhou"):
    scene = SCENES[scene_id]
    item = GOALS["scenes"][scene_id]
    goal = GOALS["objectives"][item["objective"]]
    prompt = goal["parallel"]["prompt"] if parallel else scene["transfer"]
    example = goal["parallel"]["example"] if parallel else item["example"]
    lesson = SimpleNamespace(objective=item["objective"], criterion=goal["criterion"],
                             probe=goal["probe"], transfer_prompt=prompt, transfer_example=example)
    history = [{"answer": previous}] if previous else []
    stage = "transfer" if transfer else "retry" if previous else "first"
    exercise = SimpleNamespace(scene=scene, term=scene["terms"][0], task="scene",
                               teacher=next(t for t in CATALOG["teachers"] if t["id"] == teacher),
                               stage=stage, answer=answer, history=history, mode=mode, word_prompt=None,
                               transfer_prompt=prompt, shown_transfer_prompt=shown or prompt)
    result = coach_logic(exercise, lesson)
    assert result["quote"] in answer and 1 <= len(result["quote"]) <= 120
    assert result["quote"] in result["feedback"]
    return result


class OfflineDiagnosisTest(unittest.TestCase):
    def test_overclaim_selects_the_conclusion_even_when_preceded_by_valid_observation(self):
        answer = "邮件点击和访问同时增加，所以一定是邮件带来的。"
        result = feedback("causality", answer)
        self.assertIn("一定是邮件带来的", result["quote"])
        self.assertIn("一个原因", result["feedback"])
        self.assertIn("具体变化", result["next"])
        self.assertNotIn("示范", result["feedback"])

    def test_uncertainty_reporting_and_actual_alternative_are_different(self):
        for answer in (
            "这不能说明邮件导致了访问增加。",
            "有人说「邮件一定导致访问增加」，我觉得这不足以证明因果。",
            "同事说，邮件一定带来了增长。但这不能证明是邮件带来的。",
        ):
            with self.subTest(answer=answer):
                result = feedback("causality", answer)
                self.assertRegex(result["quote"], "不能|不足以")
                self.assertNotIn("归给了一个原因", result["feedback"])
        result = feedback("causality", "也许邮件导致了访问增加。")
        self.assertIn("猜想", result["feedback"])
        self.assertNotIn("另一个具体", result["feedback"])
        result = feedback("causality", "邮件点击和访问一起上升。入口换到了首页，也可能让更多人找到展览。")
        self.assertIn("入口", result["quote"])
        self.assertIn("另一个具体", result["feedback"])

    def test_planned_comparison_must_specify_what_changes(self):
        result = feedback("causality", "可以比较同一时段收到邮件和没收到邮件的人，看两组访问情况。")
        self.assertIn("没收到邮件", result["quote"])
        self.assertIn("作比较", result["feedback"])
        vague = feedback("causality", "有可能，所以我觉得可以比较一下。")
        self.assertNotIn("作比较", vague["feedback"])

    def test_retry_identical_rephrased_unresolved_fixed_and_unassessable(self):
        old = "肯定是邮件造成了增长。"
        same = feedback("causality", old, previous=old)
        self.assertIn("两版文字相同", same["feedback"])
        rephrased = feedback("causality", "访问量上升就是邮件带来的。", previous=old)
        self.assertIn("缺口还在", rephrased["feedback"])
        self.assertIn(old[:-1], rephrased["feedback"])
        improved = feedback("causality", "邮件点击和访问同时增加，但入口也变了，不能仅凭这些数据确认原因。", previous=old)
        self.assertIn("入口也变了", improved["quote"])
        self.assertIn("另一个具体", improved["feedback"])
        self.assertEqual(improved["next"], SCENES["causality"]["transfer"])
        uncertain = feedback("causality", "这件事我再想想。", previous=old)
        self.assertIn("还缺少", uncertain["feedback"])
        self.assertNotIn("改动落到", uncertain["feedback"])

    def test_scope_distinguishes_participants_from_the_whole_city(self):
        old = "三个馆里两家的排队时间缩短了，全市图书馆都适合这个办法。"
        result = feedback("defense", old)
        self.assertIn("全市", result["quote"])
        self.assertIn("更大的", result["feedback"])
        for answer in (
            "只能说这三家里有两家排得快了，不能代表全市。",
            "调查过的三家都在同一区域，其他城区还没问。",
            "并非全市图书馆都适合这个办法。",
            "我们还不知道全市图书馆是不是都适合。",
        ):
            with self.subTest(answer=answer):
                bounded = feedback("defense", answer, previous=old)
                self.assertNotIn("缺口还在", bounded["feedback"])
                self.assertNotIn("推到了更大", bounded["feedback"])

    def test_definition_repairs_a_circle_by_providing_a_usable_distinction(self):
        old = "公平就是公正合理。"
        circular = feedback("fairness", "公平就是公平。", previous=old)
        self.assertIn("缺口还在", circular["feedback"])
        fixed = feedback("fairness", "我会看两个人能不能看清文字。把可放大的平板留给低视力的同学。", previous=old)
        self.assertRegex(fixed["quote"], "看清|低视力")
        self.assertIn("分辨", fixed["feedback"])
        empty = feedback("fairness", "我看是否公平，公平才叫公平。")
        self.assertNotIn("用于实际分辨", empty["feedback"])

    def test_evidence_requires_something_one_could_go_back_to(self):
        old = "我觉得应该优化一下，这样会更好。"
        empty = feedback("interview", "因为我认为这样更有效。", previous=old)
        self.assertIn("缺口还在", empty["feedback"])
        fixed = feedback("interview", "我比对报名名单，发现有两个人重复登记。", previous=old)
        self.assertRegex(fixed["quote"], "比对报名名单|重复登记")
        self.assertIn("核对的线索", fixed["feedback"])
        for answer in ("假如记录显示名单重复，我就去问问。", "我没看到记录显示名单重复。"):
            with self.subTest(answer=answer):
                uncertain = feedback("interview", answer)
                self.assertNotIn("可回头核对的线索", uncertain["feedback"])

    def test_preference_only_and_reasoned_tradeoff(self):
        old = "我选导览牌，感觉它更好。"
        empty = feedback("resources", "我推荐买导览牌，因为这样比较好。", previous=old)
        self.assertIn("缺口还在", empty["feedback"])
        fixed = feedback("resources", "我选导览牌，以后还能复用，这次就先不租暖色灯。", previous=old)
        self.assertIn("不租暖色灯", fixed["quote"])
        self.assertIn("放下什么", fixed["feedback"])

    def test_transfer_assesses_current_topic_and_keeps_examples_out_of_the_user_quote(self):
        old = "根本就是邮件造成的。"
        current = "不一定是促销带来了客流，那周天晴也可能让更多人出门。"
        result = feedback("causality", current, previous=old, transfer=True)
        self.assertIn("天晴", result["quote"])
        self.assertIn("具体的可能原因", result["feedback"])
        self.assertNotIn("邮件", result["feedback"])
        self.assertIn("参考说法（教练示范，不算你的成绩）", result["feedback"])
        self.assertEqual(result["next"], "本轮完成。")
        off_topic = feedback("causality", "邮件点击上升，入口也变了。", transfer=True)
        self.assertIn("还不能确认", off_topic["feedback"])

    def test_legacy_wording_uses_the_actual_question_without_importing_another_example(self):
        old_prompt = "活动延期，有人说是大雨造成的，现场还改过入口。你能确认原因吗？"
        result = feedback("causality", "不能断定是大雨造成的。", shown=old_prompt, transfer=True)
        self.assertIn("收住了因果结论", result["feedback"])
        self.assertNotIn("促销", result["feedback"])
        self.assertNotIn("到店人数", result["feedback"])

    def test_guidance_level_and_voice(self):
        guided = feedback("fairness", "公平就是公平。", mode="guided", teacher="lin")
        open_mode = feedback("fairness", "公平就是公平。", mode="open", teacher="shen")
        self.assertIn("开口", guided["next"])
        self.assertNotIn("开口", open_mode["next"])
        self.assertIn("我听你说", guided["feedback"])
        self.assertIn("沈老师", open_mode["feedback"])

    def test_social_response_keeps_the_listeners_concern_and_invitation(self):
        old = "想开点，别多心。"
        answer = "每次倒垃圾都得你来提醒，挺累的，是这个意思吗？"
        social = feedback("family", answer, transfer=True, previous=old, teacher="lin")
        self.assertIn("提醒", social["quote"])
        self.assertNotRegex(social["feedback"], "判断依据|可能原因|反例")
        self.assertIn("不算你的成绩", social["feedback"])

    def test_social_retry_checks_whether_a_concern_was_actually_picked_up(self):
        old = "别想太多。"
        empty = feedback("family", "想开点，没必要生气。", previous=old)
        self.assertIn("缺口还在", empty["feedback"])
        fixed = feedback("family", "买菜和盯群消息都得你惦记，你是累在还要一直想着这些事吗？", previous=old)
        self.assertIn("盯群消息", fixed["quote"])
        self.assertIn("纠正", fixed["feedback"])
        self.assertNotRegex(fixed["feedback"], "证据|论证|因果")

    def test_request_identifies_an_action_and_preserves_a_real_refusal(self):
        old = "请尽快处理，抓紧一点。"
        vague = feedback("harbor-request", "我们得想办法。", previous=old)
        self.assertIn("缺口还在", vague["feedback"])
        fixed = feedback("harbor-request", "请您批准派小船去邻岛借油。", previous=old)
        self.assertIn("借油", fixed["quote"])
        self.assertIn("具体行动", fixed["feedback"])
        transfer = feedback("overtime", "这份表要求本人交，我没法替你交。", transfer=True)
        self.assertIn("能答应到哪一步", feedback("overtime", "我今晚没法替你整理。")["next"])
        self.assertIn("答应到哪一步", transfer["feedback"])

    def test_mechanism_distinguishes_endpoint_restatement_from_a_middle_link(self):
        old = "土干了叶片就垂下去了。"
        vague = feedback("garden", "因为土干所以叶子蔫了。", previous=old)
        self.assertIn("缺口还在", vague["feedback"])
        fixed = feedback("garden", "根吸不到足够的水，叶片里的细胞就不饱满，叶子撑不住才垂下来。", previous=old)
        self.assertIn("根吸不到足够的水", fixed["quote"])
        self.assertIn("中间变化", fixed["feedback"])
        transfer = feedback("garden", "弹簧松了，电池的一端碰不到金属片，电送不到小灯那里。", transfer=True, parallel=True)
        self.assertIn("碰不到金属片", transfer["quote"])
        self.assertNotIn("叶片", transfer["feedback"])

    def test_storytelling_uses_events_in_the_answer_not_connective_words(self):
        old = "故事很曲折，总之最后很顺利。"
        vague = feedback("storytelling", "然后结果很感人。", previous=old)
        self.assertNotIn("具体变化", vague["feedback"])
        fixed = feedback("storytelling", "船已经离港，修伞匠借给他一把伞，他沿陆路追到下一处渡口才把信交给对方。", previous=old)
        self.assertIn("借给", fixed["feedback"])
        self.assertIn("离港", fixed["feedback"])
        self.assertNotIn("证据", fixed["feedback"])
        off_topic = feedback("storytelling", "修伞匠借给他一把伞。", transfer=True)
        self.assertIn("还不能确认", off_topic["feedback"])

    def test_claims_do_not_leak_from_a_rejected_view_or_missing_comparison(self):
        denial = feedback("causality", "我不认同邮件导致了访问增长。")
        self.assertNotIn("把变化归给了", denial["feedback"])
        generic = feedback("causality", "我想比较同一批数据。")
        self.assertNotIn("作比较", generic["feedback"])
        transfer = feedback("defense", "到场的12位学生里有9位愿意再来。", transfer=True, parallel=True)
        self.assertIn("12位学生", transfer["quote"])
        self.assertNotIn("全市", transfer["feedback"])

    def test_custom_lessons_fall_back_to_the_original_coach(self):
        self.assertIsNone(coach_logic(None, None))


if __name__ == "__main__":
    unittest.main()
