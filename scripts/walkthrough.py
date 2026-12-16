"""Record a browser walkthrough against a disposable local demo."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8790"
OUTPUT = Path("walkthrough")


def verify_mobile(browser):
    context = browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="light")
    page = context.new_page()
    page.goto(BASE)
    expect(page.locator(".mobile-tabs")).to_be_visible()
    page.get_by_role("button", name="Dark mode").click()
    page.get_by_role("button", name="Calendar").click()
    expect(page.locator(".date-strip.expanded")).to_be_visible()
    page.locator(".day").nth(1).click()
    page.locator(".discovery summary").click()
    page.get_by_role("button", name="Harbour Football Park", exact=True).click()
    page.get_by_role("button", name="Zoom in").click()
    expect(page.locator(".map-availability span")).to_contain_text("Open slots")
    page.locator(".venue-list a").click()
    expect(page.locator(".day").nth(1)).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".pitch-card h3")).to_have_text("Harbour Pitch")
    for lang in ("hi", "mr", "en"):
        page.locator(".prefs select").select_option(lang)
        expect(page.locator("html")).to_have_attribute("lang", lang)
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
        expect(page.locator(".pitch-card")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    context.close()


def record(browser):
    context = browser.new_context(
        viewport={"width": 1280, "height": 900},
        record_video_dir=str(OUTPUT),
        record_video_size={"width": 1280, "height": 900},
    )
    page = context.new_page()
    page.goto(BASE, wait_until="domcontentloaded")
    page.locator(".day").nth(1).click()
    page.locator(".time:enabled").first.click()
    page.get_by_label("Organizer name").fill("Sam")
    page.get_by_label("Mobile number").fill("9000000000")
    page.get_by_label("Verification code").fill("123456")
    page.get_by_text("Hold slot and continue").click()
    page.get_by_text("Pay demo advance").click()
    expect(page.get_by_role("heading", name="Share the game")).to_be_visible()
    with page.expect_download() as saved:
        page.get_by_role("button", name="Download PNG").click()
    assert saved.value.suggested_filename == "turf-match.png"
    assert saved.value.path().read_bytes().startswith(b"\x89PNG")
    link = page.get_by_label("Game link").input_value()
    mobile = browser.new_context(viewport={"width": 390, "height": 844}, record_video_dir=str(OUTPUT))
    player = mobile.new_page()
    player.goto(link, wait_until="domcontentloaded")
    player.get_by_label("Display name").fill("Alex")
    player.locator(".button-row button").first.click()
    player.get_by_role("button", name="Pay", exact=False).click()
    expect(player.get_by_role("button", name="Pay", exact=False)).to_have_count(0)
    expect(page.get_by_role("cell", name="Alex")).to_be_visible(timeout=12000)
    page.get_by_role("link", name="My games").click()
    expect(page.get_by_role("heading", name="My games")).to_be_visible()
    page.get_by_role("link", name="Owner desk").click()
    page.get_by_label("Local demo PIN").fill("246810")
    page.get_by_text("Open owner desk").click()
    page.locator(".day").nth(1).click()
    expect(page.get_by_role("cell", name="Sam", exact=True)).to_be_visible()
    page.get_by_text("View reminders and payments").click()
    expect(page.get_by_text("Reminder previews")).to_be_visible()
    page.get_by_text("View analytics and activity").click()
    expect(page.get_by_text("Occupancy and test payments")).to_be_visible()
    page.get_by_role("link", name="Check in", exact=True).first.click()
    page.get_by_role("button", name="Mark arrived").first.click()
    expect(page.get_by_text("1 of 2 arrived")).to_be_visible()
    mobile.close()
    context.close()
    page.video.save_as(OUTPUT / "organizer-owner.webm")
    player.video.save_as(OUTPUT / "player.webm")
    print("Walkthrough ready. Restart the demo and open /demo to play both recordings.")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            verify_mobile(browser)
            record(browser)
        finally:
            browser.close()
