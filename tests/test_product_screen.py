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
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from urllib.parse import urlparse

from tests.test_product_live import Quiet, load_map

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    expect = sync_playwright = None


PEDIDOS = re.compile(r"/pedidos\?")
SEM_PEDIDOS = "Nenhum pedido encontrado"
LINHAS = [
    "#1 Ana - 30/11/2026 09:15 - R$ 120,00",
    "#2 Bruno - 01/12/2026 14:40 - R$ 89,90",
    "#3 Carla - 01/12/2026 18:05 - R$ 310,00",
    "#4 Davi - 02/12/2026 08:30 - R$ 45,50",
]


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


@contextmanager
def screen_session():
    """Servidor local + Chromium. Sem playwright falha: so chega aqui com FACTORY_SCREEN=required."""
    if sync_playwright is None:
        raise AssertionError("FACTORY_SCREEN=required e o pacote playwright nao esta instalado")
    httpd = HTTPServer(("127.0.0.1", 0), Quiet)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                yield browser, f"http://127.0.0.1:{httpd.server_address[1]}"
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def filtrar(page, inicio, fim, cliente=""):
    page.locator('input[name="inicio"]').fill(inicio)
    page.locator('input[name="fim"]').fill(fim)
    page.get_by_label("Cliente").fill(cliente)
    page.locator("#filtro button").click()


@unittest.skipUnless(sync_playwright or screen_required(), "playwright ausente")
class TestProductScreen(unittest.TestCase):
    def test_filtro_na_tela(self):
        features = [f for f in load_map()["features"] if f.get("via") == "browser"]
        self.assertGreaterEqual(len(features), 1)
        screen_dir = os.environ.get("FACTORY_SCREEN_DIR", "").strip()
        if screen_dir:
            Path(screen_dir).mkdir(parents=True, exist_ok=True)
        with screen_session() as (browser, base):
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
                        page.goto(base + feature["page"])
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

    def test_lista_aviso_e_erro(self):
        with screen_session() as (browser, base):
            # Fuso diferente de UTC: a data exibida nao pode ser convertida.
            ctx = browser.new_context(timezone_id="America/Sao_Paulo")
            try:
                page = ctx.new_page()
                page.goto(base + "/")
                rows = page.locator("#lista li")
                aviso = page.locator("#vazio")
                expect(rows).to_have_count(4)
                self.assertEqual(rows.all_text_contents(), LINHAS)
                expect(aviso).to_have_text("")

                filtrar(page, "2026-12-01T00:00", "2026-12-01T23:59")
                expect(rows).to_have_count(2)
                self.assertEqual(rows.all_text_contents(), LINHAS[1:3])

                filtrar(page, "2027-01-01T00:00", "2027-01-31T23:59")
                expect(aviso).to_have_text(SEM_PEDIDOS)
                expect(rows).to_have_count(0)

                filtrar(page, "2026-12-01T00:00", "2026-12-01T23:59")
                expect(rows).to_have_count(2)
                expect(aviso).to_have_text("")

                filtrar(page, "2027-01-01T00:00", "2027-01-31T23:59")
                expect(aviso).to_have_text(SEM_PEDIDOS)
                filtrar(page, "2026-12-02T00:00", "2026-12-01T00:00")
                expect(page.locator("#erro")).to_have_text("Filtro invalido: fim anterior ao inicio")
                expect(aviso).to_have_text("")
                expect(rows).to_have_count(0)
            finally:
                ctx.close()

    def test_filtro_por_cliente(self):
        with screen_session() as (browser, base):
            for viewport in ({"width": 1440, "height": 900}, {"width": 390, "height": 844}):
                ctx = browser.new_context(viewport=viewport)
                try:
                    page = ctx.new_page()
                    page.goto(base + "/")
                    rows = page.locator("#lista li")
                    aviso = page.locator("#vazio")
                    expect(rows).to_have_count(4)

                    filtrar(page, "", "", "  BRU ")
                    expect(rows).to_have_text([LINHAS[1]])
                    expect(aviso).to_have_text("")

                    filtrar(page, "2026-12-01T00:00", "2026-12-01T23:59", "carla")
                    expect(rows).to_have_text([LINHAS[2]])

                    filtrar(page, "", "", "zeca")
                    expect(aviso).to_have_text(SEM_PEDIDOS)
                    expect(rows).to_have_count(0)
                    self.assertFalse(page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1"))
                finally:
                    ctx.close()

    def test_resposta_antiga_nao_sobrescreve_a_nova(self):
        with screen_session() as (browser, base):
            ctx = browser.new_context()
            try:
                page = ctx.new_page()
                # Anota a URL depois que a tela consumiu o corpo: o setTimeout roda apos a continuacao do await.
                page.add_init_script("""
                    window.consumidas = [];
                    const original = Response.prototype.json;
                    Response.prototype.json = async function () {
                        const corpo = await original.call(this);
                        setTimeout(() => window.consumidas.push(this.url), 0);
                        return corpo;
                    };
                """)
                retidas = []
                # Query vazia e a carga inicial: fica retida ate o filtro responder.
                page.route(PEDIDOS, lambda route: route.continue_() if urlparse(route.request.url).query
                           else retidas.append(route))
                with page.expect_request(PEDIDOS):
                    page.goto(base + "/")
                filtrar(page, "2026-12-01T00:00", "2026-12-01T23:59")
                rows = page.locator("#lista li")
                expect(rows).to_have_count(2)
                self.assertEqual(len(retidas), 1)
                retidas[0].continue_()
                page.wait_for_function("() => window.consumidas.some(u => new URL(u).search === '')")
                self.assertEqual(rows.all_text_contents(), LINHAS[1:3])
            finally:
                ctx.close()

    def test_cliente_com_html_aparece_como_texto(self):
        with screen_session() as (browser, base):
            ctx = browser.new_context()
            try:
                page = ctx.new_page()
                pedido = {"id": 9, "cliente": "<img src=x><b>Eva</b>",
                          "criado_em": "2026-12-03T10:00:00", "total": 1234.5}
                page.route(PEDIDOS, lambda route: route.fulfill(json={"pedidos": [pedido]}))
                page.goto(base + "/")
                rows = page.locator("#lista li")
                expect(rows).to_have_count(1)
                self.assertEqual(rows.all_text_contents(),
                                 ["#9 <img src=x><b>Eva</b> - 03/12/2026 10:00 - R$ 1.234,50"])
                expect(page.locator("#lista li *")).to_have_count(0)
            finally:
                ctx.close()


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
