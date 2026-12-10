"""Optional Chromium check for practice targets, exposure and saved comparisons."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


base = os.environ.get("COACH_TEST_URL", "http://127.0.0.1:3000")
fixture = os.environ.get("COACH_BROWSER_FIXTURE") == "1"
repo = Path(__file__).resolve().parents[1]
catalog = {item["id"]: item for item in json.loads((repo / "web/catalog.json").read_text())["scenes"]}
curriculum = json.loads((repo / "training/objectives.json").read_text())
words = json.loads((repo / "training/word-transfers.json").read_text())


def fixture_coach(route):
    attempt = route.request.post_data_json
    scene = attempt["sceneId"]
    if attempt["task"] == "word":
        migration = words[scene][attempt["word"]]
    elif attempt["transferVariant"] == "parallel":
        objective = curriculum["scenes"][scene]["objective"]
        migration = curriculum["objectives"][objective]["parallel"]
    else:
        migration = {"prompt": catalog[scene]["transfer"], "example": curriculum["scenes"][scene]["example"]}
    stage = attempt["stage"]
    step = {"first": "请重讲一遍，说明你观察到了什么。", "retry": migration["prompt"], "transfer": "本轮完成。"}
    feedback = "请对照本轮目标。" if stage != "transfer" else "参考说法（教练示范，不算你的成绩）" + migration["example"]
    route.fulfill(json={"quote": attempt["answer"], "source": "local", "feedback": feedback, "next": step[stage]})


def page_for(browser, *, mode="guided", missing_training=False):
    page = browser.new_page(viewport={"width": 1360, "height": 900})
    page.add_init_script(f"localStorage.setItem('yanjing.v1.settings', JSON.stringify({{mode: '{mode}'}}))")
    if missing_training:
        page.route("**/api/training", lambda route: route.fulfill(status=404))
    elif fixture:
        public_goals = {
            key: {"label": item["label"], "criterion": item["criterion"]}
            for key, item in curriculum["objectives"].items()
        }
        page.route("**/api/training", lambda route: route.fulfill(json={
            "objectives": public_goals,
            "scenes": {scene: info["objective"] for scene, info in curriculum["scenes"].items()},
            "words": {scene: {word: info["objective"] for word, info in entries.items()} for scene, entries in words.items()},
        }))
    if fixture:
        page.route("**/api/coach", fixture_coach)
    return page


def submit(page, answer):
    page.get_by_role("textbox", name="你的表达").fill(answer)
    with page.expect_response(lambda response: response.url.endswith("/api/coach")) as reply:
        page.get_by_role("button", name="提交表达", exact=True).click()
    result = reply.value
    assert result.ok, result.text()
    return result.request.post_data_json, result.json()


def records(page):
    return page.evaluate("JSON.parse(localStorage.getItem('yanjing.v1.records'))")


def enter_transfer(page, prompt, variant="base", hint=False):
    page.get_by_role("button", name="开始练习", exact=True).click()
    expect(page.get_by_text(prompt, exact=True)).to_have_count(0)
    sent, _ = submit(page, "两项资料同时变化，还要核实其他条件。")
    assert sent["transferVariant"] == variant and sent["support"] == {"hint": True, "example": False}
    page.get_by_role("button", name="开始重讲").click()
    sent, reply = submit(page, "我观察到两项数据同时变化。也可能和其他条件有关。")
    assert sent["history"][0]["support"] == {"hint": True, "example": False}
    assert reply["next"] == prompt
    expect(page.get_by_text(prompt, exact=True)).to_have_count(0)
    page.get_by_role("button", name="进入迁移").click()
    expect(page.locator(".coach-task-prompt")).to_have_text(prompt)
    expect(page.locator("#coach-revealed")).to_have_count(0)
    expect(page.get_by_role("button", name="查看词语用例")).to_have_count(0)
    if hint:
        page.get_by_role("button", name="给我一个提示").click()
        expect(page.locator("#coach-revealed")).to_contain_text("你请求的提示")


with sync_playwright() as runner:
    browser = runner.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"), args=["--no-sandbox"])
    page = page_for(browser)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base)
    selector = page.get_by_role("combobox", name="想练的能力")
    selector.select_option("word-use")
    coffee = page.locator(".scene-card").filter(has_text="咖啡馆里的重逢")
    expect(coffee.locator(".card-objective")).to_have_text("词卡 · 寒暄、近况、叙旧")
    coffee.get_by_role("link").click()
    expect(page.get_by_role("radio", name="寒暄", exact=True)).to_be_checked()
    goal = page.locator("#coach-active-criterion")
    expect(goal).to_have_text(curriculum["objectives"]["word-use"]["criterion"])
    expect(page.get_by_text(words["coffee"]["寒暄"]["prompt"], exact=True)).to_have_count(0)
    page.get_by_role("radio", name="接话", exact=True).focus()
    page.keyboard.press("Space")
    expect(goal).to_have_text(curriculum["objectives"]["listening"]["criterion"])

    word_migration = words["coffee"]["接话"]
    enter_transfer(page, word_migration["prompt"])
    expect(page.get_by_text(word_migration["example"], exact=False)).to_have_count(0)
    sent, _ = submit(page, "第一次把脸埋进水里啊，当时是什么让你愿意试一下？")
    assert sent["word"] == "接话" and sent["support"] == {"hint": False, "example": False}
    expect(page.locator(".coach-sample-transfer")).to_contain_text("独立作答")
    expect(page.locator(".coach-sample-retry")).to_contain_text("提示后重讲")
    page.get_by_role("button", name="找同目标的练习").click()
    expect(selector).to_have_value("listening")
    page.get_by_role("link", name="练习记录", exact=True).click()
    page.get_by_role("link", name="继续练习", exact=False).click()
    expect(page.locator(".coach-sample-transfer")).to_contain_text("独立作答")
    page.get_by_role("button", name="保存并返回", exact=True).click()
    expect(page.get_by_role("heading", name="已保存的复盘")).to_be_visible()
    word_record = records(page)[0]
    assert word_record["objectiveId"] == "listening" and word_record["transferKey"] == "word:coffee:接话"
    assert word_record["transferSeen"] is True and word_record["transferVariant"] == "base"
    page.locator(".record-details summary").first.click()
    expect(page.locator(".record-sample-transfer")).to_contain_text("本机首次保存的迁移作答")
    page.get_by_role("link", name="找同目标的练习").click()
    expect(selector).to_have_value("listening")
    assert page.url.endswith("#explore?objective=listening")

    page.goto(base + "/#practice/causality")
    page.get_by_role("button", name="开始练习").click()
    submit(page, "邮件点击和访问量在同一时期上升。")
    page.get_by_role("button", name="结束练习").click()
    page.get_by_role("button", name="保存已提交表达").click()
    expect(page.get_by_role("heading", name="已保存的复盘")).to_be_visible()
    assert records(page)[0]["transferSeen"] is False

    base_prompt = catalog["causality"]["transfer"]
    parallel_prompt = curriculum["objectives"]["causal"]["parallel"]["prompt"]
    for variant, prompt, seen in (("base", base_prompt, False), ("parallel", parallel_prompt, False), ("parallel", parallel_prompt, True)):
        page.goto(base + "/#practice/causality")
        enter_transfer(page, prompt, variant, hint=variant == "parallel")
        expect(page.locator(".coach-transfer-context")).to_contain_text("本机已保存过" if seen else "本机暂无")
        if variant == "parallel" and not seen:
            page.get_by_role("button", name="暂停并返回").click()
            draft = page.evaluate("JSON.parse(sessionStorage.getItem('yanjing.v1.drafts')).causality")
            assert draft["transferVariant"] == "parallel" and draft["transferSeen"] is False
            page.goto(base + "/#practice/causality")
            expect(page.locator(".coach-task-prompt")).to_have_text(prompt)
            expect(page.locator("#coach-revealed")).to_contain_text("你请求的提示")
        sent, _ = submit(page, "能确认的是两项改动和结果同时出现，不能确定是哪项改动起作用。")
        assert sent["transferVariant"] == variant
        assert sent["support"]["hint"] is (variant == "parallel")
        if variant == "parallel":
            expect(page.locator(".coach-sample-transfer")).to_contain_text("主动查看了提示")
        page.get_by_role("button", name="保存并返回", exact=True).click()
        expect(page.get_by_role("heading", name="已保存的复盘")).to_be_visible()
        saved = records(page)[0]
        assert saved["transferExposure"] == ("repeated" if seen else "unrecorded")
        assert saved["transferKey"] == ("scene:causality:base" if variant == "base" else "objective:causal:parallel")

    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base + "/#explore?objective=word-use")
    expect(selector).to_have_value("word-use")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    assert not errors, errors
    page.close()

    legacy = page_for(browser, mode="open", missing_training=True)
    legacy.goto(base)
    expect(legacy.get_by_role("heading", name="场景探索", exact=True)).to_be_visible()
    expect(legacy.get_by_role("combobox", name="想练的能力")).to_have_count(0)
    legacy_prompt = "这是过去已显示的词卡迁移题，请接着在等车时向邻居打招呼。"
    legacy.evaluate("""prompt => sessionStorage.setItem('yanjing.v1.drafts', JSON.stringify({coffee: {
        sceneId: 'coffee', task: 'word', word: '寒暄', teacherId: 'lin', phase: 'compose', stage: 'transfer',
        turns: [{stage:'first', answer:'早啊。', feedback:'首答反馈', next:'请重讲。'},
                {stage:'retry', answer:'早啊，今天挺凉快。', feedback:'重讲反馈', next:prompt}]
    }}))""", legacy_prompt)
    legacy.goto(base + "/?legacy=1#practice/coffee")
    expect(legacy.locator(".coach-task-prompt")).to_have_text(legacy_prompt)
    expect(legacy.locator(".coach-transfer-context")).to_contain_text("无法确认")
    expect(legacy.get_by_role("button", name="给我一个提示")).to_be_visible()
    sent, _ = submit(legacy, "早啊，您也坐这班车吗？")
    assert sent["history"][-1]["next"] == legacy_prompt and "support" not in sent
    expect(legacy.locator(".coach-sample-transfer")).to_contain_text("提示情况记录不完整")
    legacy.get_by_role("button", name="保存并返回", exact=True).click()
    expect(legacy.get_by_role("heading", name="已保存的复盘")).to_be_visible()
    assert "transferKey" not in records(legacy)[0]
    legacy.close()

    browser.close()

print("Training objectives, word switching, independent and supported transfer, saved comparisons, repeat detection, mobile filters and legacy drafts passed.")
