"""Real-browser regression for listener provenance, manual evidence and a portable reminder."""
from datetime import datetime, timedelta
import io
import os
from pathlib import Path
import tempfile
import wave

from playwright.sync_api import expect, sync_playwright


def check(url, browser):
    page = browser.new_page(viewport={"width": 390, "height": 844}, timezone_id="Asia/Shanghai")
    errors, posts = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    page.goto(url + "/#notebook")
    expect(page.get_by_role("heading", name="训练手记")).to_be_visible()
    page.get_by_label("你希望听众带走哪一个意思？").fill("我想知道哪箱书还缺编号。")
    page.get_by_label("按你自己的方式讲一遍").fill("那几个没编号。")
    page.get_by_role("button", name="收集听众回声").click()
    page.get_by_label("这条复述来自").select_option("自愿听者")
    page.get_by_label("记下实际收到或自己写下的复述").fill("我知道有缺项，但不知道要我查什么。")
    page.get_by_role("button", name="对照后重讲").click()
    expect(page.locator(".nb-comparison")).to_contain_text("自愿听者")
    page.get_by_label("根据这次复述，你现在会怎么说？").fill("你愿意帮我查一下门口那箱书的编号吗？")
    page.get_by_label("下次只想保留或改动什么？").fill("把这箱书和我的请求说清楚。")
    page.get_by_text("再记一条观察或命名一个陷阱", exact=True).click()
    assert page.locator('[name="dimension"] option[value="D"]').evaluate('option => option.disabled')
    page.get_by_label("观察的维度").select_option("M")
    page.get_by_label("我的观察", exact=True).select_option(label="1 · 部分表现")
    page.get_by_role("button", name="保存这份手记").click()
    expect(page.locator(".nb-status")).to_contain_text("原话")
    assert page.evaluate("localStorage.getItem('yanjing.notebook.v1')") is None
    page.get_by_label("支持判断的一句原话或一个实际表现").fill("听众说「不知道要我查什么」。")
    page.get_by_label("给自己反复遇到的陷阱起个名字").fill("省去请求")
    page.get_by_role("button", name="保存这份手记").click()
    page.get_by_role("button", name="保存这份手记").click()
    assert len(page.evaluate("JSON.parse(localStorage.getItem('yanjing.notebook.v1'))")) == 1
    expect(page.locator("[data-traps]")).to_contain_text("省去请求")
    with tempfile.TemporaryDirectory() as tmp:
        with page.expect_download() as card:
            page.get_by_role("button", name="下载续练卡").click()
        path = Path(tmp, "note.txt")
        card.value.save_as(path)
        for field in ("自愿听者", "不知道要我查什么", "省去请求"):
            assert field in path.read_text()
        page.get_by_text("安排下次练习", exact=True).click()
        date = (datetime.now() + timedelta(days=1)).replace(hour=20, minute=30, second=0, microsecond=0)
        page.get_by_label("练习时间").fill(date.isoformat(timespec="minutes"))
        with page.expect_download() as event:
            page.get_by_role("button", name="下载日历文件").click()
        event.value.save_as(Path(tmp, "practice.ics"))
        content = Path(tmp, "practice.ics").read_bytes()
        assert all(len(line) <= 75 for line in content.split(b"\r\n"))
        unfolded = content.replace(b"\r\n ", b"").decode()
        assert "BEGIN:VALARM" in unfolded and f"DTSTART:{date:%Y%m%d}T123000Z" in unfolded
    page.get_by_role("button", name="新记一份").click()
    expect(page.get_by_label("按你自己的方式讲一遍")).to_have_value("")
    recording = io.BytesIO()
    with wave.open(recording, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(1)
        audio.setframerate(8000)
        audio.writeframes(bytes([128]) * 2400)
    page.get_by_label("本地音视频").set_input_files(
        {"name": "local.wav", "mimeType": "audio/wav", "buffer": recording.getvalue()}
    )
    page.locator("audio").evaluate("player => player.play()")
    assert not page.locator('[name="dimension"] option[value="D"]').evaluate('option => option.disabled')
    assert not posts and not errors, (posts, errors)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        with playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"),
                                        args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"]) as browser:
            check(os.environ.get("COACH_TEST_URL", "http://127.0.0.1:3000"), browser)
    print("Listener feedback, explicit evidence, local media and portable course reminder passed.")
