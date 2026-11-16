"""Dependency-free GENESIS internal operations dashboard."""

from __future__ import annotations

import secrets

_WIDTH_CLASSES = "".join(f".w-{value} {{ width: {value}%; }}" for value in range(101))


def render_panel(nonce: str | None = None) -> str:
    nonce = nonce or secrets.token_urlsafe(16)
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GENESIS — AI Population Control</title>
<style nonce="__CSP_NONCE__">
:root {
  color-scheme: light;
  --paper: #f6f7f9;
  --sheet: #ffffff;
  --card: #ffffff;
  --ink: #0b0b0b;
  --muted: #586070;
  --line: #e3e5ea;
  --line-strong: #d9dce1;
  --accent: #f80801;
  --accent-soft: #fff1ef;
  --warm: #d97706;
  --hot: #f80801;
  --blue: #3b82f6;
  --data-ai: #5f6b7a;
  --mono: "SFMono-Regular", "Cascadia Code", "Roboto Mono", Consolas, monospace;
  --sans: Inter, "Neue Haas Grotesk", "Helvetica Neue", Helvetica, Arial, sans-serif;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  min-width: 0;
  min-height: 100vh;
  background:
    radial-gradient(circle at 88% 5%, rgba(248,8,1,.08), transparent 27rem),
    linear-gradient(180deg, #ffffff 0%, var(--paper) 55%, #ffffff 100%);
  color: var(--ink);
  font: 14px/1.45 var(--sans);
  -webkit-font-smoothing: antialiased;
}
.panel-head.flush { padding: 0; }
.activity-list.flush-x { padding-left: 0; padding-right: 0; }
.mt-14 { margin-top: 14px; }
.stats-grid.split-even { grid-template-columns: 1fr 1fr; }
.inline-note { font: 10px var(--sans); color: var(--muted); }
.roster-label { width: 100%; font-size: 10px; color: var(--muted); text-transform: uppercase; }
__WIDTH_CLASSES__
button, input, select { font: inherit; }
button { color: inherit; }
button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible {
  outline: 3px solid var(--blue);
  outline-offset: 2px;
}
.app {
  width: calc(100% - 32px);
  max-width: 1680px;
  min-height: calc(100vh - 32px);
  margin: 16px auto;
  display: grid;
  grid-template-columns: 170px minmax(0, 1fr);
  position: relative;
  overflow: hidden;
  overflow: clip;
  background: var(--sheet);
  border: 1px solid var(--line);
  box-shadow: 0 24px 70px rgba(11,11,11,.08);
}
.rail {
  position: sticky;
  top: 0;
  align-self: start;
  height: calc(100vh - 32px);
  z-index: 5;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 22px 12px 18px;
  background: rgba(255,255,255,.94);
  border-right: 1px solid var(--line);
}
.rail::after {
  content: "";
  position: absolute;
  inset: 0 9px auto auto;
  width: 1px;
  height: 100%;
  background: linear-gradient(transparent, rgba(0,0,0,.08), transparent);
}
.rail-link {
  width: 100%;
  min-height: 86px;
  padding: 12px 6px 10px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 0;
  border-radius: 17px;
  background: transparent;
  font-size: 14px;
  font-weight: 850;
  letter-spacing: -.025em;
  cursor: pointer;
  transition: background .18s ease, transform .18s ease, box-shadow .18s ease;
}
.rail-link svg { width: 32px; height: 32px; }
.rail-link:hover { background: #f6f7f9; transform: translateY(-1px); }
.rail-link.active {
  background: var(--accent);
  color: #fff;
  box-shadow: 0 8px 20px rgba(248,8,1,.22);
}
.rail-foot {
  margin-top: auto;
  padding: 14px 4px 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font: 10px/1.4 var(--mono);
  letter-spacing: .06em;
  text-transform: uppercase;
}
.rail-foot strong { color: var(--ink); font-weight: 600; }
.workspace { min-width: 0; display: flex; flex-direction: column; }
.topbar {
  position: sticky;
  top: 0;
  z-index: 27;
  min-height: 98px;
  padding: 18px 28px;
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 16px;
  border-bottom: 1px solid var(--line);
  background: rgba(255,255,255,.86);
  backdrop-filter: blur(12px);
}
.top-meta { display: flex; align-items: center; gap: 9px; min-width: 0; }
.top-meta .eyebrow { white-space: nowrap; }
.live-dot {
  width: 9px;
  height: 9px;
  flex: 0 0 auto;
  border: 1px solid var(--ink);
  border-radius: 50%;
  background: #d6d6cf;
}
.live-dot.online { background: #16a34a; box-shadow: 0 0 0 3px rgba(22,163,74,.16); }
.brand {
  justify-self: center;
  margin: 0;
  font-size: clamp(36px, 4vw, 56px);
  line-height: .8;
  font-weight: 900;
  letter-spacing: -.075em;
}
.brand-mark { color: var(--accent); }
.top-actions { justify-self: end; display: flex; align-items: center; gap: 8px; }
.icon-button {
  width: 45px;
  height: 45px;
  display: inline-grid;
  place-items: center;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--card);
  box-shadow: 0 2px 0 rgba(0,0,0,.08);
  cursor: pointer;
  transition: transform .16s ease, background .16s ease;
}
.icon-button:hover { transform: translateY(-2px); background: var(--accent-soft); }
.icon-button svg { width: 25px; height: 25px; }
.icon-button.spinning svg { animation: spin .8s linear infinite; }
.menu-popover {
  position: absolute;
  z-index: 40;
  top: 78px;
  right: 24px;
  width: 230px;
  padding: 7px;
  background: var(--card);
  border: 1.5px solid var(--ink);
  border-radius: 16px;
  box-shadow: 0 18px 44px rgba(11,11,11,.12);
}
.menu-popover button, .menu-popover a {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 11px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--ink);
  font: 12px/1.2 var(--sans);
  font-weight: 750;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
}
.menu-popover button:hover, .menu-popover a:hover { background: #f1f1e9; }
.menu-popover small { color: var(--muted); font: 10px var(--mono); }
.content {
  width: 100%;
  max-width: 1320px;
  margin: 0 auto;
  padding: 30px 32px 148px;
}
.view { display: none; animation: rise .22s ease both; }
.view.active { display: block; }
.eyebrow {
  margin: 0;
  color: var(--muted);
  font: 700 10px/1.3 var(--mono);
  letter-spacing: .14em;
  text-transform: uppercase;
}
.eyebrow b { color: var(--ink); }
.hero .eyebrow, .view-head .eyebrow { color: var(--accent); }
.hero {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 28px;
  margin: 4px 0 26px;
}
.hero-copy { max-width: 760px; }
.hero h2, .view-head h2 {
  margin: 10px 0 11px;
  font-size: clamp(38px, 4.3vw, 64px);
  line-height: .92;
  font-weight: 900;
  letter-spacing: -.07em;
}
.hero h2 em {
  font-style: normal;
  display: inline-block;
  color: var(--accent);
}
.lede {
  max-width: 580px;
  margin: 0;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.55;
}
.definition {
  max-width: 780px;
  margin: 0 0 8px;
  color: var(--ink);
  font-size: 17px;
  line-height: 1.5;
  font-weight: 650;
  letter-spacing: -.015em;
}
.scope-note {
  max-width: 720px;
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.5;
}
.status-strip {
  position: sticky;
  top: 98px;
  z-index: 25;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1px;
  margin: 0 0 16px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--line);
  box-shadow: 0 8px 24px rgba(11,11,11,.08);
}
.status-item { min-width: 0; padding: 11px 14px; background: var(--card); }
.status-item span {
  display: block;
  color: var(--muted);
  font: 700 8px var(--mono);
  letter-spacing: .1em;
  text-transform: uppercase;
}
.status-item b { display: block; margin-top: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.status-item b.good { color: #15803d; }
.status-item b.bad { color: var(--hot); }
.overview-connect {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin: 0 0 14px;
  padding: 15px 17px;
}
.overview-connect b { display: block; font-size: 13px; }
.overview-connect p { margin: 3px 0 0; color: var(--muted); font-size: 11px; }
.overview-connect .token-form { flex: 1 1 360px; max-width: 520px; }
.primary-actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 2px 0 17px; }
.metrics.five { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.overview-stack { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.learning-list { display: flex; flex-direction: column; gap: 0; margin: 0; padding: 8px 20px 13px; list-style: none; }
.learning-list li { display: flex; justify-content: space-between; gap: 14px; padding: 9px 0; border-bottom: 1px dashed var(--line); font-size: 11px; }
.learning-list li:last-child { border-bottom: 0; }
.learning-list span { color: var(--muted); }
.learning-list b { font: 800 12px var(--sans); text-align: right; }
.learning-list b.long { max-width: 60%; font-size: 10px; font-weight: 650; line-height: 1.35; }
.health-lead { padding: 17px 19px; font-size: 17px; font-weight: 850; letter-spacing: -.02em; }
.meter-help { display: block; margin-top: 4px; color: var(--muted); font-size: 9px; }
.server-fullness { margin: 16px 0 13px; padding: 12px 13px; border: 1px solid var(--line); border-radius: 12px; background: #fafaf5; }
.fullness-top { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.fullness-top b { font: 900 25px/1 var(--sans); letter-spacing: -.055em; }
.fullness-top span { color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.fullness-track { display: flex; height: 12px; margin-top: 9px; overflow: hidden; border: 1px solid var(--line); border-radius: 99px; background: #f0f0e8; }
.fullness-track i { display: block; height: 100%; flex: 0 0 auto; }
.fullness-ai { background: var(--data-ai); }
.fullness-human { background: var(--accent); }
.fullness-waiting { background: repeating-linear-gradient(135deg, #b8b8ad 0 4px, #e7e7de 4px 8px); }
.fullness-key { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 7px; color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.fullness-key i { display: inline-block; width: 7px; height: 7px; margin-right: 4px; border-radius: 2px; }
.presence-panel { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }
.presence-grid { display: grid; grid-template-columns: minmax(150px, 1fr) minmax(160px, 1fr); gap: 9px; align-items: end; }
.presence-target { padding: 9px 10px; border: 1px solid var(--line); border-radius: 10px; background: #fafaf5; }
.presence-target span { display: block; color: var(--muted); font: 8px var(--mono); letter-spacing: .08em; text-transform: uppercase; }
.presence-target b { display: block; margin-top: 4px; font-size: 13px; }
.presence-target small { display: block; margin-top: 2px; color: var(--muted); font-size: 9px; }
.presence-warning { margin: 10px 0 0; padding: 8px 10px; border-left: 3px solid var(--warm); border-radius: 6px; background: #fff9e7; color: #6e5210; font-size: 10px; line-height: 1.4; }
.citizen-table { overflow-x: auto; }
.citizen-head, .citizen-row {
  min-width: 780px;
  display: grid;
  grid-template-columns: minmax(210px, 1.55fr) 125px minmax(135px, 1fr) minmax(120px, .9fr) 98px 92px;
  align-items: center;
  gap: 10px;
}
.citizen-head {
  padding: 10px 16px;
  border-bottom: 1px solid var(--line);
  background: #fafaf5;
  color: var(--muted);
  font: 700 8px var(--mono);
  letter-spacing: .08em;
  text-transform: uppercase;
}
.citizen-row { padding: 11px 16px; border-bottom: 1px solid var(--line); }
.citizen-row:last-child { border-bottom: 0; }
.citizen-row:hover { background: #fafaf3; }
.citizen-name { min-width: 0; display: flex; align-items: center; gap: 9px; }
.citizen-name b { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.citizen-name small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--muted); font: 9px var(--mono); }
.citizen-cell { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--muted); font-size: 11px; }
.citizen-cell strong { color: var(--ink); font-weight: 750; }
.mood-pill { display: inline-block; padding: 4px 7px; border-radius: 999px; font: 700 8px var(--mono); text-transform: uppercase; }
.mood-calm { background: #e9f9ee; color: #15803d; }
.mood-excited { background: #fff3d5; color: #9b6b09; }
.mood-stressed { background: #fff0e2; color: #b45309; }
.mood-angry { background: #fff0f0; color: #b32e2e; }
.mood-vengeful { background: #f7e8ff; color: #7e22ce; }
.mood-grieving { background: #edf1ff; color: #304eb6; }
.mood-generous { background: #e8f7ff; color: #0369a1; }
.mood-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 0 2px 10px; color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.event-form { display: grid; gap: 10px; margin-top: 16px; }
.event-form label { display: grid; gap: 5px; color: var(--muted); font: 700 9px var(--mono); letter-spacing: .06em; text-transform: uppercase; }
.event-form select, .event-form input { width: 100%; height: 41px; padding: 0 10px; border: 1.5px solid var(--line-strong); border-radius: 9px; background: #fafaf5; color: var(--ink); font: 12px var(--sans); }
.event-form .primary-button { justify-self: start; margin-top: 2px; }
.hero-status {
  width: 286px;
  flex: 0 0 auto;
  padding: 19px;
  background: var(--card);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: 20px;
  box-shadow: 0 14px 38px rgba(11,11,11,.08);
}
.hero-status .status-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.hero-status .status-top span { font: 700 9px var(--mono); letter-spacing: .14em; color: var(--accent); text-transform: uppercase; }
.status-orb {
  width: 15px;
  height: 15px;
  border: 1px solid var(--line-strong);
  border-radius: 50%;
  background: #d9dce1;
}
.status-orb.online { background: #16a34a; box-shadow: 0 0 0 4px rgba(22,163,74,.14); }
.hero-status strong {
  display: block;
  margin: 18px 0 4px;
  font-size: 38px;
  line-height: .9;
  letter-spacing: -.055em;
}
.hero-status .status-copy { color: var(--muted); font-size: 12px; min-height: 2.8em; }
.hero-status .status-foot {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-top: 14px;
  padding-top: 11px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font: 10px var(--mono);
  text-transform: uppercase;
}
.banner {
  margin: 12px 0 18px;
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-left: 4px solid var(--line-strong);
  border-radius: 10px;
  background: var(--card);
  color: var(--muted);
  font-size: 12px;
  line-height: 1.45;
}
.banner.ok { border-left-color: #7dbc47; background: #f2ffe9; color: #31561e; }
.banner.warning { border-left-color: var(--warm); background: #fff9e7; color: #6e5210; }
.banner.critical { border-left-color: var(--hot); background: #fff0f0; color: #8b2525; }
.metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 16px 0;
}
.metric {
  position: relative;
  min-height: 132px;
  padding: 16px 17px 14px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 18px;
  box-shadow: 0 8px 24px rgba(11,11,11,.05);
}
.metric::after {
  content: "";
  position: absolute;
  right: -22px;
  bottom: -34px;
  width: 96px;
  height: 96px;
  border: 1px solid var(--line);
  border-radius: 50%;
}
.metric .metric-label { position: relative; z-index: 1; color: var(--muted); font: 700 9px var(--mono); letter-spacing: .13em; text-transform: uppercase; }
.metric .metric-value { position: relative; z-index: 1; margin: 10px 0 6px; font-size: 42px; line-height: .9; font-weight: 950; letter-spacing: -.07em; }
.metric .metric-note { position: relative; z-index: 1; color: var(--muted); font-size: 11px; }
.metric.attention { background: #fff9e7; border-color: #efd49a; }
.metric.attention .metric-label { color: #9b6b09; }
.metric.attention .metric-value { color: #7a5200; }
.overview-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(300px, .85fr); gap: 14px; }
.panel {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 20px;
  box-shadow: 0 8px 24px rgba(11,11,11,.05);
}
.panel-pad { padding: 20px; }
.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 19px 20px 0;
}
.panel-head h3 { margin: 0; font-size: 16px; letter-spacing: -.035em; }
.panel-head p { margin: 4px 0 0; color: var(--muted); font-size: 11px; }
.panel-head .eyebrow { padding-top: 2px; }
.text-button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 0;
  border: 0;
  background: transparent;
  font: 700 10px var(--mono);
  letter-spacing: .05em;
  text-transform: uppercase;
  cursor: pointer;
}
.text-button:hover { text-decoration: underline; text-underline-offset: 4px; }
.population-chart { padding: 15px 20px 8px; display: flex; flex-direction: column; gap: 14px; min-height: 218px; }
.pop-row { display: grid; grid-template-columns: minmax(112px, .8fr) minmax(130px, 2fr) 70px; align-items: center; gap: 12px; }
.pop-name { min-width: 0; }
.pop-name b { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-size: 12px; letter-spacing: -.01em; }
.pop-name span { display: block; color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.pop-track {
  height: 22px;
  display: flex;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: #f1f1ea;
}
.pop-ai { background: var(--data-ai); }
.pop-human { background: var(--accent); border-left: 1px solid rgba(0,0,0,.16); }
.pop-queued { background: repeating-linear-gradient(135deg, #b8b8ad 0 4px, #e7e7de 4px 8px); border-left: 1px solid rgba(0,0,0,.16); }
.pop-value { text-align: right; font: 900 15px var(--mono); }
.pop-value span { display: block; color: var(--muted); font: 9px var(--mono); font-weight: 400; }
.chart-legend { display: flex; flex-wrap: wrap; gap: 13px; padding: 0 20px 17px; color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.chart-legend i { display: inline-block; width: 8px; height: 8px; margin-right: 4px; border-radius: 2px; vertical-align: -1px; }
.legend-ai { background: var(--data-ai); }
.legend-human { background: var(--accent); }
.legend-queued { background: #c8c8bd; }
.activity-list { list-style: none; margin: 0; padding: 13px 20px 12px; }
.activity-item { display: grid; grid-template-columns: 29px minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 11px 0; border-bottom: 1px dashed var(--line); }
.activity-item:last-child { border-bottom: 0; }
.activity-icon { width: 29px; height: 29px; display: grid; place-items: center; border: 1px solid var(--line); border-radius: 9px; background: #f4f4ed; font: 800 10px var(--mono); }
.activity-icon.warm { background: var(--accent-soft); border-color: #c6de83; }
.activity-icon.hot { background: #fff0f0; border-color: #f2c0c0; color: #b32e2e; }
.activity-icon.cool { background: #edf1ff; border-color: #cfd8ff; color: #304eb6; }
.activity-item b { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-size: 12px; font-weight: 800; }
.activity-item small { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: var(--muted); font-size: 10px; }
.activity-item time { color: var(--muted); font: 9px var(--mono); white-space: nowrap; }
.section-head { display: flex; align-items: baseline; justify-content: space-between; gap: 15px; margin: 26px 2px 12px; }
.section-head h3 { margin: 0; font-size: 15px; letter-spacing: -.03em; }
.section-head p { margin: 3px 0 0; color: var(--muted); font-size: 11px; }
.server-strip { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.server-mini {
  padding: 16px;
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 17px;
  box-shadow: 0 8px 24px rgba(11,11,11,.05);
  cursor: pointer;
  transition: transform .18s ease, box-shadow .18s ease;
}
.server-mini:hover { transform: translateY(-3px); box-shadow: 0 12px 30px rgba(11,11,11,.09); }
.server-mini header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.server-mini header b { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-size: 13px; }
.server-mini header span { color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.server-mini .mini-pop { margin: 18px 0 10px; font: 950 30px/1 var(--sans); letter-spacing: -.06em; }
.server-mini .mini-pop small { color: var(--muted); font: 10px var(--mono); letter-spacing: 0; }
.mini-track { height: 7px; overflow: hidden; background: #eeeeE7; border-radius: 99px; }
.mini-track i { display: block; height: 100%; background: var(--accent); }
.mini-meta { display: flex; justify-content: space-between; gap: 8px; margin-top: 8px; color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.view-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; margin: 2px 0 19px; }
.view-head h2 { margin: 8px 0 0; font-size: clamp(34px, 3.7vw, 52px); }
.view-head p { max-width: 700px; margin: 5px 0 0; color: var(--muted); }
.view-head .head-actions { display: flex; gap: 8px; flex: 0 0 auto; }
.research-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }
.research-card { padding: 18px; }
.research-card h3 { margin: 0; font-size: 18px; letter-spacing: -.045em; }
.research-kicker { margin: 0 0 3px; color: var(--muted); font: 9px var(--mono); letter-spacing: .1em; text-transform: uppercase; }
.research-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.research-status { flex: 0 0 auto; padding: 4px 7px; border-radius: 7px; background: #f0f0e8; color: var(--muted); font: 700 8px var(--mono); letter-spacing: .07em; text-transform: uppercase; }
.research-status.experimental { background: #fff1d6; color: #9a5b00; }
.research-status.implemented, .research-status.production { background: #e8f8ee; color: #18794e; }
.research-note { min-height: 3.2em; margin: 10px 0; color: var(--muted); font-size: 11px; }
.research-caps { display: flex; flex-wrap: wrap; gap: 5px; }
.research-cap { padding: 3px 6px; border-radius: 6px; background: #f0f0e8; color: var(--muted); font: 8px var(--mono); text-transform: uppercase; }
.research-cap.on { background: var(--accent-soft); color: var(--accent); }
.research-card details { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--line); }
.research-card summary { cursor: pointer; color: var(--ink); font: 700 10px var(--mono); letter-spacing: .04em; text-transform: uppercase; }
.research-card h4 { margin: 12px 0 4px; color: var(--muted); font: 700 8px var(--mono); letter-spacing: .08em; text-transform: uppercase; }
.research-card ul { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
.research-card li { color: var(--muted); font-size: 10px; }
.research-blockers li { padding: 5px 7px; border-radius: 6px; background: #fff7e8; color: #7c4a00; }
.research-sources a { color: var(--accent); font-size: 10px; text-decoration: none; }
.research-sources a:hover { text-decoration: underline; }
.research-foot { margin: 12px 0 0; color: var(--muted); font: 8px var(--mono); letter-spacing: .04em; text-transform: uppercase; }
.split { display: grid; grid-template-columns: minmax(0, 1fr) minmax(300px, .72fr); gap: 14px; align-items: start; }
.setup-stack { display: flex; flex-direction: column; gap: 14px; }
.setup-card { padding: 21px; }
.setup-card h3 { margin: 0 0 5px; font-size: 17px; letter-spacing: -.04em; }
.setup-card > p { margin: 0 0 15px; color: var(--muted); font-size: 12px; }
.token-form { display: flex; gap: 8px; }
.token-form input {
  min-width: 0;
  flex: 1;
  height: 42px;
  padding: 0 12px;
  border: 1.5px solid var(--line-strong);
  border-radius: 10px;
  background: #f8f8f2;
  color: var(--ink);
  font: 12px var(--mono);
}
.primary-button, .secondary-button {
  min-height: 40px;
  padding: 0 14px;
  border: 1.5px solid var(--line-strong);
  border-radius: 999px;
  font: 750 11px var(--sans);
  cursor: pointer;
  transition: transform .15s ease, box-shadow .15s ease;
}
.primary-button { background: var(--card); border-color: var(--ink); color: var(--ink); box-shadow: 0 2px 0 rgba(0,0,0,.06); }
.primary-button.accent { background: var(--accent); border-color: var(--accent); color: #fff; box-shadow: 0 6px 16px rgba(248,8,1,.18); }
.secondary-button { background: var(--card); }
.primary-button:hover, .secondary-button:hover { transform: translateY(-1px); box-shadow: 0 8px 20px rgba(11,11,11,.09); }
.primary-button.accent:hover { box-shadow: 0 8px 20px rgba(248,8,1,.24); }
.primary-button:disabled, .secondary-button:disabled { opacity: .5; cursor: wait; transform: none; }
.setup-note { margin: 11px 0 0; color: var(--muted); font-size: 10px; }
.fact-list { margin: 0; }
.fact { display: flex; justify-content: space-between; gap: 18px; padding: 11px 0; border-bottom: 1px solid var(--line); }
.fact:last-child { border-bottom: 0; }
.fact dt { color: var(--muted); font: 10px var(--mono); text-transform: uppercase; }
.fact dd { margin: 0; text-align: right; font: 650 11px var(--mono); }
.fact dd.good { color: #4f8b2b; }
.fact dd.warn { color: #9b6b09; }
.code-line {
  overflow: auto;
  margin: 13px 0 0;
  padding: 11px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: #f2f2eb;
  color: #4a4a44;
  font: 10px/1.5 var(--mono);
  white-space: nowrap;
}
.setup-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.server-list { display: flex; flex-direction: column; gap: 13px; }
.server-card { padding: 19px 20px; }
.server-card header { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.server-card h3 { margin: 0; font-size: 20px; letter-spacing: -.045em; }
.server-card .server-sub { margin: 4px 0 0; color: var(--muted); font: 10px var(--mono); text-transform: uppercase; }
.boost-badge {
  flex: 0 0 auto;
  padding: 6px 9px;
  border: 1px solid #ffc9c4;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
  font: 800 9px var(--mono);
  letter-spacing: .05em;
  text-transform: uppercase;
}
.server-stat-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 17px 0 14px; }
.server-stat { padding: 9px 10px; border: 1px solid var(--line); border-radius: 10px; background: #fafaf5; }
.server-stat span { display: block; color: var(--muted); font: 8px var(--mono); letter-spacing: .09em; text-transform: uppercase; }
.server-stat b { display: block; margin-top: 4px; font: 900 19px var(--sans); letter-spacing: -.04em; }
.server-bar { height: 11px; overflow: hidden; border: 1px solid var(--line); border-radius: 99px; background: #f0f0e8; }
.server-bar i { display: block; height: 100%; background: linear-gradient(90deg, var(--ink) 0 55%, var(--accent) 55% 100%); }
.server-roster { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 12px; min-height: 24px; }
.roster-chip { padding: 4px 7px; border: 1px solid var(--line); border-radius: 6px; background: #fafaf5; font: 9px var(--mono); }
.roster-chip.more { color: var(--muted); border-style: dashed; }
.server-controls { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; margin-top: 15px; padding-top: 13px; border-top: 1px solid var(--line); }
.field { display: flex; flex-direction: column; gap: 5px; }
.field label { color: var(--muted); font: 8px var(--mono); letter-spacing: .09em; text-transform: uppercase; }
.field select {
  height: 37px;
  min-width: 116px;
  padding: 0 8px;
  border: 1.5px solid var(--line-strong);
  border-radius: 8px;
  background: #fafaf5;
  color: var(--ink);
  font: 10px var(--mono);
}
.server-controls .secondary-button { margin-left: 0; }
.health-summary { display: grid; grid-template-columns: 1.1fr .9fr; gap: 14px; align-items: start; }
.health-meters { display: flex; flex-direction: column; gap: 16px; margin-top: 16px; }
.meter-head { display: flex; justify-content: space-between; gap: 10px; margin-bottom: 6px; color: var(--muted); font: 9px var(--mono); letter-spacing: .08em; text-transform: uppercase; }
.meter-head b { color: var(--ink); font-weight: 700; }
.meter-track { height: 10px; overflow: hidden; border: 1px solid var(--line); border-radius: 99px; background: #f0f0e8; }
.meter-fill { height: 100%; background: #16a34a; }
.meter-fill.warning { background: var(--warm); }
.meter-fill.critical { background: var(--hot); }
.health-table { width: 100%; border-collapse: collapse; margin-top: 11px; }
.health-table th { padding: 0 8px 8px 0; color: var(--muted); font: 8px var(--mono); letter-spacing: .08em; text-align: left; text-transform: uppercase; }
.health-table td { padding: 9px 8px 9px 0; border-top: 1px solid var(--line); font: 10px var(--mono); }
.health-table td:first-child { font-family: var(--sans); font-size: 12px; font-weight: 800; }
.stats-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.stat-tile { padding: 15px; border: 1px solid var(--line); border-radius: 13px; background: #fafaf5; }
.stat-tile span { display: block; color: var(--muted); font: 8px var(--mono); letter-spacing: .08em; text-transform: uppercase; }
.stat-tile b { display: block; margin-top: 6px; font: 900 29px/1 var(--sans); letter-spacing: -.055em; }
.stats-columns { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 14px; }
.ledger { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.ledger span { padding: 6px 8px; border: 1px solid var(--line); border-radius: 7px; color: var(--muted); font: 9px var(--mono); }
.ledger b { color: var(--ink); }
.learning-copy { margin: 11px 0 0; color: var(--muted); font-size: 12px; line-height: 1.6; }
.learning-copy b { color: var(--ink); }
.event-mix { display: flex; flex-direction: column; gap: 10px; margin-top: 13px; }
.mix-row { display: grid; grid-template-columns: 110px 1fr 28px; align-items: center; gap: 8px; font: 9px var(--mono); text-transform: uppercase; }
.mix-row span:first-child { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: var(--muted); }
.mix-track { height: 7px; overflow: hidden; border-radius: 99px; background: #f0f0e8; }
.mix-track i { display: block; height: 100%; background: var(--data-ai); }
.mix-row b { text-align: right; font-weight: 600; }
.npc-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
.search-box { position: relative; flex: 1 1 240px; }
.search-box svg { position: absolute; left: 11px; top: 50%; width: 16px; height: 16px; transform: translateY(-50%); pointer-events: none; }
.search-box input {
  width: 100%;
  height: 40px;
  padding: 0 12px 0 34px;
  border: 1.5px solid var(--line-strong);
  border-radius: 10px;
  background: var(--card);
  color: var(--ink);
  font-size: 12px;
}
.segmented { display: flex; padding: 3px; border: 1px solid var(--line-strong); border-radius: 10px; background: #f2f2eb; }
.segmented button { height: 32px; padding: 0 10px; border: 0; border-radius: 7px; background: transparent; color: var(--muted); font: 700 9px var(--mono); text-transform: uppercase; cursor: pointer; }
.segmented button.active { background: var(--accent); color: #fff; }
.npc-filter { height: 40px; max-width: 190px; padding: 0 8px; border: 1.5px solid var(--line-strong); border-radius: 10px; background: var(--card); color: var(--ink); font: 10px var(--mono); }
.npc-count { margin: 0 2px 9px; color: var(--muted); font: 9px var(--mono); text-transform: uppercase; }
.npc-list { overflow: hidden; border: 1px solid var(--line); border-radius: 17px; background: var(--card); box-shadow: 0 8px 24px rgba(11,11,11,.05); }
.npc-list.citizen-table { overflow-x: auto; }
.npc-row { display: grid; grid-template-columns: 40px minmax(0, 1fr) auto; align-items: center; gap: 11px; padding: 12px 16px; border-bottom: 1px solid var(--line); }
.npc-row:last-child { border-bottom: 0; }
.npc-row:hover { background: #fafaf3; }
.avatar {
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  border: 1px solid var(--ink);
  border-radius: 12px;
  background: var(--accent-soft);
  color: var(--accent);
  font: 900 12px var(--mono);
}
.avatar.tone-1 { background: #e5e9ff; }
.avatar.tone-2 { background: #ffe6d5; }
.avatar.tone-3 { background: #f2e7ff; }
.npc-name { min-width: 0; }
.npc-name b { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-size: 13px; letter-spacing: -.02em; }
.npc-name small { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; margin-top: 2px; color: var(--muted); font-size: 10px; }
.ai-pill { display: inline-block; margin-left: 5px; padding: 2px 5px; border: 1px solid #ffc9c4; border-radius: 999px; background: var(--accent-soft); color: #b3130c; font: 700 7px var(--mono); letter-spacing: .06em; vertical-align: 1px; }
.npc-side { text-align: right; }
.status-pill { display: inline-block; padding: 4px 7px; border-radius: 5px; background: #f0f0e8; color: var(--muted); font: 700 8px var(--mono); text-transform: uppercase; }
.status-pill.online { background: #e9f9ee; color: #15803d; }
.npc-side small { display: block; margin-top: 4px; color: var(--muted); font: 8px var(--mono); }
.empty-state { padding: 38px 20px; text-align: center; color: var(--muted); font-size: 12px; }
.load-more { width: 100%; margin-top: 9px; }
.bottom-nav {
  position: fixed;
  z-index: 30;
  left: calc(50% + 85px);
  bottom: 25px;
  width: min(700px, calc(100vw - 240px));
  height: 68px;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  justify-content: space-around;
  padding: 0 16px;
  border: 1px solid var(--line);
  border-radius: 23px;
  background: rgba(255,255,252,.96);
  box-shadow: 0 16px 44px rgba(11,11,11,.13);
  backdrop-filter: blur(15px);
}
.dock-item {
  width: 74px;
  height: 54px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  border: 0;
  border-radius: 13px;
  background: transparent;
  cursor: pointer;
  transition: background .16s ease, transform .16s ease;
}
.dock-item svg { width: 26px; height: 26px; }
.dock-item span { font: 750 8px var(--sans); letter-spacing: .01em; white-space: nowrap; }
.dock-item:hover { background: #f0f0e8; transform: translateY(-2px); }
.dock-item:disabled { opacity: .48; cursor: not-allowed; transform: none; }
.dock-item.active { background: var(--accent-soft); color: var(--accent); }
.dock-plus {
  width: 72px;
  height: 72px;
  flex: 0 0 auto;
  margin-top: -35px;
  display: grid;
  place-items: center;
  border: 1.5px solid var(--accent);
  border-radius: 22px;
  background: var(--card);
  color: var(--accent);
  box-shadow: 0 5px 14px rgba(11,11,11,.12);
  cursor: pointer;
  transition: transform .16s ease, box-shadow .16s ease;
}
.dock-plus svg { width: 32px; height: 32px; }
.dock-plus:hover { transform: translateY(-2px); box-shadow: 0 12px 26px rgba(248,8,1,.32); }
.dock-plus:active { transform: translateY(2px); box-shadow: 0 4px 12px rgba(248,8,1,.25); }
.sheet-wrap { position: fixed; z-index: 70; inset: 0; display: grid; place-items: end center; padding: 22px; }
.sheet-scrim { position: absolute; inset: 0; background: rgba(8,8,8,.33); backdrop-filter: blur(5px); }
.sheet {
  position: relative;
  width: min(485px, 100%);
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: 23px;
  background: var(--sheet);
  box-shadow: 0 28px 80px rgba(11,11,11,.2);
  animation: rise .18s ease both;
}
.sheet-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.sheet-head h3 { margin: 0; font-size: 23px; letter-spacing: -.055em; }
.sheet-head p { margin: 4px 0 0; color: var(--muted); font-size: 11px; }
.sheet-close { width: 34px; height: 34px; border: 1px solid var(--line-strong); border-radius: 50%; background: var(--card); cursor: pointer; font-size: 17px; line-height: 1; }
.sheet-actions { display: flex; flex-direction: column; gap: 7px; margin-top: 17px; }
.sheet-action { display: flex; align-items: center; justify-content: space-between; gap: 14px; padding: 13px 12px; border: 1px solid var(--line); border-radius: 11px; background: var(--card); text-align: left; cursor: pointer; }
.sheet-action:hover { border-color: var(--line-strong); background: #f8f8f1; }
.sheet-action b { display: block; font-size: 12px; }
.sheet-action small { display: block; margin-top: 3px; color: var(--muted); font-size: 10px; }
.sheet-action span:last-child { color: var(--muted); font: 10px var(--mono); }
.toast {
  position: fixed;
  z-index: 90;
  left: 50%;
  bottom: 110px;
  max-width: min(440px, calc(100vw - 40px));
  padding: 11px 15px;
  transform: translate(-50%, 15px);
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: var(--card);
  color: var(--ink);
  box-shadow: 0 12px 30px rgba(11,11,11,.18);
  font-size: 12px;
  opacity: 0;
  pointer-events: none;
  transition: opacity .18s ease, transform .18s ease;
}
.toast.show { opacity: 1; transform: translate(-50%, 0); }
.toast.bad { border-color: var(--hot); box-shadow: 0 12px 30px rgba(248,8,1,.28); }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
@keyframes rise { from { opacity: 0; transform: translateY(7px); } to { opacity: 1; transform: translateY(0); } }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 1080px) {
  .metrics, .metrics.five { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .overview-grid, .health-summary { grid-template-columns: 1fr; }
  .server-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .hero { align-items: flex-start; flex-direction: column; }
  .hero-status { width: 100%; max-width: none; }
}
@media (max-width: 820px) {
  .app { grid-template-columns: 82px minmax(0, 1fr); width: calc(100% - 18px); margin: 9px auto; min-height: calc(100vh - 18px); }
  .rail { padding: 12px 8px; }
  .rail-link { min-height: 62px; font-size: 0; gap: 0; }
  .rail-link svg { width: 27px; height: 27px; }
  .rail-foot { display: none; }
  .topbar { min-height: 78px; padding: 14px 17px; }
  .brand { font-size: 37px; }
  .top-meta .eyebrow { font-size: 8px; }
  .top-meta .live-dot { display: none; }
  .icon-button { width: 44px; height: 44px; }
  .content { padding: 23px 18px 140px; }
  .rail { height: calc(100vh - 18px); }
  .status-strip { top: 78px; }
  .bottom-nav { left: 50%; width: calc(100vw - 28px); bottom: 17px; }
  .split, .stats-columns { grid-template-columns: 1fr; }
  .server-stat-grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 560px) {
  .app { width: 100%; margin: 0; min-height: 100vh; border-left: 0; border-right: 0; box-shadow: none; }
  .app { grid-template-columns: 1fr; }
  .rail { position: sticky; top: 0; z-index: 29; width: 100%; height: auto; align-self: auto; flex-direction: row; justify-content: space-around; padding: 5px 8px; border-right: 0; border-bottom: 1px solid var(--line-strong); background: rgba(251,251,247,.97); }
  .rail-link { flex: 1 1 0; width: auto; min-width: 0; min-height: 53px; gap: 3px; overflow: hidden; border-radius: 12px; font-size: 7.5px; white-space: nowrap; }
  .rail-link svg { width: 21px; height: 21px; }
  .rail-link.active { box-shadow: none; }
  .workspace { width: 100%; }
  .content { padding: 19px 14px 112px; }
  .topbar { position: sticky; top: 69px; z-index: 28; grid-template-columns: auto 1fr auto; padding: 12px 14px; min-height: 72px; background: rgba(255,255,255,.97); box-shadow: 0 6px 18px rgba(11,11,11,.06); }
  .top-meta { gap: 5px; }
  .top-meta .eyebrow { display: none; }
  .brand { justify-self: start; margin-left: 3px; font-size: 27px; }
  .top-actions { gap: 6px; }
  .hero h2 { font-size: 38px; }
  .metrics, .metrics.five { grid-template-columns: 1fr 1fr; gap: 8px; }
  .status-strip { grid-template-columns: 1fr 1fr; top: 141px; }
  .status-item:nth-child(3) { grid-column: 1 / -1; }
  .overview-connect { align-items: stretch; flex-direction: column; }
  .overview-connect .token-form { max-width: none; }
  .presence-grid { grid-template-columns: 1fr; }
  .metric { min-height: 112px; padding: 13px; border-radius: 14px; }
  .metric .metric-value { font-size: 34px; }
  .metric .metric-note { font-size: 9px; }
  .overview-grid { gap: 9px; }
  .server-strip { grid-template-columns: 1fr; }
  .panel { border-radius: 15px; }
  .panel-head { padding: 15px 15px 0; }
  .population-chart { padding: 12px 15px 6px; gap: 11px; }
  .pop-row { grid-template-columns: 92px 1fr 46px; gap: 7px; }
  .pop-name b { font-size: 10px; }
  .chart-legend { padding: 0 15px 14px; }
  .activity-list { padding: 9px 15px; }
  .bottom-nav { height: 60px; bottom: 17px; border-radius: 18px; }
  .dock-item { width: 46px; height: 44px; }
  .dock-item svg { width: 24px; height: 24px; }
  .dock-item span { display: none; }
  .dock-plus { width: 60px; height: 60px; margin-top: -26px; border-radius: 18px; }
  .dock-plus svg { width: 27px; height: 27px; }
  .npc-row { padding: 10px 11px; grid-template-columns: 35px minmax(0, 1fr) auto; gap: 8px; }
  .avatar { width: 33px; height: 33px; border-radius: 10px; }
  .npc-filter { max-width: 100%; flex: 1; }
  .sheet-wrap { padding: 10px; }
  .toast { bottom: 92px; }
}
</style>
</head>
<body>
<div class="app">
  <aside class="rail" aria-label="Genesis sections">
    <button class="rail-link" data-go="setup" type="button" aria-label="Settings">
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 20 11-11"/><path d="m21 4 1 3 3 1-3 1-1 3-1-3-3-1 3-1z"/><path d="m7 17 2 2"/><path d="M7 5v4M5 7h4"/><path d="m24 23 1.5 3 3 1.5-3 1.5L24 32l-1.5-3-3-1.5 3-1.5z"/></svg>
      <span>Settings</span>
    </button>
    <button class="rail-link" data-go="servers" type="button" aria-label="Servers">
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="5" y="5" width="22" height="7" rx="2"/><rect x="5" y="15" width="22" height="7" rx="2"/><rect x="5" y="25" width="22" height="3" rx="1.5"/><path d="M9 8.5h.01M9 18.5h.01M13 8.5h.01M13 18.5h.01"/></svg>
      <span>Servers</span>
    </button>
    <button class="rail-link" data-go="health" type="button" aria-label="Performance">
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 17h6l2.5-8 4 15 3-10 2 3h6.5"/></svg>
      <span>Performance</span>
    </button>
    <button class="rail-link" data-go="stats" type="button" aria-label="Trends">
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M7 26V15h5v11M14 26V7h5v19M21 26V11h5v15"/><path d="M4 26h24"/></svg>
      <span>Trends</span>
    </button>
    <button class="rail-link" data-go="npcs" type="button" aria-label="AI citizens">
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6" y="9" width="20" height="16" rx="5"/><path d="M11 15h.01M21 15h.01M12 20h8M16 9V5M13 5h6"/></svg>
      <span>AI citizens</span>
    </button>
    <button class="rail-link" data-go="research" type="button" aria-label="Game research">
      <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 6h12a4 4 0 0 1 4 4v16H10a4 4 0 0 1-4-4z"/><path d="M22 10h4v16H10"/><path d="M10 11h6M10 16h6M10 21h4"/></svg>
      <span>Research</span>
    </button>
    <div class="rail-foot"><span>AI population</span><strong id="rail-tick">world step —</strong></div>
  </aside>

  <div class="workspace">
    <header class="topbar">
      <div class="top-meta">
        <span class="eyebrow">GENESIS <b id="sync-note">OFFLINE</b></span>
        <i id="live-dot" class="live-dot" aria-hidden="true"></i>
      </div>
      <h1 class="brand">GENESIS<span class="brand-mark">.</span></h1>
      <div class="top-actions">
        <button id="refresh-button" class="icon-button" type="button" aria-label="Refresh data" title="Refresh data">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/></svg>
        </button>
        <button id="menu-button" class="icon-button" type="button" aria-label="Open system menu" title="System menu" aria-expanded="false">
          <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" aria-hidden="true"><path d="M10 9h16M8 16h16M12 23h12"/><circle cx="6" cy="9" r="1.4" fill="currentColor" stroke="none"/><circle cx="4" cy="16" r="1.4" fill="currentColor" stroke="none"/><circle cx="8" cy="23" r="1.4" fill="currentColor" stroke="none"/></svg>
        </button>
      </div>
      <div id="menu-popover" class="menu-popover" hidden>
        <button data-go="health" type="button">Performance <small>CPU / RAM / FPS</small></button>
        <button data-go="setup" type="button">Settings <small>access + bridge</small></button>
        <a href="/health" target="_blank" rel="noreferrer">Raw service health <small>↗</small></a>
      </div>
    </header>

    <main class="content">
      <section class="view active" data-view="overview">
        <div class="hero">
          <div class="hero-copy">
            <p class="eyebrow">AI POPULATION / LIVE OPERATIONS</p>
            <h2>Run your AI<br><em>population.</em></h2>
            <p class="definition">GENESIS manages AI citizens on your game servers — how many join, how they behave, and how the world reacts — without creating real player accounts.</p>
            <p class="scope-note">This is the operator dashboard for AI population and world behavior — not a game client, bot farm, or host metrics tool.</p>
          </div>
        </div>
        <div class="status-strip" role="group" aria-label="Service status">
          <div class="status-item"><span>Service status</span><b id="service-status" aria-live="polite">Offline</b></div>
          <div class="status-item"><span>Last update</span><b id="last-update">No data yet</b></div>
          <div class="status-item"><span>Safety boundary</span><b>AI only — no real accounts</b></div>
        </div>
        <article id="overview-connect" class="panel overview-connect" hidden>
          <div><b>Connect to GENESIS</b><p>Paste the key from the generated <code>&lt;state&gt;.token</code> file, or enter the token you started with.</p></div>
          <form id="overview-token-form" class="token-form">
            <label class="sr-only" for="overview-token">Operator access key</label>
            <input id="overview-token" type="password" autocomplete="off" spellcheck="false" placeholder="paste operator access key">
            <button class="primary-button" type="submit">Connect</button>
          </form>
        </article>
        <div id="overview-banner" class="banner">No live data yet. Paste your operator access key above, or open Settings.</div>
        <div class="metrics five">
          <article class="metric">
            <span class="metric-label">AI in game now</span>
            <strong id="ov-ai" class="metric-value">—</strong>
            <span id="ov-ai-sub" class="metric-note">Across all servers</span>
          </article>
          <article class="metric">
            <span class="metric-label">Real players online</span>
            <strong id="ov-humans" class="metric-value">—</strong>
            <span id="ov-humans-sub" class="metric-note">Reported by the game</span>
          </article>
          <article id="metric-queued" class="metric">
            <span class="metric-label">AI waiting to join</span>
            <strong id="ov-queued" class="metric-value">—</strong>
            <span id="ov-queued-sub" class="metric-note">When the server is full</span>
          </article>
          <article class="metric">
            <span class="metric-label">AI target</span>
            <strong id="ov-target" class="metric-value">—</strong>
            <span id="ov-target-sub" class="metric-note">What AI presence is aiming for</span>
          </article>
          <article class="metric">
            <span class="metric-label">Simulation step</span>
            <strong id="ov-simulation" class="metric-value">—</strong>
            <span id="ov-simulation-sub" class="metric-note">How many times the world has advanced</span>
          </article>
        </div>
        <div class="primary-actions">
          <button id="ov-advance" class="primary-button accent" type="button">Advance world once</button>
          <button id="ov-throttle" class="secondary-button" type="button">Pause auto growth</button>
          <button id="ov-refresh" class="secondary-button" type="button">Refresh</button>
        </div>
        <div class="overview-grid">
          <article class="panel">
            <div class="panel-head">
              <div><h3>How full each server is</h3><p id="population-note">AI citizens, real players, and AI waiting by server.</p></div>
              <button class="text-button" data-go="servers" type="button">Manage servers →</button>
            </div>
            <div id="population-chart" class="population-chart"><div class="empty-state">No server telemetry yet.</div></div>
            <div class="chart-legend"><span><i class="legend-ai"></i>AI in game</span><span><i class="legend-human"></i>real players</span><span><i class="legend-queued"></i>AI waiting</span></div>
          </article>
          <div class="overview-stack">
            <article class="panel">
              <div class="panel-head">
                <div><h3>What just happened</h3><p>Plain-language events from the latest world steps.</p></div>
                <button class="text-button" data-go="stats" type="button">See trends →</button>
              </div>
              <ol id="activity-list" class="activity-list"><li class="empty-state">No events yet. Advance the world or inject a world event.</li></ol>
            </article>
            <article class="panel">
              <div class="panel-head">
                <div><h3>What GENESIS is learning from live play</h3><p>Names, social style, and base-building patterns improve over time.</p></div>
              </div>
              <ul id="learning-home" class="learning-list"><li><span>No live samples yet.</span><b>—</b></li></ul>
            </article>
          </div>
        </div>
        <div class="section-head"><div><h3>Servers</h3><p>Population, AI presence, and who is on each server.</p></div><button class="text-button" data-go="servers" type="button">View all →</button></div>
        <div id="overview-servers" class="server-strip"><div class="empty-state">Connect to see servers.</div></div>
      </section>

      <section class="view" data-view="setup">
        <div class="view-head">
          <div><p class="eyebrow">CONFIGURATION / OPERATOR ACCESS</p><h2>Settings</h2><p>Operator access, service connection, and safety options for this GENESIS instance.</p></div>
          <div class="head-actions"><button id="setup-refresh" class="secondary-button" type="button">Refresh state</button></div>
        </div>
        <div class="setup-stack">
          <div id="setup-message" class="banner">No operator access key yet. Paste the key printed when the service starts.</div>
          <div class="split">
            <article class="panel setup-card">
              <h3>Operator access key</h3>
              <p>Shown when you start the GENESIS service. Keep it private.</p>
              <form id="token-form" class="token-form">
                <label class="sr-only" for="token">Operator access key</label>
                <input id="token" type="password" autocomplete="off" spellcheck="false" placeholder="paste operator access key">
                <button class="primary-button" type="submit">Save key</button>
              </form>
              <p class="setup-note">The key stays in this browser tab for the session. Copy it from the generated <code>&lt;state&gt;.token</code> file, or pass <code>--token</code> when starting the service.</p>
              <div class="setup-actions">
                <button id="test-connection" class="secondary-button" type="button">Test connection</button>
                <button id="disconnect-button" class="secondary-button" type="button">Clear session</button>
              </div>
              <p id="connection-result" class="setup-note">Test connection checks the service at <code>/health</code>.</p>
            </article>
            <article class="panel setup-card">
              <h3>Connection state</h3>
              <p>Live facts from the current service process.</p>
              <dl class="fact-list">
                <div class="fact"><dt>Operator access key</dt><dd id="token-state">NOT SET</dd></div>
                <div class="fact"><dt>Service</dt><dd id="service-state">—</dd></div>
                <div class="fact"><dt>Simulation step</dt><dd id="tick-state">—</dd></div>
                <div class="fact"><dt>Last bridge receipt</dt><dd id="adapter-state">—</dd></div>
                <div class="fact"><dt>Public-visibility telemetry</dt><dd id="telemetry-state">—</dd></div>
              </dl>
            </article>
          </div>
          <div class="split">
            <article class="panel setup-card">
              <h3>Growth safety</h3>
              <p>Pause auto growth stops expanding the AI pool when the host is under load. AI citizens already in the world stay online.</p>
              <div class="setup-actions">
                <button id="setup-throttle" class="secondary-button" type="button">Pause auto growth: —</button>
              </div>
              <p class="setup-note">This does not change any server's AI target. Check Performance before raising AI presence.</p>
            </article>
            <article class="panel setup-card">
              <h3>Game bridge</h3>
              <p>The game-side bridge reads the declared-AI snapshot and publishes translated world events.</p>
              <p class="eyebrow">Bridge endpoint</p>
              <pre id="bridge-endpoint" class="code-line">/v1/adapter/publish</pre>
              <p class="setup-note">Use <code>--adapter http --endpoint https://your-bridge</code> to point GENESIS at a live game bridge.</p>
            </article>
          </div>
          <div class="split">
            <article class="panel setup-card">
              <h3>About GENESIS</h3>
              <p>GENESIS is the AI population and world brain for your servers. The game shows the avatars; GENESIS decides schedules, social ties, moods, and long-term consequences.</p>
              <p class="setup-note">It is a simulation core for declared AI. It does not create game logins or real player accounts.</p>
            </article>
            <article class="panel setup-card">
              <h3>Safety boundary</h3>
              <p>Control identifiers stay here. Game clients only see declared AI.</p>
              <dl class="fact-list">
                <div class="fact"><dt>AI tag</dt><dd id="tag-state">—</dd></div>
                <div class="fact"><dt>Declaration</dt><dd class="good">DECLARED_AI = TRUE</dd></div>
                <div class="fact"><dt>Real accounts</dt><dd class="good">NONE CREATED</dd></div>
                <div class="fact"><dt>Auto growth</dt><dd id="throttle-state">—</dd></div>
              </dl>
            </article>
          </div>
        </div>
      </section>

      <section class="view" data-view="servers">
        <div class="view-head">
          <div><p class="eyebrow">SERVERS / AI PRESENCE</p><h2>Servers</h2><p>For each server: how full it is, what you are asking GENESIS to do, and who is on it. Changes apply on the next world step.</p></div>
          <div class="head-actions"><button id="servers-refresh" class="secondary-button" type="button">Refresh</button></div>
        </div>
        <div id="server-list" class="server-list"><div class="empty-state">Connect to see servers.</div></div>
      </section>

      <section class="view" data-view="health">
        <div class="view-head">
          <div><p class="eyebrow">PERFORMANCE / SAFETY</p><h2>Performance</h2><p>Is it safe to add more AI? Start with the status, then check host CPU, memory, and server smoothness.</p></div>
          <div class="head-actions"><button id="health-refresh" class="secondary-button" type="button">Sample now</button></div>
        </div>
        <div id="health-banner" class="banner health-lead">Connect to GENESIS to check whether it is safe to add more AI.</div>
        <div class="health-summary">
          <article class="panel panel-pad">
            <div class="panel-head flush"><div><h3>Is it safe to add more AI?</h3><p id="health-summary">No sample yet.</p></div><span id="health-status" class="eyebrow">OFFLINE</span></div>
            <div id="health-meters" class="health-meters"></div>
            <p class="setup-note" id="health-meta">CPU and memory describe the host machine. Server FPS comes from game heartbeats.</p>
          </article>
          <article class="panel panel-pad">
            <div class="panel-head flush"><div><h3>Per-server smoothness</h3><p>Latest heartbeat values reported by the game.</p></div></div>
            <table class="health-table">
              <thead><tr><th>Server</th><th>FPS</th><th>World entities</th><th>AI waiting</th></tr></thead>
              <tbody id="health-server-list"><tr><td colspan="4">No server rows.</td></tr></tbody>
            </table>
          </article>
        </div>
        <div class="section-head"><div><h3>Pressure policy</h3><p>Warnings never block a manual change.</p></div></div>
        <div class="panel panel-pad"><p class="lede">Warning at CPU &gt; 75%, memory &gt; 80%, or FPS &lt; 30. Critical at CPU &gt; 90%, memory &gt; 90%, or FPS &lt; 15. GENESIS tells operators before they raise AI presence; it does not silently refuse the change.</p></div>
      </section>

      <section class="view" data-view="stats">
        <div class="view-head">
          <div><p class="eyebrow">TRENDS / LEARNING</p><h2>Trends</h2><p>How the population, society, and learned behavior change over time.</p></div>
          <div class="head-actions"><button id="stats-refresh" class="secondary-button" type="button">Refresh</button></div>
        </div>
        <article class="panel panel-pad">
                      <div class="panel-head flush"><div><h3>Population model</h3><p id="stats-updated">Awaiting a world step.</p></div><span class="eyebrow">ENGINE SUMMARY</span></div>
          <div id="stats-grid" class="stats-grid mt-14"></div>
        </article>
        <div class="stats-columns">
          <article class="panel panel-pad">
            <div class="panel-head flush"><div><h3>Society</h3><p>Civilizations, markets, and open story pressure.</p></div></div>
            <div id="society-grid" class="stats-grid split-even mt-14"></div>
          </article>
          <article class="panel panel-pad">
            <div class="panel-head flush"><div><h3>Adaptive learning</h3><p>What the network has learned from the live server.</p></div></div>
            <p id="learning-copy" class="learning-copy">No learning samples yet.</p>
            <div id="action-ledger" class="ledger"></div>
          </article>
        </div>
        <div class="stats-columns">
          <article class="panel panel-pad">
            <div class="panel-head flush"><div><h3>Event mix</h3><p>What kinds of events are shaping the latest window.</p></div></div>
            <div id="event-mix" class="event-mix"><div class="empty-state">No events.</div></div>
          </article>
          <article class="panel panel-pad">
            <div class="panel-head flush"><div><h3>What just happened</h3><p>Newest first, in plain language.</p></div><button class="text-button" data-go="overview" type="button">Overview →</button></div>
            <ol id="stats-activity" class="activity-list flush-x"><li class="empty-state">No events.</li></ol>
          </article>
        </div>
      </section>

      <section class="view" data-view="npcs">
        <div class="view-head">
          <div><p class="eyebrow">AI CITIZENS / ROSTER</p><h2>AI citizens</h2><p>Browse who is online or waiting, and how they feel. These are declared AI, never real player accounts.</p></div>
          <div class="head-actions"><button id="npc-refresh" class="secondary-button" type="button">Refresh</button></div>
        </div>
        <div class="npc-toolbar">
          <div class="search-box">
            <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="14" cy="14" r="8"/><path d="m20 20 7 7"/></svg>
            <label class="sr-only" for="npc-search">Search AI citizens</label>
            <input id="npc-search" type="search" placeholder="Search by name, clan, faction, or mood" autocomplete="off">
          </div>
          <div id="npc-tabs" class="segmented" role="group" aria-label="Roster filter">
            <button class="active" data-roster-mode="active" type="button">Online</button>
            <button data-roster-mode="queued" type="button">Waiting</button>
            <button data-roster-mode="all" type="button">All</button>
          </div>
          <label class="sr-only" for="npc-server-filter">Server</label>
          <select id="npc-server-filter" class="npc-filter"><option value="all">All servers</option></select>
        </div>
        <div class="mood-legend" aria-label="Mood legend"><span>Mood:</span><span class="mood-pill mood-calm">Calm</span><span class="mood-pill mood-excited">Excited</span><span class="mood-pill mood-stressed">Stressed</span><span class="mood-pill mood-angry">Angry</span><span class="mood-pill mood-vengeful">Vengeful</span><span class="mood-pill mood-grieving">Grieving</span><span class="mood-pill mood-generous">Generous</span></div>
        <p id="npc-count" class="npc-count">No AI citizens loaded.</p>
        <div id="npc-list" class="npc-list citizen-table"><div class="empty-state">No AI citizens loaded. Enter your operator access key on Overview and refresh.</div></div>
        <button id="npc-more" class="secondary-button load-more" type="button" hidden>Load more AI citizens</button>
      </section>

      <section class="view" data-view="research">
        <div class="view-head">
          <div><p class="eyebrow">RESEARCH / CROSS-GAME ADAPTERS</p><h2>Game research</h2><p>What GENESIS can export, what needs an official-tool fixture, and what is blocked. A serializer is not a native map or skin.</p></div>
          <div class="head-actions"><button id="research-refresh" class="secondary-button" type="button">Refresh research</button></div>
        </div>
        <div class="status-strip" role="group" aria-label="Research summary">
          <div class="status-item"><span>Targets</span><b id="research-total">—</b></div>
          <div class="status-item"><span>Implemented / experimental</span><b id="research-implemented">—</b></div>
          <div class="status-item"><span>Engine tested</span><b id="research-tested">—</b></div>
        </div>
        <p class="inline-note">Experimental means structural only. Promotion requires a named official tool, a passing engine fixture, and a real game load. Distribution and monetization notes are not legal advice.</p>
        <div id="research-list" class="research-grid"><div class="empty-state">Connect to the GENESIS service to load the research registry.</div></div>
      </section>
    </main>
  </div>
</div>

<nav class="bottom-nav" aria-label="Quick actions">
  <button class="dock-item" data-go="overview" type="button" aria-label="Overview" title="Overview — snapshot of the whole network">
    <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 15 11-9 11 9v12a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2z"/><path d="M13 29v-9h6v9"/></svg>
    <span>Overview</span>
  </button>
  <button class="dock-item" data-go="npcs" data-focus-search="true" type="button" aria-label="Find a citizen" title="Find a citizen — search by name, clan, or mood">
    <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><circle cx="14" cy="14" r="8"/><path d="m20 20 7 7"/></svg>
    <span>Find citizen</span>
  </button>
  <button id="event-button" class="dock-plus" type="button" aria-label="Add world event" title="Add world event — raid, festival, ritual, or story beat">
    <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" aria-hidden="true"><path d="M16 5v22M5 16h22"/></svg>
  </button>
  <button id="publish-button" class="dock-item" type="button" aria-label="Plugin not linked" title="Plugin not linked" disabled>
    <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 15 24-10-7 22-5-8z"/><path d="m16 19 5-6"/></svg>
    <span>Publish</span>
  </button>
  <button class="dock-item" data-go="setup" type="button" aria-label="Operator profile" title="Profile — operator key, session, and settings">
    <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="16" cy="11" r="5"/><path d="M6 28c1.5-5 4.8-7.5 10-7.5S24.5 23 26 28"/></svg>
    <span>Profile</span>
  </button>
</nav>

<div id="event-sheet" class="sheet-wrap" hidden>
  <div class="sheet-scrim" data-close-sheet="true"></div>
  <section class="sheet" role="dialog" aria-modal="true" aria-labelledby="event-sheet-title">
    <div class="sheet-head">
      <div><h3 id="event-sheet-title">Add world event</h3><p>Give the world a nudge, then let GENESIS decide how citizens react.</p></div>
      <button class="sheet-close" data-close-sheet="true" type="button" aria-label="Close">×</button>
    </div>
    <form id="event-form" class="event-form">
      <label>Event type
        <select id="event-kind">
          <option value="raid">Raid — combat pressure and angry moods</option>
          <option value="festival">Festival — more generous moods</option>
          <option value="ritual">Ritual — calm, belief, and culture</option>
          <option value="story_arc">Story beat — narrative pressure</option>
        </select>
      </label>
      <label>Server
        <select id="event-server"></select>
      </label>
      <label>What should happen?
        <input id="event-note" maxlength="160" placeholder="For example: Raid on the eastern base" autocomplete="off">
      </label>
      <button id="event-submit" class="primary-button" type="submit">Inject event</button>
    </form>
    <p class="setup-note">Events are attributed to the operator and marked public. The world advances once so the event takes effect.</p>
  </section>
</div>

<div id="toast" class="toast" role="status" aria-live="polite"></div>

<script nonce="__CSP_NONCE__">
const TOKEN_KEY = "genesis-operator-token";
const ui = {
  token: sessionStorage.getItem(TOKEN_KEY) || "",
  data: null,
  research: null,
  researchError: "",
  view: "overview",
  rosterMode: "active",
  query: "",
  serverFilter: "all",
  rosterLimit: 48,
  loading: false,
  error: "",
  booted: false,
  lastUpdated: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ESC[char]);
  const widthClass = (value) => {
    const number = Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
    return `w-${number}`;
  };
  const fmt = (value) => {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  return Number.isFinite(number) ? new Intl.NumberFormat("en-US").format(Math.round(number)) : String(value);
};
const one = (value) => {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  return Number.isFinite(number) ? (Math.round(number * 10) / 10).toFixed(1).replace(".0", "") : String(value);
};
const initials = (name) => {
  const parts = String(name || "AI").trim().split(/\\s+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts[1][0] : (parts[0] || "AI").slice(0, 2)).toUpperCase();
};
const setText = (id, value) => {
  const node = document.getElementById(id);
  if (node) node.textContent = value;
};
const statusClass = (status) => (["ok", "warning", "critical"].includes(status) ? status : "");

function capLabel(server) {
  return server.max_ai_players === null || server.max_ai_players === undefined
    ? "No hard AI cap (unlimited mode)"
    : fmt(server.max_ai_players) + " hard cap";
}

function capShort(server) {
  return server.max_ai_players === null || server.max_ai_players === undefined ? "no cap" : fmt(server.max_ai_players);
}

function boostLabel(level) {
  return ["Off", "Low", "Medium", "High", "Very high", "Max"][Math.max(0, Math.min(5, Number(level) || 0))] || "Off";
}

function serverName(serverId) {
  if (!serverId) return "";
  return (ui.data?.servers || []).find((server) => server.id === serverId)?.name || humanize(serverId);
}

const EVENT_LABELS = {
  raid: "Raid started",
  festival: "Festival began",
  ritual: "Ritual began",
  story_arc: "New story arc",
  cinematic: "New story beat",
  war: "War escalated",
  truce: "Truce declared",
  crime: "Crime reported",
  death: "Citizen died",
  ai_died: "AI citizen died",
  ai_killed_human: "AI citizen attacked a real player",
  player_joined: "AI citizen joined",
  queue_promoted: "AI citizen joined from the waitlist",
  player_left: "AI citizen left",
  base_upgrade_chosen: "Base upgraded",
  base_expansion_chosen: "Base expanded",
  quest: "New quest offered",
  chat: "Citizens chatting",
  connect: "AI citizen joined",
  disconnect: "AI citizen left",
  queue: "AI citizen joined the waitlist",
  activity: "AI citizen changed activity",
  server_selected: "AI citizen chose a server",
  heartbeat: "Server heartbeat",
  resource_gathered: "Resources gathered",
  error: "Citizen action failed",
};

const ERROR_LABELS = {
  aim: "Aim was off",
  movement: "Movement failed",
  building: "Building failed",
  timing: "Timing was off",
  decision: "Decision was wrong",
  navigation: "Navigation failed",
};

const TELEMETRY_NOISE = new Set(["activity", "connect", "disconnect", "queue", "server_selected", "heartbeat", "resource_gathered"]);

function visibleEvents(events) {
  return events.filter((event) => !TELEMETRY_NOISE.has(event.kind || event.source_kind));
}

function totals() {
  const servers = ui.data?.servers || [];
  return {
    servers: servers.length,
    online: servers.reduce((sum, server) => sum + Number(server.online_ai || 0), 0),
    humans: servers.reduce((sum, server) => sum + Number(server.human_online_count || 0), 0),
    queued: servers.reduce((sum, server) => sum + Number(server.queued_ai || 0), 0),
    target: servers.reduce((sum, server) => sum + Number(server.target_ai_players || 0), 0),
    events: ui.data?.recent_events?.length || 0,
  };
}

function eventTitle(event) {
  const payload = event.payload || {};
  if (payload.summary || payload.message || payload.text) {
    return payload.summary || payload.message || payload.text;
  }
  const kind = event.kind || event.source_kind || "event";
  const label = EVENT_LABELS[kind] || humanize(kind);
  const server = serverName(event.server_id);
  return server ? `${label} on ${server}` : label;
}

function eventDetail(event) {
  const payload = event.payload || {};
  const pieces = [];
  if (event.kind === "festival" || event.kind === "ritual") pieces.push("More generous moods");
  if (event.kind === "error" && payload.error) pieces.push(ERROR_LABELS[payload.error] || humanize(payload.error));
  if (event.actor && !String(event.actor).startsWith("ai:")) pieces.push(humanize(event.actor));
  if (event.target) pieces.push("Affected " + humanize(event.target));
  if (event.zone_id) pieces.push(humanize(event.zone_id));
  if (event.server_id && !eventTitle(event).includes(serverName(event.server_id))) pieces.push(serverName(event.server_id));
  if (!pieces.length && payload.kind) pieces.push(humanize(payload.kind));
  return pieces.join(" · ") || "Public world event";
}

function humanize(value) {
  return String(value || "event").replace(/[_-]+/g, " ").replace(/\\b\\w/g, (letter) => letter.toUpperCase());
}

function eventTone(kind) {
  if (["death", "ai_died", "ai_killed_human", "raid_completed", "crime"].includes(kind)) return "hot";
  if (["quest", "story_arc", "cinematic", "war", "truce", "ritual"].includes(kind)) return "warm";
  if (["chat", "social", "alliance_formed", "rivalry_declared", "vendetta_started"].includes(kind)) return "cool";
  return "";
}

function eventMark(kind) {
  const marks = {
    chat: "CH", player_joined: "IN", queue_promoted: "IN", player_left: "OUT",
    death: "XX", ai_died: "XX", ai_killed_human: "XX", raid: "R", festival: "F",
    raid_completed: "R", base_upgrade_chosen: "B", base_expansion_chosen: "B", quest: "Q",
    story_arc: "S", cinematic: "S", war: "W", truce: "T", ritual: "R", crime: "C",
  };
  return marks[kind] || "•";
}

function activityMarkup(events, compact = false) {
  const shown = visibleEvents(events);
  if (!shown.length) return '<li class="empty-state">No public-visibility events in this window.</li>';
  return shown.map((event) => `
    <li class="activity-item">
      <span class="activity-icon ${eventTone(event.kind)}">${esc(eventMark(event.kind))}</span>
      <div><b>${esc(eventTitle(event))}</b><small>${esc(eventDetail(event))}</small></div>
      <time>Step ${esc(event.tick ?? "—")}</time>
    </li>`).join("");
}

function pluginLinked() {
  return Boolean(ui.data?.adapter);
}

function renderPublishState() {
  const button = $("#publish-button");
  if (!button) return;
  const linked = pluginLinked();
  button.disabled = !linked;
  button.title = linked
    ? "Send / publish — push the latest state to the game bridge"
    : "Plugin not linked";
  button.setAttribute("aria-label", linked ? "Send latest state to the game bridge" : "Plugin not linked");
  const label = button.querySelector("span");
  if (label) label.textContent = linked ? "Publish" : "Plugin not linked";
}

function renderHeader() {
  const connected = Boolean(ui.data);
  const tick = ui.data ? ui.data.tick : null;
  setText("sync-note", ui.loading ? "SYNCING" : connected ? "SYNCED" : "OFFLINE");
  setText("rail-tick", tick === null || tick === undefined ? "world step —" : "world step " + fmt(tick));
  $("#sync-note").classList.toggle("live", connected);
  $("#live-dot").classList.toggle("online", connected && !ui.error);
  $("#refresh-button").classList.toggle("spinning", ui.loading);
}

function renderOverview() {
  const data = ui.data;
  const serverRows = data?.servers || [];
  const sum = totals();
  const hardware = data?.hardware || {};
  const status = hardware.status || "ok";
  const connected = Boolean(data);
  const overTarget = connected && sum.target > 0 && sum.online > sum.target;
  const banner = $("#overview-banner");
  const updated = ui.lastUpdated
    ? ui.lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    : "No data yet";
  setText("service-status", ui.error ? "Error" : connected ? "Connected" : "Offline");
  setText("last-update", updated);
  const statusNode = $("#service-status");
  if (statusNode) {
    statusNode.className = ui.error ? "bad" : connected ? "good" : "";
  }
  const connect = $("#overview-connect");
  if (connect) connect.hidden = Boolean(ui.token && !ui.error);
  const overviewToken = $("#overview-token");
  if (overviewToken && document.activeElement !== overviewToken) overviewToken.value = ui.token;

  setText("ov-ai", connected ? fmt(sum.online) : "—");
  setText("ov-ai-sub", connected ? `Across ${sum.servers} server${sum.servers === 1 ? "" : "s"}` : "Across all servers");
  setText("ov-humans", connected ? fmt(sum.humans) : "—");
  setText("ov-humans-sub", "Reported by the game");
  setText("ov-queued", connected ? fmt(sum.queued) : "—");
  setText("ov-queued-sub", "When the server is full");
  const queuedCard = $("#metric-queued");
  if (queuedCard) queuedCard.classList.toggle("attention", connected && sum.queued > 0);
  setText("ov-target", connected ? fmt(sum.target) : "—");
  setText("ov-target-sub", "What AI presence is aiming for");
  setText("ov-simulation", connected ? fmt(data.tick) : "—");
  setText("ov-simulation-sub", "How many times the world has advanced");
  const throttle = $("#ov-throttle");
  if (throttle) {
    throttle.textContent = !connected ? "Pause auto growth" : (data.soft_throttle ? "Resume auto growth" : "Pause auto growth");
    throttle.disabled = !connected;
  }
  const advance = $("#ov-advance");
  if (advance) advance.disabled = !connected;

  if (!banner) return;
  if (ui.error) {
    banner.className = "banner critical";
    banner.textContent = ui.error;
  } else if (!ui.token) {
    banner.className = "banner";
    banner.textContent = "Paste your operator access key above to load live AI citizens and servers.";
  } else if (!connected) {
    banner.className = "banner warning";
    banner.textContent = "Key saved. Waiting for the first successful state read.";
  } else if (!pluginLinked()) {
    banner.className = "banner warning";
    banner.textContent = "Plugin not linked. Install the GENESIS plugin and paste your server key.";
  } else if (status === "ok" && overTarget) {
    banner.className = "banner critical";
    banner.textContent = `AI population is above target (${fmt(sum.online)} vs ${fmt(sum.target)}). Review Performance before raising AI presence.`;
  } else {
    banner.className = "banner " + statusClass(status);
    banner.textContent = status === "ok"
      ? "Connected. AI population is reporting normally."
      : `${status === "critical" ? "Overloaded" : "Busy"} — ${hardware.summary || "check Performance before raising AI presence"}`;
  }

  const chart = $("#population-chart");
  if (chart) {
    if (!serverRows.length) {
      chart.innerHTML = '<div class="empty-state">No server telemetry yet.</div>';
    } else {
      const max = Math.max(...serverRows.map((server) => Math.max(
        Number(server.online_ai || 0) + Number(server.human_online_count || 0) + Number(server.queued_ai || 0),
        Number(server.target_ai_players || 0), 1,
      )));
      chart.innerHTML = serverRows.map((server) => {
        const ai = Math.max(0, Number(server.online_ai || 0) / max * 100);
        const humans = Math.max(0, Number(server.human_online_count || 0) / max * 100);
        const waiting = Math.max(0, Number(server.queued_ai || 0) / max * 100);
        return `<div class="pop-row">
          <div class="pop-name"><b>${esc(server.name)}</b><span>${esc(server.region)} / ${esc(boostLabel(server.boost_level))} presence</span></div>
          <div class="pop-track" title="${esc(server.online_ai)} AI, ${esc(server.human_online_count)} real players, ${esc(server.queued_ai)} waiting">
            <span class="pop-ai ${widthClass(ai)}"></span><span class="pop-human ${widthClass(humans)}"></span><span class="pop-queued ${widthClass(waiting)}"></span>
          </div>
          <div class="pop-value">${fmt(server.online_ai)}<span>${server.max_ai_players === null || server.max_ai_players === undefined ? "AI" : "of " + fmt(server.max_ai_players) + " AI"}</span></div>
        </div>`;
      }).join("");
    }
  }
  setText("population-note", connected
    ? `${fmt(sum.online)} AI in game · ${fmt(sum.humans)} real players · ${fmt(sum.queued)} AI waiting`
    : "AI citizens, real players, and AI waiting by server.");

  const events = visibleEvents(data?.recent_events || []).slice(-7).reverse();
  const activity = $("#activity-list");
  if (activity) activity.innerHTML = activityMarkup(events);

  const learning = data?.learning || {};
  const username = learning.username || {};
  const playstyle = learning.playstyle || {};
  const build = learning.build || {};
  const best = (build.best_sequence || []).join(" → ") || "No base build yet";
  const learningList = $("#learning-home");
  if (learningList) {
    learningList.innerHTML = data
      ? [
          ["Username style samples", fmt(username.observed)],
          ["Combat encounters recorded", fmt(playstyle.observations)],
          ["Base builds observed", fmt(build.observations)],
          ["Best base build so far", best],
        ].map(([label, value]) => `<li><span>${esc(label)}</span><b class="${label === "Best base build so far" ? "long" : ""}">${esc(value)}</b></li>`).join("")
      : '<li><span>No live samples yet.</span><b>—</b></li>';
  }

  const strip = $("#overview-servers");
  if (strip) {
    if (!serverRows.length) {
      strip.innerHTML = '<div class="empty-state">Connect to see servers.</div>';
    } else {
      strip.innerHTML = serverRows.slice(0, 3).map((server) => {
        const load = Math.min(100, Math.max(0, Number(server.online_ai || 0) / Math.max(Number(server.target_ai_players || 1), 1) * 100));
        return `<article class="server-mini" data-go="servers" role="button" tabindex="0">
          <header><b>${esc(server.name)}</b><span>${esc(server.region)}</span></header>
          <div class="mini-pop">${fmt(server.online_ai)} <small>AI / ${esc(capShort(server))}</small></div>
          <div class="mini-track"><i class="${widthClass(load)}"></i></div>
          <div class="mini-meta"><span>${fmt(server.human_online_count)} real players</span><span>${fmt(server.queued_ai)} waiting</span><span>${esc(boostLabel(server.boost_level))} presence</span></div>
        </article>`;
      }).join("");
    }
  }
}

function renderSetup() {
  const input = $("#token");
  if (input && document.activeElement !== input) input.value = ui.token;
  const message = $("#setup-message");
  if (message) {
    if (ui.error) {
      message.className = "banner critical";
      message.textContent = ui.error;
    } else if (!ui.token) {
      message.className = "banner";
      message.textContent = "No operator access key yet. Paste the key printed when the service starts.";
    } else if (ui.data) {
      message.className = "banner ok";
      message.textContent = `Connected. World step ${fmt(ui.data.tick)} is live.`;
    } else {
      message.className = "banner warning";
      message.textContent = "Key saved. Waiting for the first successful state read.";
    }
  }
  const adapter = ui.data?.adapter;
  const kobacore = ui.data?.kobacore;
  setText("token-state", ui.token ? "SET" : "NOT SET");
  setText("service-state", ui.data ? "Connected" : ui.error ? "Error" : "—");
  setText("tick-state", ui.data ? fmt(ui.data.tick) : "—");
  setText("adapter-state", adapter ? `${fmt(adapter.servers)} servers / ${fmt(adapter.players)} AI citizens` : "—");
  setText("telemetry-state", kobacore ? "PUBLISHED" : ui.data?.kobacore_error ? "ERROR" : "—");
  setText("tag-state", ui.data ? (ui.data.show_ai_tag ? "VISIBLE" : "HIDDEN") : "—");
  setText("throttle-state", ui.data ? (ui.data.soft_throttle ? "PAUSED" : "ON") : "—");
  const throttle = $("#setup-throttle");
  if (throttle) {
    throttle.textContent = ui.data?.soft_throttle ? "Resume auto growth" : "Pause auto growth";
    throttle.disabled = !ui.data;
  }
  const endpoint = $("#bridge-endpoint");
  if (endpoint) endpoint.textContent = location.origin + "/v1/adapter/publish";
}

function renderServers() {
  const list = $("#server-list");
  if (!list) return;
  const servers = ui.data?.servers || [];
  if (!servers.length) {
    list.innerHTML = '<div class="empty-state">No servers loaded. Enter your operator access key on Overview and refresh.</div>';
    return;
  }
  list.innerHTML = servers.map((server) => {
    const online = Number(server.online_ai || 0);
    const humans = Number(server.human_online_count || 0);
    const waiting = Number(server.queued_ai || 0);
    const total = online + humans + waiting;
    const target = Math.max(Number(server.target_ai_players || 0), 0);
    const active = server.active_roster || [];
    const queued = server.queued_roster || [];
    const level = Number(server.boost_level || 0);
    const options = [0, 1, 2, 3, 4, 5].map((value) => `<option value="${value}"${level === value ? " selected" : ""}>${esc(boostLabel(value))}</option>`).join("");
    const aiWidth = total ? online / total * 100 : 0;
    const humanWidth = total ? humans / total * 100 : 0;
    const waitingWidth = total ? waiting / total * 100 : 0;
    return `<article class="panel server-card" data-server-card="${esc(server.id)}">
      <header><div><h3>${esc(server.name)}</h3><p class="server-sub">${esc(server.region)}</p></div><span class="boost-badge">AI presence: ${esc(boostLabel(level))}</span></header>
      <div class="server-fullness">
        <div class="fullness-top"><b>${fmt(total)} <small class="inline-note">in world + waiting</small></b><span>${fmt(online)} AI · ${fmt(humans)} real · ${fmt(waiting)} waiting</span></div>
        <div class="fullness-track"><i class="fullness-ai ${widthClass(aiWidth)}"></i><i class="fullness-human ${widthClass(humanWidth)}"></i><i class="fullness-waiting ${widthClass(waitingWidth)}"></i></div>
        <div class="fullness-key"><span><i class="fullness-ai"></i>AI in game</span><span><i class="fullness-human"></i>real players</span><span><i class="fullness-waiting"></i>AI waiting</span></div>
      </div>
      <div class="presence-panel">
        <div class="presence-grid">
          <div class="field"><label for="boost-${esc(server.id)}">AI presence</label><select id="boost-${esc(server.id)}" data-boost-select="${esc(server.id)}">${options}</select></div>
          <div class="presence-target"><span>GENESIS is aiming for</span><b>~${fmt(target)} AI citizens</b><small>${esc(capLabel(server))} · ${fmt(waiting)} waiting in line</small></div>
        </div>
        <p class="presence-warning" data-boost-warning="${esc(server.id)}"${level < 3 ? " hidden" : ""}>Higher AI presence uses more CPU and can lower FPS. Check Performance first.</p>
      </div>
      <div class="server-roster"><b class="roster-label w-100">Who is on it</b>${active.slice(0, 8).map((player) => `<span class="roster-chip">${esc(player.display_name || player.ai_player_id)}</span>`).join("")}${active.length > 8 ? `<span class="roster-chip more">+${active.length - 8} online</span>` : ""}${!active.length ? '<span class="roster-chip more">No AI citizens online right now</span>' : ""}${queued.length ? `<span class="roster-chip more">${queued.length} waiting to join</span>` : ""}</div>
      <div class="server-controls">
        <button class="primary-button" data-apply-boost="${esc(server.id)}" type="button">Update AI target</button>
        <button class="secondary-button" data-roster-server="${esc(server.id)}" type="button">View AI citizens</button>
        <button class="secondary-button" data-go="health" type="button">Check performance</button>
      </div>
    </article>`;
  }).join("");
}

function meter(name, value, max, suffix, severity, help) {
  const safe = value === null || value === undefined ? null : Number(value);
  const width = safe === null || !Number.isFinite(safe) ? 0 : Math.max(0, Math.min(100, safe / max * 100));
  return `<div class="meter">
    <div class="meter-head"><b>${esc(name)}</b><span>${safe === null || !Number.isFinite(safe) ? "n/a" : one(safe) + suffix}</span></div>
    <div class="meter-track"><div class="meter-fill ${severity || ""} ${widthClass(width)}"></div></div>
    <small class="meter-help">${esc(help)}</small>
  </div>`;
}

function renderHealth() {
  const hardware = ui.data?.hardware;
  const status = hardware?.status || "ok";
  const banner = $("#health-banner");
  const lead = !hardware
    ? "Connect to GENESIS to check whether it is safe to add more AI."
    : status === "critical"
      ? "Overloaded — do not raise AI presence"
      : status === "warning"
        ? "Busy — be careful"
        : "Healthy — safe to raise AI presence";
  if (banner) {
    banner.className = "banner health-lead " + statusClass(status);
    banner.textContent = hardware ? `${lead} · ${hardware.summary || "Host healthy"}` : lead;
  }
  setText("health-summary", hardware?.summary || "No sample yet.");
  setText("health-status", hardware ? (status === "ok" ? "HEALTHY" : status === "warning" ? "BUSY" : "OVERLOADED") : "OFFLINE");
  setText("health-meta", hardware?.available_gb !== undefined && hardware?.available_gb !== null
    ? `${one(hardware.available_gb)} GB available of ${one(hardware.total_gb)} GB on the host`
    : "CPU and memory describe the host machine. Server FPS comes from game heartbeats.");
  const meters = $("#health-meters");
  if (meters) {
    if (!hardware) {
      meters.innerHTML = '<div class="empty-state">Connect to sample this host.</div>';
    } else {
      const fpsSeverity = hardware.fps === null || hardware.fps === undefined ? "" : hardware.fps < 15 ? "critical" : hardware.fps < 30 ? "warning" : "";
      meters.innerHTML = [
        meter("CPU", hardware.cpu_percent, 100, "%", hardware.cpu_percent > 90 ? "critical" : hardware.cpu_percent > 75 ? "warning" : "", "Host machine load"),
        meter("Memory", hardware.ram_percent, 100, "%", hardware.ram_percent > 90 ? "critical" : hardware.ram_percent > 80 ? "warning" : "", "Host machine memory"),
        meter("Server FPS", hardware.fps, 60, "", fpsSeverity, "Game smoothness from heartbeats"),
      ].join("");
    }
  }
  const rows = $("#health-server-list");
  if (rows) {
    const servers = ui.data?.servers || [];
    rows.innerHTML = servers.length ? servers.map((server) => `<tr><td>${esc(server.name)}</td><td>${server.fps === null || server.fps === undefined ? "—" : one(server.fps)}</td><td>${fmt(server.entity_count)}</td><td>${fmt(server.queued_ai)}</td></tr>`).join("") : '<tr><td colspan="4">No server rows.</td></tr>';
  }
}

function statTile(label, value) {
  return `<div class="stat-tile"><span>${esc(label)}</span><b>${fmt(value)}</b></div>`;
}

function renderStats() {
  const summary = ui.data?.summary || {};
  const society = ui.data?.society || {};
  const stats = $("#stats-grid");
  if (stats) {
    stats.innerHTML = [
      ["AI citizens", summary.players], ["AI in game now", summary.online], ["Clans", summary.clans],
      ["Friendships", summary.friendships], ["Open quests", summary.quests], ["Story arcs", summary.story_arcs],
    ].map(([label, value]) => statTile(label, value)).join("");
  }
  setText("stats-updated", ui.data ? `Last engine snapshot at world step ${fmt(ui.data.tick)}.` : "Awaiting a world step.");
  const societyGrid = $("#society-grid");
  if (societyGrid) {
    societyGrid.innerHTML = [
      ["Civilizations", society.civilizations], ["Markets", society.markets],
      ["Religions", society.religions], ["Crimes", society.crimes],
      ["Open quests", society.quests], ["Zones", society.zones],
    ].map(([label, value]) => statTile(label, value)).join("");
  }
  const learning = ui.data?.learning || {};
  const username = learning.username || {};
  const playstyle = learning.playstyle || {};
  const build = learning.build || {};
  const best = (build.best_sequence || []).join(" → ") || "no raid template yet";
  const learningCopy = $("#learning-copy");
  if (learningCopy) {
    learningCopy.innerHTML = ui.data
      ? `Username style samples <b>${fmt(username.observed)}</b> · combat encounters <b>${fmt(playstyle.observations)}</b> · base builds <b>${fmt(build.observations)}</b><br>Best base build so far: <b>${esc(best)}</b>`
      : "No learning samples yet.";
  }
  const ledger = $("#action-ledger");
  if (ledger) {
    const actions = ui.data?.actions || {};
    const states = actions.states || {};
    ledger.innerHTML = [
      `total <b>${fmt(actions.total)}</b>`,
      `pending <b>${fmt(actions.pending)}</b>`,
      `applied <b>${fmt(states.applied)}</b>`,
      `rejected <b>${fmt(states.rejected)}</b>`,
      `dead letters <b>${fmt(actions.dead_letters)}</b>`,
    ].map((item) => `<span>${item}</span>`).join("");
  }
  const events = visibleEvents(ui.data?.recent_events || []);
  const mix = $("#event-mix");
  if (mix) {
    if (!events.length) {
      mix.innerHTML = '<div class="empty-state">No events.</div>';
    } else {
      const counts = new Map();
      events.forEach((event) => counts.set(event.kind, (counts.get(event.kind) || 0) + 1));
      const top = Array.from(counts.entries()).sort((a, b) => b[1] - a[1]).slice(0, 6);
      const max = Math.max(...top.map(([, count]) => count), 1);
      mix.innerHTML = top.map(([kind, count]) => `<div class="mix-row"><span>${esc(EVENT_LABELS[kind] || humanize(kind))}</span><div class="mix-track"><i class="${widthClass(count / max * 100)}"></i></div><b>${count}</b></div>`).join("");
    }
  }
  const activity = $("#stats-activity");
  if (activity) activity.innerHTML = activityMarkup(events.slice().reverse().slice(0, 9));
}

function rosterRows() {
  const rows = [];
  const seen = new Set();
  const servers = ui.data?.servers || [];
  const byId = new Map(servers.map((server) => [server.id, server.name]));
  const add = (player, status) => {
    if (!player || !player.ai_player_id || seen.has(player.ai_player_id)) return;
    seen.add(player.ai_player_id);
    rows.push({ player, status, server: byId.get(player.server_id || player.queued_server_id) || "unassigned" });
  };
  if (ui.rosterMode !== "queued") {
    servers.forEach((server) => (server.active_roster || []).forEach((player) => add(player, "online")));
  }
  if (ui.rosterMode !== "active") {
    servers.forEach((server) => (server.queued_roster || []).forEach((player) => add(player, "queued")));
  }
  return rows;
}

function renderNpcFilters() {
  const select = $("#npc-server-filter");
  if (!select) return;
  const current = ui.serverFilter;
  select.innerHTML = '<option value="all">All servers</option>' + (ui.data?.servers || []).map((server) => `<option value="${esc(server.id)}">${esc(server.name)}</option>`).join("");
  if (!Array.from(select.options).some((option) => option.value === current)) ui.serverFilter = "all";
  select.value = ui.serverFilter;
}

function renderNpcs() {
  renderNpcFilters();
  const all = rosterRows();
  const query = ui.query.trim().toLowerCase();
  const filtered = all.filter(({ player, server }) => {
    const serverId = player.server_id || player.queued_server_id || "";
    if (ui.serverFilter !== "all" && serverId !== ui.serverFilter) return false;
    if (!query) return true;
    return [player.display_name, player.ai_player_id, player.clan, player.family_name, player.faction, player.mood, player.activity, server]
      .filter(Boolean).join(" ").toLowerCase().includes(query);
  });
  setText("npc-count", ui.data
    ? `${filtered.length} AI citizen${filtered.length === 1 ? "" : "s"} · showing ${Math.min(ui.rosterLimit, filtered.length)} of ${filtered.length}`
    : "No AI citizens loaded.");
  const list = $("#npc-list");
  if (list) {
    if (!filtered.length) {
      list.innerHTML = `<div class="empty-state">${ui.data ? "No AI citizens match this filter. Try a different name, clan, faction, or mood." : "No AI citizens loaded. Enter your operator access key on Overview and refresh."}</div>`;
    } else {
      list.innerHTML = `<div class="citizen-head"><span>Name</span><span>Server</span><span>Clan / family</span><span>Faction</span><span>Mood</span><span>Status</span></div>` + filtered.slice(0, ui.rosterLimit).map(({ player, status, server }) => {
        const tone = (player.ai_player_id || "").length % 4;
        const mood = String(player.mood || "calm").toLowerCase();
        const moodClass = mood.replace(/[^a-z0-9_-]/g, "");
        const clan = [player.clan, player.family_name].filter(Boolean).join(" / ") || "—";
        const statusLabel = status === "online" ? "Online" : "Waiting";
        return `<article class="citizen-row">
          <div class="citizen-name"><span class="avatar tone-${tone}">${esc(initials(player.display_name))}</span><span><b>${esc(player.display_name || player.ai_player_id)}<span class="ai-pill">AI</span></b><small>${esc(player.ai_player_id)}</small></span></div>
          <div class="citizen-cell"><strong>${esc(server)}</strong></div>
          <div class="citizen-cell">${esc(clan)}</div>
          <div class="citizen-cell">${esc(player.faction || "—")}</div>
          <div class="citizen-cell"><span class="mood-pill mood-${esc(moodClass)}" title="Intensity ${esc(one(player.mood_intensity))}">${esc(humanize(player.mood || "calm"))}</span></div>
          <div class="citizen-cell"><span class="status-pill ${status === "online" ? "online" : ""}">${esc(statusLabel)}</span></div>
        </article>`;
      }).join("");
    }
  }
  const more = $("#npc-more");
  if (more) more.hidden = filtered.length <= ui.rosterLimit;
}

const RESEARCH_CAPABILITIES = {
  placements: "Placements",
  terrain: "Terrain",
  prefabs: "Prefabs",
  skins: "Skins",
  package: "Package",
};

function renderResearch() {
  const data = ui.research;
  const list = $("#research-list");
  if (!list) return;
  const games = data?.games || [];
  const implemented = games.filter((game) => game.status !== "planned").length;
  const tested = games.filter((game) => game.engine_tested === true).length;
  setText("research-total", data ? fmt(games.length) : "—");
  setText("research-implemented", data ? `${fmt(implemented)} / ${fmt(games.length - implemented)}` : "—");
  setText("research-tested", data ? fmt(tested) : "—");
  if (!ui.token) {
    list.innerHTML = '<div class="empty-state">Connect to the GENESIS service to load the research registry.</div>';
    return;
  }
  if (ui.researchError) {
    list.innerHTML = `<div class="empty-state">${esc(ui.researchError)}</div>`;
    return;
  }
  if (!data) {
    list.innerHTML = '<div class="empty-state">Loading the research registry…</div>';
    return;
  }
  list.innerHTML = games.map((game) => {
    const capabilities = Object.entries(game.capabilities || {}).map(([name, supported]) =>
      `<span class="research-cap ${supported ? "on" : ""}">${esc(RESEARCH_CAPABILITIES[name] || humanize(name))}</span>`
    ).join("");
    const research = game.research || {};
    const formats = (research.formats || []).map((format) => `<li>${esc(format)}</li>`).join("");
    const blockers = (research.blockers || []).map((blocker) => `<li>${esc(blocker)}</li>`).join("");
    const sources = (research.sources || []).map((source) =>
      `<li><a href="${esc(source.url)}" target="_blank" rel="noreferrer">${esc(source.label)}</a></li>`
    ).join("");
    const status = String(game.status || "unknown").replace(/[^a-z]/g, "");
    return `<article class="panel research-card">
      <div class="research-head">
        <div><p class="research-kicker">${esc(game.id)}</p><h3>${esc(game.name)}</h3></div>
        <span class="research-status ${esc(status)}">${esc(game.status)}</span>
      </div>
      <p class="research-note">${esc(game.notes)}</p>
      <div class="research-caps">${capabilities}</div>
      <details>
        <summary>Research record</summary>
        <h4>Target formats</h4><ul>${formats}</ul>
        <h4>Promotion blockers</h4><ul class="research-blockers">${blockers}</ul>
        <h4>Next step</h4><p class="research-note">${esc(research.next_step || "—")}</p>
        <h4>Sources</h4><ul class="research-sources">${sources}</ul>
      </details>
      <p class="research-foot">${game.native ? "Native" : "Not native"} · ${game.engine_tested ? "Engine tested" : "No engine test"} · ${esc(game.legal?.distribution || "unknown")}</p>
    </article>`;
  }).join("");
}

async function loadResearch() {
  if (!ui.token) {
    ui.research = null;
    ui.researchError = "";
    renderResearch();
    return;
  }
  try {
    ui.research = await api("/v1/research/games");
    ui.researchError = "";
  } catch (error) {
    ui.researchError = String(error.message || error);
  }
  renderResearch();
}

function render() {
  renderHeader();
  renderOverview();
  renderSetup();
  renderServers();
  renderHealth();
  renderStats();
  renderNpcs();
  renderResearch();
  renderPublishState();
  syncNav();
}

function syncNav() {
  $$(".view").forEach((view) => view.classList.toggle("active", view.dataset.view === ui.view));
  $$(".rail-link").forEach((link) => link.classList.toggle("active", link.dataset.go === ui.view));
  $$(".dock-item").forEach((link) => link.classList.toggle("active", link.dataset.go === ui.view));
  $$(".segmented button").forEach((button) => button.classList.toggle("active", button.dataset.rosterMode === ui.rosterMode));
}

function showView(view) {
  if (!["overview", "setup", "servers", "health", "stats", "npcs", "research"].includes(view)) return;
  ui.view = view;
  syncNav();
  closeMenu();
  if (view === "npcs") renderNpcs();
  if (view === "research") loadResearch();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function openMenu() {
  const menu = $("#menu-popover");
  const button = $("#menu-button");
  if (!menu || !button) return;
  menu.hidden = false;
  button.setAttribute("aria-expanded", "true");
}

function closeMenu() {
  const menu = $("#menu-popover");
  const button = $("#menu-button");
  if (menu) menu.hidden = true;
  if (button) button.setAttribute("aria-expanded", "false");
}

function renderEventServers() {
  const select = $("#event-server");
  if (!select) return;
  const servers = ui.data?.servers || [];
  select.innerHTML = servers.length
    ? servers.map((server) => `<option value="${esc(server.id)}">${esc(server.name)}</option>`).join("")
    : '<option value="">No servers loaded</option>';
  const submit = $("#event-submit");
  if (submit) submit.disabled = !servers.length;
}

let sheetReturnFocus = null;

function openSheet() {
  if (!ui.token || !ui.data) {
    showView("overview");
    toast("Load live data before adding a world event.", "bad");
    return;
  }
  sheetReturnFocus = document.activeElement;
  renderEventServers();
  const sheet = $("#event-sheet");
  if (sheet) sheet.hidden = false;
  $("#event-kind")?.focus();
}

function closeSheet() {
  const sheet = $("#event-sheet");
  const wasOpen = Boolean(sheet && !sheet.hidden);
  if (sheet) sheet.hidden = true;
  if (wasOpen && sheetReturnFocus && sheetReturnFocus.focus) sheetReturnFocus.focus();
  sheetReturnFocus = null;
}

function trapSheetFocus(event) {
  const sheet = $("#event-sheet");
  if (!sheet || sheet.hidden || event.key !== "Tab") return false;
  const focusable = $$("button, input, select, textarea, a[href], [tabindex]:not([tabindex='-1'])", sheet)
    .filter((node) => !node.disabled && node.offsetParent !== null);
  if (!focusable.length) return false;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
    return true;
  }
  if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
    return true;
  }
  return false;
}

let toastTimer = 0;
function toast(message, tone = "") {
  const node = $("#toast");
  if (!node) return;
  node.textContent = message;
  node.className = "toast show " + (tone === "bad" ? "bad" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.className = "toast"; }, 3600);
}

async function readError(response) {
  const raw = await response.text();
  try {
    const parsed = JSON.parse(raw);
    return parsed.error || raw || "HTTP " + response.status;
  } catch {
    return raw || "HTTP " + response.status;
  }
}

async function api(path, options = {}) {
  if (!ui.token) throw new Error("Operator access key required. Open Overview or Settings to connect.");
  const headers = Object.assign({}, options.headers || {}, { Authorization: "Bearer " + ui.token });
  const response = await fetch(path, Object.assign({}, options, { headers, cache: "no-store" }));
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

async function load({ quiet = false } = {}) {
  if (!ui.token) {
    ui.data = null;
    ui.error = "";
    render();
    return false;
  }
  ui.loading = true;
  renderHeader();
  try {
    ui.data = await api("/v1/state");
    ui.error = "";
    ui.lastUpdated = new Date();
    if (ui.view === "research") await loadResearch();
    render();
    return true;
  } catch (error) {
    ui.error = String(error.message || error);
    if (/401|token/i.test(ui.error)) ui.data = null;
    render();
    if (!quiet) toast(ui.error, "bad");
    return false;
  } finally {
    ui.loading = false;
    renderHeader();
  }
}

async function applyBoost(serverId, button) {
  const select = document.querySelector(`[data-boost-select="${CSS.escape(serverId)}"]`);
  if (!select) return;
  button.disabled = true;
  try {
    const result = await api("/v1/boost", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ server_id: serverId, boost_level: Number(select.value) }),
    });
    toast(result.warning || `${result.server.name}: AI presence set to ${boostLabel(result.server.boost_level)}.`, result.warning ? "bad" : "");
    await load({ quiet: true });
  } catch (error) {
    toast(String(error.message || error), "bad");
  } finally {
    button.disabled = false;
  }
}

async function toggleThrottle() {
  const enabled = !(ui.data?.soft_throttle);
  try {
    const result = await api("/v1/throttle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
    toast(result.soft_throttle ? "Auto growth paused. Existing AI stay online." : "Auto growth resumed.");
    await load({ quiet: true });
  } catch (error) {
    toast(String(error.message || error), "bad");
  }
}

async function runTick(button) {
  if (button) button.disabled = true;
  try {
    const result = await api("/v1/tick", { method: "POST" });
    toast(`World advanced to step ${result.report.tick}.`);
    await load({ quiet: true });
  } catch (error) {
    toast(String(error.message || error), "bad");
  } finally {
    if (button) button.disabled = false;
  }
}

async function publishNow(button) {
  if (!ui.token) {
    showView("overview");
    toast("Paste your operator access key first.", "bad");
    return;
  }
  if (!pluginLinked()) {
    showView("overview");
    toast("Plugin not linked. Install the GENESIS plugin and paste your server key.", "bad");
    return;
  }
  if (button) button.disabled = true;
  try {
    const result = await api("/v1/publish", { method: "POST" });
    toast(`Published ${fmt(result.players)} AI citizens across ${fmt(result.servers)} servers to the game bridge.`);
    await load({ quiet: true });
  } catch (error) {
    toast(String(error.message || error), "bad");
  } finally {
    if (button) button.disabled = false;
  }
}

async function injectEvent(form) {
  if (!ui.token) {
    showView("overview");
    toast("Paste your operator access key first.", "bad");
    return;
  }
  const kind = $("#event-kind")?.value || "raid";
  const serverId = $("#event-server")?.value || "";
  const note = $("#event-note")?.value.trim() || "";
  if (!serverId) {
    toast("No server is available for this event.", "bad");
    return;
  }
  const labels = { raid: "Raid", festival: "Festival", ritual: "Ritual", story_arc: "Story beat" };
  const label = labels[kind] || humanize(kind);
  const server = serverName(serverId) || "the selected server";
  const submit = $("#event-submit");
  if (submit) submit.disabled = true;
  try {
    await api("/v1/event", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        kind,
        actor: "operator",
        server_id: serverId,
        visibility: "public",
        payload: { summary: note || `${label} on ${server}`, source: "operator" },
      }),
    });
    const result = await api("/v1/tick", { method: "POST" });
    toast(`${label} started on ${server}. World advanced to step ${result.report.tick}.`);
    form.reset();
    closeSheet();
    await load({ quiet: true });
  } catch (error) {
    toast(String(error.message || error), "bad");
  } finally {
    if (submit) submit.disabled = false;
  }
}

async function testConnection(button) {
  if (button) button.disabled = true;
  try {
    const response = await fetch("/health", { cache: "no-store" });
    if (!response.ok) throw new Error(await readError(response));
    const data = await response.json();
    setText("connection-result", `Reachable: ${data.service || "GENESIS"} · world step ${fmt(data.tick)} · ${fmt(data.servers)} servers`);
    toast("Service reachable.");
  } catch (error) {
    setText("connection-result", "Connection failed. Confirm the GENESIS service is running.");
    toast(String(error.message || error), "bad");
  } finally {
    if (button) button.disabled = false;
  }
}

async function connectWithToken(value) {
  ui.token = String(value || "").trim();
  if (ui.token) sessionStorage.setItem(TOKEN_KEY, ui.token); else sessionStorage.removeItem(TOKEN_KEY);
  const ok = await load();
  if (ok) {
    showView("overview");
    toast("Operator connected.");
  }
}

function bind() {
  document.addEventListener("click", (event) => {
    const go = event.target.closest("[data-go]");
    if (go) {
      showView(go.dataset.go);
      if (go.dataset.focusSearch) setTimeout(() => $("#npc-search")?.focus(), 120);
      return;
    }
    const apply = event.target.closest("[data-apply-boost]");
    if (apply) {
      applyBoost(apply.dataset.applyBoost, apply);
      return;
    }
    const roster = event.target.closest("[data-roster-server]");
    if (roster) {
      ui.serverFilter = roster.dataset.rosterServer;
      ui.rosterMode = "active";
      showView("npcs");
      renderNpcs();
      return;
    }
    const mode = event.target.closest("[data-roster-mode]");
    if (mode) {
      ui.rosterMode = mode.dataset.rosterMode;
      ui.rosterLimit = 48;
      syncNav();
      renderNpcs();
      return;
    }
    if (event.target.closest("[data-close-sheet]")) {
      closeSheet();
      return;
    }
    if (!event.target.closest("#menu-button") && !event.target.closest("#menu-popover")) closeMenu();
  });

  $("#menu-button")?.addEventListener("click", () => {
    const menu = $("#menu-popover");
    if (!menu) return;
    if (menu.hidden) openMenu(); else closeMenu();
  });
  $("#event-button")?.addEventListener("click", openSheet);
  $("#publish-button")?.addEventListener("click", (event) => publishNow(event.currentTarget));
  $("#refresh-button")?.addEventListener("click", () => load());
  $("#ov-refresh")?.addEventListener("click", () => load());
  $("#ov-advance")?.addEventListener("click", (event) => runTick(event.currentTarget));
  $("#ov-throttle")?.addEventListener("click", toggleThrottle);
  $("#setup-refresh")?.addEventListener("click", () => load());
  $("#servers-refresh")?.addEventListener("click", () => load());
  $("#health-refresh")?.addEventListener("click", () => load());
  $("#stats-refresh")?.addEventListener("click", () => load());
  $("#npc-refresh")?.addEventListener("click", () => load());
  $("#research-refresh")?.addEventListener("click", () => loadResearch());
  $("#setup-throttle")?.addEventListener("click", toggleThrottle);
  $("#test-connection")?.addEventListener("click", (event) => testConnection(event.currentTarget));

  $("#event-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    injectEvent(event.currentTarget);
  });

  $("#token-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    connectWithToken($("#token")?.value || "");
  });
  $("#overview-token-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    connectWithToken($("#overview-token")?.value || "");
  });
  $("#disconnect-button")?.addEventListener("click", () => {
    ui.token = "";
    ui.data = null;
    ui.research = null;
    ui.researchError = "";
    ui.error = "";
    ui.lastUpdated = null;
    sessionStorage.removeItem(TOKEN_KEY);
    render();
    showView("overview");
    toast("Operator session cleared.");
  });

  document.addEventListener("change", (event) => {
    const select = event.target.closest("[data-boost-select]");
    if (!select) return;
    const warning = document.querySelector(`[data-boost-warning="${CSS.escape(select.dataset.boostSelect)}"]`);
    if (warning) warning.hidden = Number(select.value) < 3;
  });

  $("#npc-search")?.addEventListener("input", (event) => {
    ui.query = event.target.value;
    ui.rosterLimit = 48;
    renderNpcs();
  });
  $("#npc-server-filter")?.addEventListener("change", (event) => {
    ui.serverFilter = event.target.value;
    ui.rosterLimit = 48;
    renderNpcs();
  });
  $("#npc-more")?.addEventListener("click", () => {
    ui.rosterLimit += 48;
    renderNpcs();
  });

  document.addEventListener("keydown", (event) => {
    if (trapSheetFocus(event)) return;
    if (event.key === "Escape") {
      closeMenu();
      closeSheet();
    }
    if ((event.key === "Enter" || event.key === " ") && event.target.matches(".server-mini")) {
      event.preventDefault();
      showView("servers");
    }
  });

  if (ui.token) {
    showView("overview");
    load();
  } else {
    showView("overview");
    render();
  }
  setInterval(() => {
    if (document.hidden || !ui.token || ui.loading) return;
    load({ quiet: true });
    if (ui.view === "research") loadResearch();
  }, 5000);
}

bind();
</script>
</body>
</html>""".replace("__WIDTH_CLASSES__", _WIDTH_CLASSES).replace("__CSP_NONCE__", nonce)
