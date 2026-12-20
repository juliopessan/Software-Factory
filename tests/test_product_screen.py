"""Abre a tela no Chromium e executa as entradas via=browser do mapa.

Sem playwright, o discover da fabrica pula. Com FACTORY_SCREEN=required (job product-tests) a ausencia falha.
Com FACTORY_SCREEN_DIR definido, grava somente screenshots PNG (sem video) para analise do client-agent.
A espera e pelo texto esperado: o #lista ja existe vazio no HTML e um wait no elemento passaria cedo demais.
Execucao local. Nao e PASS da Factory: falta URL em --ref.
"""
import os
import re
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

from tests.test_product_live import Quiet, load_map

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    expect = sync_playwright = None


def screen_required():
    return os.environ.get("FACTORY_SCREEN") == "required"


def screenshot_path(screen_dir, feature_id, suffix=""):
    """Caminho PNG seguro dentro de screen_dir (sem traversal e sem video)."""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", str(feature_id or "screen")).strip("-") or "screen"
    return Path(screen_dir) / f"{safe}{suffix}.png"


def unexpected_console_errors(errors, expect_in):
    """Ignora o log padrao do Chromium para HTTP 400 quando o cenario espera #erro."""
    if expect_in != "#erro":
        return list(errors)
    return [e for e in errors if "status of 400" not in e]


@unittest.skipUnless(sync_playwright or screen_required(), "playwright ausente")
class TestProductScreen(unittest.TestCase):
    def test_filtro_na_tela(self):
        if sync_playwright is None:
            self.fail("FACTORY_SCREEN=required e o pacote playwright nao esta instalado")
        features = [f for f in load_map()["features"] if f.get("via") == "browser"]
        self.assertGreaterEqual(len(features), 1)
        screen_dir = os.environ.get("FACTORY_SCREEN_DIR", "").strip()
        if screen_dir:
            Path(screen_dir).mkdir(parents=True, exist_ok=True)
        httpd = HTTPServer(("127.0.0.1", 0), Quiet)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    for viewport_name, viewport in (("desktop", {"width": 1440, "height": 900}),
                                                    ("mobile", {"width": 390, "height": 844})):
                        ctx = browser.new_context(viewport=viewport)
                        page = ctx.new_page()
                        console_errors, page_errors = [], []
                        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                        page.on("pageerror", lambda err: page_errors.append(str(err)))
                        try:
                            for feature in features:
                                console_errors.clear()
                                page_errors.clear()
                                page.goto(f"http://127.0.0.1:{port}{feature['page']}")
                                for name, value in feature["fill"].items():
                                    page.locator(f'input[name="{name}"]').fill(value)
                                page.locator("#filtro button").click()
                                try:
                                    expect(page.locator(feature["expect_in"])).to_contain_text(feature["expect_text"], timeout=5000)
                                    overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1")
                                    self.assertFalse(overflow, f"{feature['id']} ({viewport_name}): overflow horizontal")
                                    unnamed = page.evaluate("""() => [...document.querySelectorAll('a, button')]
                                        .filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !(el.getAttribute('aria-label') || el.textContent || '').trim(); })
                                        .map(el => el.outerHTML.slice(0, 80))""")
                                    self.assertEqual(unnamed, [], f"{feature['id']} ({viewport_name}): elemento sem nome acessivel")
                                    self.assertEqual(page_errors, [], f"{feature['id']} ({viewport_name}): pageerror")
                                    self.assertEqual(unexpected_console_errors(console_errors, feature["expect_in"]), [],
                                                     f"{feature['id']} ({viewport_name}): console error")
                                except Exception:
                                    if screen_dir:
                                        page.screenshot(path=str(screenshot_path(screen_dir, feature.get("id"), f"-{viewport_name}-fail")), full_page=True)
                                    raise
                                if screen_dir and viewport_name == "desktop":
                                    page.screenshot(path=str(screenshot_path(screen_dir, feature.get("id"))), full_page=True)
                        finally:
                            ctx.close()
                finally:
                    browser.close()
        finally:
            httpd.shutdown()
            httpd.server_close()


class TestScreenshotPath(unittest.TestCase):
    def test_screenshot_path_is_png_and_sanitized(self):
        p = screenshot_path("/tmp/shots", "../../evil name", "-fail")
        self.assertEqual(p, Path("/tmp/shots/..-..-evil-name-fail.png"))
        self.assertEqual(p.parent, Path("/tmp/shots"))
        self.assertEqual(screenshot_path("/tmp/shots", "filtro-na-tela-lista"), Path("/tmp/shots/filtro-na-tela-lista.png"))

    def test_unexpected_console_errors_filters_expected_400_only(self):
        err400 = "Failed to load resource: the server responded with a status of 400 (Bad Request)"
        self.assertEqual(unexpected_console_errors([err400], "#erro"), [])
        self.assertEqual(unexpected_console_errors([err400], "#lista"), [err400])
        self.assertEqual(unexpected_console_errors([err400, "TypeError: x"], "#erro"), ["TypeError: x"])


if __name__ == "__main__":
    unittest.main()
