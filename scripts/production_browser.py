"""Browser acceptance for the owned production app, using only test-account state.
Requires Playwright and locally installed Chromium; no real credentials.
"""
import argparse,json,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);a=p.parse_args()
state=json.loads(a.state.read_text());form=state["forms"][0];base="https://frontend-gilt-eight-34.vercel.app"
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox","--disable-background-networking"])
    page=browser.new_page(viewport={"width":1440,"height":950})
    page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
    page.goto(base,timeout=60000)
    expect(page.get_by_role("heading",name="Your documents. Your knowledge. One intelligent workspace.")).to_be_visible()
    assert not page.get_by_text("Explore Live Demo").count();print("PASS desktop landing without sample",flush=True)
    page.goto(base+"/workspace",timeout=60000)
    expect(page.get_by_role("heading",name="Welcome back")).to_be_visible(timeout=60000);print("PASS workspace auth gate",flush=True)
    page.get_by_label("Email address").fill(form["email"])
    page.locator("input[autocomplete=current-password]").fill(form["password"])
    expect(page.get_by_role("button",name="Sign in",exact=True)).to_be_enabled(timeout=60000)
    page.get_by_role("button",name="Sign in",exact=True).click()
    expect(page.get_by_text("Private workspace",exact=True)).to_be_visible(timeout=60000)
    expect(page.get_by_text("aurora-test.txt",exact=True)).to_be_visible(timeout=30000)
    page.get_by_role("button",name="Ask documents",exact=True).click()
    expect(page.locator(".source-card").first).to_be_visible(timeout=30000)
    page.locator(".source-card").first.click()
    expect(page.get_by_role("complementary",name="Source inspector")).to_contain_text("seventeen violet notebooks")
    print("PASS desktop login, private document and clickable citation",flush=True)
    page.get_by_role("button",name="Close inspector").click()
    page.reload(timeout=60000);expect(page.get_by_text("Private workspace",exact=True)).to_be_visible(timeout=60000)
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.get_by_role("button",name="Toggle navigation").click()
    page.get_by_role("button",name="Documents",exact=True).click()
    expect(page.get_by_text("aurora-test.txt",exact=True)).to_be_visible(timeout=30000)
    print("PASS mobile navigation, private library and persisted session",flush=True)
    page.get_by_role("button",name="Toggle navigation").click()
    page.get_by_role("button",name="Sign out").click()
    expect(page.get_by_role("heading",name="Welcome back")).to_be_visible(timeout=60000)
    print("PASS UI logout",flush=True);browser.close()
