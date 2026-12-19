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
                page = browser.new_page()
                try:
                    for feature in features:
                        page.goto(f"http://127.0.0.1:{port}{feature['page']}")
                        for name, value in feature["fill"].items():
                            page.locator(f'input[name="{name}"]').fill(value)
                        page.locator("#filtro button").click()
                        try:
                            expect(page.locator(feature["expect_in"])).to_contain_text(feature["expect_text"], timeout=5000)
                        except Exception:
                            if screen_dir:
                                page.screenshot(path=str(screenshot_path(screen_dir, feature.get("id"), "-fail")), full_page=True)
                            raise
                        if screen_dir:
                            page.screenshot(path=str(screenshot_path(screen_dir, feature.get("id"))), full_page=True)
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


if __name__ == "__main__":
    unittest.main()
