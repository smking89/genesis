from __future__ import annotations

import threading

import pytest

pytest.importorskip("playwright.sync_api")

from playwright.sync_api import sync_playwright  # noqa: E402

from koba_genesis.adapter import LocalServerAdapter  # noqa: E402
from koba_genesis.engine import GenesisEngine  # noqa: E402
from koba_genesis.service import GenesisService, make_server  # noqa: E402


def test_mobile_panel_in_chromium() -> None:
    service = GenesisService(
        GenesisEngine.demo(players=4, servers=2),
        LocalServerAdapter(),
        token="browser-mobile-token",
    )
    server = make_server(service, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}/panel"
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except Exception:
                try:
                    browser = playwright.chromium.launch(headless=True, channel="chrome")
                except Exception as exc:
                    pytest.skip(f"Chromium is not available: {exc}")
            try:
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.add_init_script(
                    "sessionStorage.setItem('genesis-operator-token', 'browser-mobile-token');"
                )
                console_errors: list[str] = []
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                response = page.goto(url, wait_until="domcontentloaded")
                assert response is not None and response.status == 200
                assert "nonce-" in response.headers.get("content-security-policy", "")
                page.wait_for_selector(".brand")

                for width in (390, 320):
                    page.set_viewport_size({"width": width, "height": 844})
                    page.wait_for_timeout(150)
                    metrics = page.evaluate(
                        """() => {
                          const brand = document.querySelector('.brand');
                          const rail = document.querySelector('.rail');
                          const topbar = document.querySelector('.topbar');
                          const status = document.querySelector('.status-strip');
                          return {
                            title: document.title,
                            brand: brand?.textContent?.trim(),
                            brandSize: brand ? getComputedStyle(brand).fontSize : '',
                            railTop: rail?.getBoundingClientRect().top,
                            topbarTop: topbar?.getBoundingClientRect().top,
                            topbarHeight: topbar?.getBoundingClientRect().height,
                            statusTop: status?.getBoundingClientRect().top,
                            overflow:
                              document.documentElement.scrollWidth >
                              document.documentElement.clientWidth,
                            styleSheets: document.styleSheets.length,
                          };
                        }"""
                    )
                    assert metrics["title"] == "GENESIS — AI Population Control"
                    assert metrics["brand"] == "GENESIS."
                    assert metrics["brandSize"] == "27px"
                    assert abs(metrics["railTop"]) <= 1
                    assert abs(metrics["topbarTop"] - 69) <= 1
                    assert metrics["statusTop"] >= 141
                    assert metrics["topbarHeight"] >= 69
                    assert metrics["overflow"] is False
                    assert metrics["styleSheets"] >= 1

                page.evaluate("window.scrollTo(0, 800)")
                page.wait_for_timeout(100)
                sticky = page.evaluate(
                    """() => {
                      const rail = document.querySelector('.rail');
                      const topbar = document.querySelector('.topbar');
                      const status = document.querySelector('.status-strip');
                      return {
                        railTop: rail?.getBoundingClientRect().top,
                        topbarTop: topbar?.getBoundingClientRect().top,
                        statusTop: status?.getBoundingClientRect().top,
                      };
                    }"""
                )
                assert abs(sticky["railTop"]) <= 1
                assert abs(sticky["topbarTop"] - 69) <= 1
                assert abs(sticky["statusTop"] - 141) <= 1

                assert console_errors == []
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
