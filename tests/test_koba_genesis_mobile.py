from __future__ import annotations

from koba_genesis.panel import render_panel


def test_mobile_layout_contract() -> None:
    panel = render_panel(nonce="mobile-test-nonce-0123456789")
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in panel
    assert "body {\n  margin: 0;\n  min-width: 0;" in panel
    assert 'style="' not in panel
    assert ".w-100 { width: 100%; }" in panel

    mobile = panel.split("@media (max-width: 560px) {", 1)[1].split("</style>", 1)[0]
    assert ".rail { position: sticky; top: 0; z-index: 29;" in mobile
    assert ".topbar { position: sticky; top: 69px;" in mobile
    assert ".brand { justify-self: start; margin-left: 3px; font-size: 27px; }" in mobile
    # The mobile header is 69px rail + 72px topbar; the status strip starts at 141px.
    assert ".status-strip { grid-template-columns: 1fr 1fr; top: 141px; }" in mobile
    assert ".icon-button { width: 44px; height: 44px; }" in panel
    assert ".bottom-nav { height: 60px; bottom: 17px; border-radius: 18px; }" in mobile
    assert ".metric { min-height: 112px; padding: 13px; border-radius: 14px; }" in mobile


def test_panel_uses_a_script_and_style_nonce() -> None:
    nonce = "mobile-test-nonce-0123456789"
    panel = render_panel(nonce=nonce)
    assert f'<style nonce="{nonce}">' in panel
    assert f'<script nonce="{nonce}">' in panel
    assert panel.count('nonce="') == 2
