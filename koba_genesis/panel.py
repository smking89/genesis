"""Dependency-free staff boost-control panel."""

from __future__ import annotations


def render_panel() -> str:
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KOBA GENESIS — Boost Control</title>
<style>
:root { color-scheme: dark; --bg:#090c11; --panel:#111823; --line:#263244; --ink:#e7eef8; --muted:#8fa0b7; --accent:#d6ff5f; --hot:#ff8f5a; }
* { box-sizing:border-box; }
body { margin:0; min-height:100vh; background:radial-gradient(circle at 20% 0%, #172232 0, var(--bg) 55%); color:var(--ink); font:14px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
header { display:flex; justify-content:space-between; align-items:baseline; gap:16px; padding:28px clamp(20px,5vw,72px) 18px; border-bottom:1px solid var(--line); }
h1 { margin:0; font-size:clamp(20px,3vw,30px); letter-spacing:.08em; }
h1 span { color:var(--accent); font-weight:400; font-size:.58em; letter-spacing:.18em; }
main { padding:24px clamp(20px,5vw,72px) 60px; }
.toolbar { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:20px; max-width:1200px; }
.banner { margin:16px 0 0; padding:12px 14px; border-left:4px solid var(--line); background:#0f151e; color:var(--muted); max-width:1200px; }
.banner.ok { border-color:#70d68a; color:#baf5c8; }
.banner.warning { border-color:#e2b93b; background:#2b2512; color:#ffe7a3; }
.banner.critical { border-color:#ff5d5d; background:#2d1417; color:#ffc1c1; }
.meters { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; max-width:1200px; margin:10px 0 20px; }
.meter { background:#0f151e; border:1px solid var(--line); padding:10px 12px; }
.meter .label { display:flex; justify-content:space-between; color:var(--muted); font-size:10px; text-transform:uppercase; letter-spacing:.1em; }
.meter .track { height:6px; background:#070b10; margin-top:8px; overflow:hidden; }
.meter .fill { height:100%; width:0; background:var(--accent); transition:width .25s ease; }
.meter.warning .fill { background:#e2b93b; }
.meter.critical .fill { background:#ff5d5d; }
label { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.1em; }
input { background:#0b1119; border:1px solid var(--line); color:var(--ink); padding:9px 10px; min-width:270px; }
button { background:var(--accent); border:0; color:#101509; font:700 12px ui-monospace,monospace; padding:10px 14px; cursor:pointer; }
button.secondary { background:transparent; border:1px solid var(--line); color:var(--ink); }
button:hover { filter:brightness(1.08); }
#status { color:var(--muted); margin-left:auto; min-height:1.5em; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(285px,1fr)); gap:14px; max-width:1200px; }
.card { background:linear-gradient(180deg,#141d29,#0f151e); border:1px solid var(--line); padding:18px; position:relative; }
.card h2 { font-size:15px; margin:0 0 2px; }
.region { color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:.14em; }
.stats { display:flex; gap:18px; margin:18px 0; }
.stat b { display:block; color:var(--accent); font-size:22px; line-height:1; }
.stat span { color:var(--muted); font-size:10px; text-transform:uppercase; letter-spacing:.08em; }
.control { display:flex; gap:8px; align-items:center; }
select { background:#0b1119; border:1px solid var(--line); color:var(--ink); padding:9px; }
.card .state { color:var(--muted); font-size:11px; margin-top:10px; min-height:1.4em; }
.roster { border-top:1px solid var(--line); margin-top:14px; padding-top:10px; color:var(--muted); font-size:10px; }
.roster b { color:var(--ink); font-weight:400; }
.roster .entry { display:flex; justify-content:space-between; gap:8px; padding:2px 0; }
.roster .entry span:last-child { color:var(--accent); }
.note { color:var(--muted); font-size:11px; margin-top:26px; max-width:760px; }
.error { color:var(--hot); }
@media (max-width:620px) { header { display:block; } #status { margin:14px 0 0; } input { min-width:0; flex:1; } }
</style>
</head>
<body>
<header>
  <h1>KOBA GENESIS <span>BOOST CONTROL</span></h1>
  <div class="region">staff-only simulation surface</div>
</header>
<main>
  <div id="banner" class="banner">Hardware telemetry unavailable until a token is entered.</div>
  <div id="meters" class="meters"></div>
  <div class="toolbar">
    <label for="token">Operator token</label>
    <input id="token" type="password" autocomplete="off" placeholder="paste the serve token">
    <button id="refresh" class="secondary">Refresh</button>
    <button id="throttle" class="secondary">Soft throttle</button>
    <div id="status">Enter a token to load servers.</div>
  </div>
  <div id="learning" class="banner">Adaptive learning summary loads with the server list.</div>
  <div id="tag-mode" class="banner">AI tag mode loads with the server list.</div>
  <div id="servers" class="grid"></div>
  <p class="note">Boost levels scale the AI target on the next network-brain pass. An unlimited server has no hard online cap; operators see host warnings before increasing boost. This panel changes simulation allocation only; it does not create accounts or connect clients. GENESIS identities are declared AI.</p>
</main>
<script>
const tokenInput = document.getElementById('token');
const status = document.getElementById('status');
const grid = document.getElementById('servers');
const banner = document.getElementById('banner');
const meters = document.getElementById('meters');
const learningPanel = document.getElementById('learning');
const tagPanel = document.getElementById('tag-mode');
const throttleButton = document.getElementById('throttle');
tokenInput.value = sessionStorage.getItem('genesis-token') || '';
tokenInput.addEventListener('change', () => { sessionStorage.setItem('genesis-token', tokenInput.value); load(); });

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  const token = tokenInput.value.trim();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const response = await fetch(path, Object.assign({}, options, { headers }));
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || ('HTTP ' + response.status));
  }
  return response.json();
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function render(servers) {
  grid.replaceChildren();
  for (const server of servers) {
    const card = element('article', 'card');
    card.appendChild(element('h2', '', server.name));
    card.appendChild(element('div', 'region', server.region + ' / boost ' + server.boost_level));
    const stats = element('div', 'stats');
    const cap = server.max_ai_players === null || server.max_ai_players === undefined ? 'unlimited' : server.max_ai_players;
    const slots = server.server_max_slots === null || server.server_max_slots === undefined ? '∞' : server.server_max_slots;
    for (const [value, label] of [[server.online_ai, 'ai online'], [server.human_online_count, 'humans'], [server.queued_ai, 'queued'], [server.target_ai_players, 'target'], [cap, 'ai cap'], [slots, 'slots']]) {
      const stat = element('div', 'stat');
      stat.appendChild(element('b', '', String(value)));
      stat.appendChild(element('span', '', label));
      stats.appendChild(stat);
    }
    card.appendChild(stats);
    const control = element('div', 'control');
    const select = document.createElement('select');
    for (let level = 0; level <= 5; level += 1) {
      const option = document.createElement('option');
      option.value = String(level);
      option.textContent = 'Level ' + level;
      if (level === server.boost_level) option.selected = true;
      select.appendChild(option);
    }
    const apply = element('button', '', 'Apply boost');
    const state = element('div', 'state');
    apply.addEventListener('click', async () => {
      apply.disabled = true;
      state.className = 'state';
      state.textContent = 'Applying...';
      try {
        const result = await api('/v1/boost', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({server_id: server.id, boost_level: Number(select.value)})
        });
        state.textContent = 'Applied. Target is now ' + (result.server.max_ai_players === null ? 'unlimited / ' + result.server.target_ai_players : result.server.max_ai_players) + '.';
        await load();
      } catch (error) {
        state.className = 'state error';
        state.textContent = String(error.message || error);
      } finally {
        apply.disabled = false;
      }
    });
    control.appendChild(select);
    control.appendChild(apply);
    card.appendChild(control);
    card.appendChild(state);
    const roster = element('div', 'roster');
    const active = server.active_roster || [];
    const queued = server.queued_roster || [];
    roster.appendChild(element('div', '', 'ACTIVE ' + active.length + (queued.length ? ' / WAITING ' + queued.length : '')));
    for (const player of active.slice(0, 10)) {
      const entry = element('div', 'entry');
      entry.appendChild(element('b', '', player.display_name || player.ai_player_id));
      entry.appendChild(element('span', '', [player.faction, player.family_name, player.mood].filter(Boolean).join(' · ')));
      roster.appendChild(entry);
    }
    for (const player of queued.slice(0, 5)) {
      const entry = element('div', 'entry');
      entry.appendChild(element('b', '', player.display_name || player.ai_player_id));
      entry.appendChild(element('span', '', 'queued'));
      roster.appendChild(entry);
    }
    card.appendChild(roster);
    grid.appendChild(card);
  }
}

function renderWarning(hardware) {
  banner.className = 'banner';
  meters.replaceChildren();
  if (!hardware) {
    banner.textContent = 'Hardware telemetry unavailable.';
    return;
  }
  const state = hardware.status || hardware.warning || 'ok';
  banner.classList.add(state);
  const label = state === 'critical' ? 'CRITICAL' : state === 'warning' ? 'WARNING' : 'OK';
  banner.textContent = label + ' — ' + (hardware.summary || 'Host healthy');
  const metrics = [
    ['CPU', hardware.cpu_percent, 100, '%', state],
    ['RAM', hardware.ram_percent, 100, '%', state],
  ];
  if (hardware.fps !== null && hardware.fps !== undefined) {
    metrics.push(['SERVER FPS', hardware.fps, 60, '', hardware.fps < 15 ? 'critical' : hardware.fps < 30 ? 'warning' : 'ok']);
  }
  for (const [name, value, max, suffix, severity] of metrics) {
    const meter = element('div', 'meter ' + severity);
    const head = element('div', 'label');
    head.appendChild(element('span', '', name));
    head.appendChild(element('span', '', value === null || value === undefined ? 'n/a' : value + suffix));
    meter.appendChild(head);
    const track = element('div', 'track');
    const fill = element('div', 'fill');
    fill.style.width = (value === null || value === undefined ? 0 : Math.max(0, Math.min(100, value / max * 100))) + '%';
    track.appendChild(fill);
    meter.appendChild(track);
    meters.appendChild(meter);
  }
}

function renderLearning(learning, softThrottle) {
  learningPanel.className = 'banner ' + (softThrottle ? 'warning' : 'ok');
  if (!learning) {
    learningPanel.textContent = 'Adaptive learning summary unavailable.';
    return;
  }
  const username = learning.username || {};
  const playstyle = learning.playstyle || {};
  const build = learning.build || {};
  const sequence = (build.best_sequence || []).join(' > ') || 'no raid template yet';
  learningPanel.textContent = 'LEARNING — usernames observed ' + (username.observed || 0)
    + ' · encounters ' + (playstyle.observations || 0)
    + ' · base raids ' + (build.observations || 0)
    + ' · best base ' + sequence
    + (softThrottle ? ' · soft throttle active' : '');
  throttleButton.textContent = softThrottle ? 'Soft throttle: ON' : 'Soft throttle: OFF';
}

function renderTag(showAiTag) {
  tagPanel.className = 'banner ' + (showAiTag ? 'ok' : '');
  tagPanel.textContent = showAiTag
    ? 'AI TAG — public chat prepends the configured AI prefix.'
    : 'AI TAG — hidden in public chat (show_ai_tag=false).';
}

async function load() {
  if (!tokenInput.value.trim()) {
    status.className = '';
    status.textContent = 'Enter a token to load servers.';
    grid.replaceChildren();
    renderWarning(null);
    return;
  }
  status.className = '';
  status.textContent = 'Loading...';
  try {
    const data = await api('/v1/servers');
    render(data.servers);
    renderWarning(data.hardware);
    renderLearning(data.learning, data.soft_throttle);
    renderTag(data.show_ai_tag);
    status.textContent = 'Updated tick ' + data.tick + '.';
  } catch (error) {
    status.className = 'error';
    status.textContent = String(error.message || error);
  }
}

document.getElementById('refresh').addEventListener('click', load);
throttleButton.addEventListener('click', async () => {
  try {
    const current = throttleButton.textContent.endsWith('ON');
    await api('/v1/throttle', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({enabled: !current})
    });
    await load();
  } catch (error) {
    status.className = 'error';
    status.textContent = String(error.message || error);
  }
});
if (tokenInput.value) load();
setInterval(() => { if (tokenInput.value.trim()) load(); }, 5000);
</script>
</body>
</html>"""
