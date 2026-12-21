import os
import pathlib
import time

import pytest
import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

BASE_URL = os.environ.get("BASE_URL", "http://localhost:5001")
SELENIUM_URL = os.environ.get("SELENIUM_URL")  # e.g. http://selenium:4444/wd/hub ; empty = local Chrome
SCREENSHOT_DIR = pathlib.Path(__file__).parent / "reports" / "screenshots"


@pytest.fixture(scope="session", autouse=True)
def wait_for_app():
    """Block until the frontend (and the services behind it) answer."""
    deadline = time.time() + 150
    while time.time() < deadline:
        try:
            if requests.get(BASE_URL + "/", timeout=3).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(3)
    pytest.exit("Application did not become ready in time", returncode=2)


@pytest.fixture
def base_url():
    return BASE_URL


@pytest.fixture
def driver(request):
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--window-size=1280,900")
    if SELENIUM_URL:
        drv = webdriver.Remote(command_executor=SELENIUM_URL, options=opts)
    else:
        drv = webdriver.Chrome(options=opts)
    drv.implicitly_wait(5)
    yield drv
    report = getattr(request.node, "rep_call", None)
    if report is not None and report.failed:  # screenshot only for failed tests
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        drv.save_screenshot(str(SCREENSHOT_DIR / f"{request.node.name}.png"))
    drv.quit()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, "rep_" + report.when, report)
