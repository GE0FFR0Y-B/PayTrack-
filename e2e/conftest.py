import os

import pytest
from playwright.sync_api import sync_playwright

BASE = os.environ.get("PAYTRACK_E2E_URL", "http://127.0.0.1:5173")


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1366, "height": 860}, locale="fr-FR", accept_downloads=True)
    pg = ctx.new_page()
    pg.set_default_timeout(15000)
    yield pg
    ctx.close()


@pytest.fixture(scope="session")
def base_url():
    return BASE
