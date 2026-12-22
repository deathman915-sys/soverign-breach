/**
 * Sovereign Breach - shell and app screens.
 * The look lives in css/style.css; this file builds the login, the top status
 * bar, the launcher rail, the dock, the windows and each app's screen.
 */

// Transport shim: the shell still calls exposed Python ops through the curried
// Eel call shape everywhere. LocalNet (js/netclient.js) speaks the JSON
// WebSocket protocol to the Python server; this Proxy reproduces that call
// shape on top of it, and maps the three server->client pushes exposed below
// onto LocalNet events.
const eel = new Proxy({}, {
    get(_target, name) {
        if (typeof name === 'symbol') return undefined;
        const key = String(name);
        if (key === 'expose') {
            const eventFor = { update_hud: 'hud', trigger_event: 'game_event', update_tasks: 'tasks' };
            return (fn) => {
                if (typeof fn === 'function' && eventFor[fn.name] && window.LocalNet) {
                    window.LocalNet.on(eventFor[fn.name], fn);
                }
                return fn;
            };
        }
        if (key === 'then' || typeof key === 'symbol') return undefined;
        return (...args) => () => window.LocalNet.call(key, ...args);
    },
});
window.eel = eel;

let gameState = null;
let openWindows = {};
let zIndexCounter = 1000;
let startMenuOpen = false;
let mapInstance = null;
let mapMarkers = {};
let mapHitMarkers = {};
let currentRemoteIp = null;
let currentBounceChain = [];
let lastMapNodes = [];
let bouncePolyline = null;
let mapSelectedNode = null;
let dragTarget = null, dragOffX = 0, dragOffY = 0;
let audioCtx = null;
let borderLayer = null; // Phase 23: GeoJSON borders
let activeNPCLines = []; // Phase 23: Visible blips

// Desktop backdrops are drawn in CSS (see #desktop[data-backdrop] in style.css).
// null picks the plain one. The choice is kept between sessions.
const BACKDROPS = ['grid', 'rings', 'void'];
function setBackground(name) {
    const desktop = document.getElementById('desktop');
    if (!desktop) return;
    const pick = BACKDROPS.includes(name) ? name : 'void';
    desktop.dataset.backdrop = pick;
    try { localStorage.setItem('sb.backdrop', pick); } catch (e) { /* storage may be off */ }
    closeDesktopMenu();
}
function restoreBackground() {
    let saved = null;
    try { saved = localStorage.getItem('sb.backdrop'); } catch (e) { /* storage may be off */ }
    const desktop = document.getElementById('desktop');
    if (desktop && BACKDROPS.includes(saved)) desktop.dataset.backdrop = saved;
}
const MusicManager = {
    player: null, currentId: null, volume: 0.2,
    tracks: { 'default': 'serenity', 'tense': 'mystique', 'action': 'A94FINAL', 'death': 'symphonic' },
    async init() {
        if (this.player) return true;
        if (typeof ChiptuneJsPlayer === 'undefined' || typeof libopenmpt === 'undefined') {
            console.warn("OS: Music Engine components not found.");
            return false;
        }
        if (libopenmpt.calledRun === false) {
            await new Promise(r => { const check = setInterval(() => { if (libopenmpt.calledRun) { clearInterval(check); r(); } }, 100); });
        }
        try {
            this.player = new ChiptuneJsPlayer(new ChiptuneJsConfig(-1));
            console.log("OS: Music Engine Initialized (Agnostic)");
            return true;
        } catch(e) { console.error("OS: Music Engine failure", e); return false; }
    },
    async play(id) {
        if (this.currentId === id) return;
        const ready = await this.init(); if (!ready) return;
        const baseName = this.tracks[id]; if (!baseName) return;
        this.stop(); this.currentId = id;
        const extensions = ['.s3m', '.xm', '.mod', '.it', '.uni'];
        for (const ext of extensions) {
            const src = `assets/music/${baseName}${ext}`;
            try {
                const response = await fetch(src, { method: 'HEAD' });
                if (response.ok) {
                    this.player.load(src, (buffer) => {
                        if (this.currentId === id && this.player) this.player.play(buffer);
                    });
                    console.log(`OS: Playing Tracker Scroll: ${src}`);
                    break;
                }
            } catch(e) {}
        }
    },
    stop() { if (this.player) { try { this.player.stop(); } catch(e) {} this.currentId = null; } },
    setVolume(v) { this.volume = v; }
};

// =========================================================================
// Initialization & Login
// =========================================================================
async function initLogin() {
    console.log("OS: Initializing Login Screen...");
    const userList = document.getElementById('user-list');
    const nameInput = document.getElementById('login-name');
    const codeInput = document.getElementById('login-code');
    const proceedBtn = document.getElementById('login-proceed');
    const newBtn = document.getElementById('login-new-user');
    const retireBtn = document.getElementById('login-retire');
    restoreBackground();
    restoreRailState();
    playBootLog();
    if (nameInput) nameInput.focus();
    [nameInput, codeInput].forEach(inp => {
        if (inp) inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && proceedBtn) proceedBtn.click(); });
    });

    const refreshUserList = async () => {
        if (!userList) return [];
        userList.innerHTML = '<div style="color:var(--text-dim); padding:8px; font-style:italic;">Reading identity store...</div>';
        try {
            if (!window.eel || !window.eel.list_profiles) {
                userList.innerHTML = '<div style="color:var(--orange); padding:8px;">Waiting for the game bridge...</div>';
                return [];
            }
            const profiles = await eel.list_profiles()();
            console.log("OS: Profiles received", profiles);
            if (!Array.isArray(profiles) || profiles.length === 0) {
                userList.innerHTML = '<div style="color:var(--text-dim); padding:8px; font-style:italic;">No identities stored yet</div>';
                return [];
            }
            userList.innerHTML = profiles.map(p => `<div class="user-name" style="cursor:pointer; padding:2px 5px;">${p}</div>`).join('');
            userList.querySelectorAll('.user-name').forEach(el => {
                el.onclick = () => {
                    const name = el.textContent.trim();
                    nameInput.value = name;
                    if (name === "TESTER") codeInput.value = "TESTER";
                    else codeInput.value = "";
                    codeInput.focus();
                };
            });
            return profiles;
        } catch (e) {
            console.error("OS: refreshUserList failed", e);
            userList.innerHTML = '<div style="color:var(--red); padding:8px;">CONNECTION ERROR</div>';
            return [];
        }
    };

    let currentProfiles = [];
    window.globalRefreshUserList = async () => { currentProfiles = await refreshUserList(); };

    // Wait for bridge then refresh
    let bridgeReady = false;
    for (let i = 0; i < 100; i++) {
        if (window.eel && window.eel.list_profiles) {
            bridgeReady = true;
            break;
        }
        await new Promise(r => setTimeout(r, 100));
    }

    if (bridgeReady) {
        currentProfiles = await refreshUserList();
    } else {
        console.error("OS: Eel bridge failed after 10s!");
        if (userList) userList.innerHTML = '<div style="color:var(--red); padding:8px;">BRIDGE TIMEOUT</div>';
    }

    if (proceedBtn) {
        proceedBtn.onclick = async () => {
            const name = nameInput.value.trim();
            const password = codeInput.value.trim();
            if (!name || !password) return alert("Credentials required.");
            
            // Activate audio on user gesture
            if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            if (audioCtx.state === 'suspended') audioCtx.resume();
            
            MusicManager.init().then(() => {
                if (MusicManager.player && MusicManager.player.context) {
                    if (MusicManager.player.context.state === 'suspended') {
                        MusicManager.player.context.resume();
                    }
                }
                MusicManager.play('default');
            });
            try {
                if (currentProfiles.includes(name)) {
                    const res = await eel.load_player_profile(name, password)();
                    if (res.success) await initOS();
                    else alert(res.error || "Invalid Authorization Code.");
                } else {
                    const res = await eel.set_player_profile(name, name, password)();
                    if (res.success) await initOS();
                    else alert("Profile creation failed.");
                }
            } catch (e) { console.error("OS: Login RPC failure", e); }
        };
    }
    if (newBtn) newBtn.onclick = () => { nameInput.value = ""; codeInput.value = ""; nameInput.focus(); };
    if (retireBtn) {
        retireBtn.onclick = async () => {
            const name = nameInput.value.trim();
            if (!name || !currentProfiles.includes(name)) return alert("Select an identity to retire.");
            if (confirm(`PERMANENTLY DELETE profile ${name}? This cannot be undone.`)) {
                await eel.delete_player_profile(name)();
                currentProfiles = await refreshUserList();
                nameInput.value = ""; codeInput.value = "";
            }
        };
    }
}

// Decorative start-up lines on the login screen. Shown all at once when the
// player prefers less motion.
function playBootLog() {
    const log = document.getElementById('boot-log');
    if (!log || log.dataset.played) return;
    log.dataset.played = '1';
    const lines = [
        ['', 'sovereign shell 0.4 (local gateway)'],
        ['ok', 'memory test ............ pass'],
        ['ok', 'mount /vfs ............. done'],
        ['ok', 'modem handshake ........ done'],
        ['ok', 'route table ............ 0 hops'],
        ['ok', 'trace guard ............ armed'],
        ['warn', 'identity ............... locked'],
        ['', ''],
        ['', 'awaiting operator credentials'],
    ];
    const render = (l) => l[0] ? `[<span class="${l[0]}">${l[0] === 'ok' ? ' ok ' : 'warn'}</span>] ${l[1]}` : l[1];
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) { log.innerHTML = lines.map(render).join('\n'); return; }
    let i = 0;
    const next = () => {
        if (i >= lines.length) return;
        log.innerHTML += (i ? '\n' : '') + render(lines[i++]);
        setTimeout(next, 90 + Math.random() * 140);
    };
    next();
}

async function initOS() {
    const login = document.getElementById('login-screen');
    if (login) login.style.display = 'none';
    // The desktop starts inert behind the login screen; let the keyboard in now.
    ['desktop', 'taskbar'].forEach(id => { const el = document.getElementById(id); if (el) el.removeAttribute('inert'); });
    try {
        gameState = await eel.get_game_state()();
        updateHUD(); buildStartMenu(); await buildLauncherRail();
        await setSpeed(1);
        await maybeOpenTutorial();
        VoiceSystem.syncToggle();
        syncSfxToggle();
        // Land the boot line just after the boot log has finished typing out.
        setTimeout(() => VoiceSystem.play('boot'), 800);
    } catch (e) { console.error("OS: Boot failure", e); }
}

window.setSpeed = setSpeed;

function updateHUD() {
    if (!gameState || !gameState.clock || !gameState.player) return;
    const el = (id) => document.getElementById(id);
    if (el('clock-display')) el('clock-display').textContent = gameState.clock.full_str || '00:00:00';
    
    // Financial HUD
    if (el('player-balance')) {
        const bal = el('player-balance');
        bal.textContent = gameState.player.balance_str || '0c';
        // Pulse red/orange if hot ratio is high
        if (gameState._hot_ratio > 0.1) {
            bal.style.color = "var(--orange)";
            bal.style.textShadow = "0 0 5px var(--red)";
        } else {
            bal.style.color = "var(--green)";
            bal.style.textShadow = "none";
        }
    }

    if (el('player-handle')) el('player-handle').textContent = gameState.player.handle;
    if (gameState.clock.speed_multiplier !== undefined) markSpeedButtons(gameState.clock.speed_multiplier);
    
    // Neuromancer & Credit HUD
    if (el('neuromancer-display')) {
        let text = gameState.player.neuromancer_str || '';
        if (gameState.player.credit_score !== undefined) {
            text += ` | CS:${gameState.player.credit_score}`;
        }
        el('neuromancer-display').textContent = text;
    }

    if (el('connection-status')) el('connection-status').textContent = `LOCAL: ${gameState.player.localhost_ip || '127.0.0.1'}`;
}

async function setSpeed(speed) { await eel.set_speed(speed)(); markSpeedButtons(speed); }

// Light the SIM button that matches the current simulation speed.
function markSpeedButtons(speed) {
    const active = Number(speed);
    document.querySelectorAll('.speed-btn').forEach(b => {
        b.classList.toggle('active', parseInt(b.dataset.speed, 10) === active);
    });
}

async function buildStartMenu() {
    const appsContainer = document.getElementById('start-apps');
    if (appsContainer) appsContainer.innerHTML = '';
    try {
        const availableApps = await eel.list_apps()();
        const categories = {};
        availableApps.forEach(app => {
            if (!categories[app.category]) categories[app.category] = [];
            categories[app.category].push(app);
        });
        const categoryLabels = { network: 'NETWORK', system: 'SYSTEM', finance: 'FINANCE', tools: 'TOOLS' };
        for (const [cat, apps] of Object.entries(categories)) {
            const section = document.createElement('div');
            section.className = 'start-section';
            section.innerHTML = `<div class="start-section-title">${categoryLabels[cat] || cat.toUpperCase()}</div>`;
            const container = document.createElement('div');
            container.id = `start-${cat}-items`;
            apps.forEach(app => {
                const item = document.createElement('div');
                item.className = 'start-item';
                item.setAttribute('role', 'menuitem');
                item.tabIndex = 0;
                item.innerHTML = `<div class="start-icon">${app.icon}</div><span>${app.name}</span>`;
                item.onclick = (e) => { e.stopPropagation(); openApp(app.app_id); closeStartMenu(); };
                container.appendChild(item);
            });
            section.appendChild(container);
            if (appsContainer) appsContainer.appendChild(section);
        }
    } catch (e) { console.error("OS: Start Menu Build Failed", e); }
}

function toggleStartMenu() {
    startMenuOpen = !startMenuOpen;
    const menu = document.getElementById('start-menu');
    const btn = document.getElementById('start-btn');
    if (btn) { btn.classList.toggle('open', startMenuOpen); btn.setAttribute('aria-expanded', String(startMenuOpen)); }
    if (menu) {
        if (startMenuOpen) buildStartMenu();
        menu.classList.toggle('open', startMenuOpen);
        const filter = document.getElementById('start-filter');
        if (filter && startMenuOpen) { filter.value = ''; setTimeout(() => filter.focus(), 0); }
    }
}

function closeStartMenu() {
    startMenuOpen = false;
    const menu = document.getElementById('start-menu'); if (menu) menu.classList.remove('open');
    const btn = document.getElementById('start-btn'); if (btn) { btn.classList.remove('open'); btn.setAttribute('aria-expanded', 'false'); }
}

// Typing in the launcher menu hides programs whose name doesn't match;
// Enter opens the first one still showing.
function filterStartMenu(text) {
    const q = (text || '').trim().toLowerCase();
    document.querySelectorAll('#start-apps .start-section').forEach(section => {
        let shown = 0;
        section.querySelectorAll('.start-item').forEach(item => {
            const hit = !q || item.textContent.toLowerCase().includes(q);
            item.classList.toggle('hidden', !hit);
            if (hit) shown++;
        });
        section.classList.toggle('hidden', shown === 0);
    });
}
document.addEventListener('DOMContentLoaded', () => {
    const filter = document.getElementById('start-filter');
    if (!filter) return;
    filter.addEventListener('input', () => filterStartMenu(filter.value));
    filter.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { closeStartMenu(); return; }
        if (e.key !== 'Enter') return;
        const first = document.querySelector('#start-apps .start-item:not(.hidden)');
        if (first) first.click();
    });
});

// -------------------------------------------------------------------------
// Launcher rail: a labelled cyberdeck column, grouped like the start menu.
// Each row carries the hotkey glyph and the full program name; a lit row mark
// shows an open program and the focused one is highlighted. The rail folds
// down to a glyph column with the toggle button or the "[" key; the choice is
// remembered between sessions.
// -------------------------------------------------------------------------
const RAIL_CATEGORY_LABELS = { network: 'NETWORK', system: 'SYSTEM', finance: 'FINANCE', tools: 'TOOLS' };
let lastTraceState = { active: false, progress: 0 };
let traceHalfCued = false;

function syncRailToggle(btn) {
    if (!btn) return;
    const collapsed = document.body.classList.contains('rail-collapsed');
    btn.innerHTML = collapsed ? '&raquo;' : 'COLLAPSE <span class="rail-key">[</span>';
    btn.setAttribute('aria-expanded', String(!collapsed));
    btn.setAttribute('aria-label', collapsed ? 'Expand programs rail' : 'Collapse programs rail');
    btn.title = collapsed ? 'Expand programs rail ([)' : 'Collapse programs rail ([)';
}

function restoreRailState() {
    let saved = null;
    try { saved = localStorage.getItem('sb.railCollapsed'); } catch (e) { /* storage may be off */ }
    let collapsed;
    if (saved === '1' || saved === '0') {
        collapsed = saved === '1';
    } else {
        // Tablets / narrow screens start folded to the 56 px glyph column.
        const coarse = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
        const narrow = window.matchMedia && window.matchMedia('(max-width: 1100px)').matches;
        collapsed = !!(coarse || narrow);
    }
    document.body.classList.toggle('rail-collapsed', collapsed);
    syncRailToggle(document.getElementById('rail-toggle'));
}

function toggleRail() {
    const collapsed = !document.body.classList.contains('rail-collapsed');
    document.body.classList.toggle('rail-collapsed', collapsed);
    try { localStorage.setItem('sb.railCollapsed', collapsed ? '1' : '0'); } catch (e) { /* storage may be off */ }
    syncRailToggle(document.getElementById('rail-toggle'));
    hideRailTip();
    // Maximised windows and Leaflet maps measure the work area; let them refit.
    const rail = document.getElementById('launcher-rail');
    const mark = document.getElementById('desktop-mark');
    if (mark && rail) mark.style.left = `calc(50% + ${rail.offsetWidth} / 2)`;
    if (mapInstance) setTimeout(() => mapInstance.invalidateSize(), 180);
}

function applyTraceGuard(trace) {
    const guard = document.getElementById('trace-guard');
    if (!guard) return;
    const active = !!(trace && trace.active);
    const pct = trace && typeof trace.progress === 'number' ? Math.round(trace.progress * 100) : 0;
    guard.classList.toggle('active', active);
    const state = document.getElementById('trace-guard-state');
    if (state) state.textContent = active ? `TRACING ${pct}%` : 'ARMED';
    guard.title = active ? 'Trace in progress' : 'Trace guard armed';
}

async function buildLauncherRail() {
    const rail = document.getElementById('launcher-rail');
    if (!rail) return;
    try {
        const apps = await eel.list_apps()();
        const order = ['network', 'tools', 'system', 'finance'];
        const groups = {};
        apps.forEach(a => { (groups[a.category] = groups[a.category] || []).push(a); });
        const cats = Object.keys(groups).sort((a, b) => {
            const ia = order.indexOf(a), ib = order.indexOf(b);
            return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
        });
        rail.innerHTML = '';
        const list = document.createElement('div');
        list.className = 'rail-list';
        cats.forEach(cat => {
            const section = document.createElement('div');
            section.className = 'rail-section';
            section.dataset.category = cat;
            const caption = document.createElement('div');
            caption.className = 'rail-caption';
            caption.textContent = RAIL_CATEGORY_LABELS[cat] || cat.toUpperCase();
            section.appendChild(caption);
            groups[cat].forEach(app => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'rail-btn';
                btn.dataset.app = app.app_id;
                btn.dataset.label = app.name;
                btn.title = app.name;
                btn.setAttribute('aria-label', app.name);
                const glyph = document.createElement('span');
                glyph.className = 'rail-glyph';
                glyph.textContent = app.icon;
                const name = document.createElement('span');
                name.className = 'rail-name';
                name.textContent = app.name;
                btn.appendChild(glyph);
                btn.appendChild(name);
                btn.onclick = () => openApp(app.app_id);
                btn.onmouseenter = () => { if (document.body.classList.contains('rail-collapsed')) showRailTip(btn); };
                btn.onmouseleave = hideRailTip;
                section.appendChild(btn);
            });
            list.appendChild(section);
        });
        rail.appendChild(list);

        const footer = document.createElement('div');
        footer.className = 'rail-footer';
        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.id = 'rail-toggle';
        toggle.className = 'rail-toggle';
        toggle.setAttribute('aria-controls', 'launcher-rail');
        toggle.onclick = toggleRail;
        footer.appendChild(toggle);
        const guard = document.createElement('div');
        guard.id = 'trace-guard';
        guard.className = 'trace-guard';
        guard.setAttribute('role', 'status');
        guard.setAttribute('aria-live', 'polite');
        guard.innerHTML = '<span class="tg-dot"></span><span class="tg-prefix">TRACE GUARD: </span><span id="trace-guard-state">ARMED</span>';
        footer.appendChild(guard);
        rail.appendChild(footer);

        syncRailToggle(toggle);
        applyTraceGuard(lastTraceState);
        markRunningApps();
    } catch (e) { console.error("OS: launcher rail build failed", e); }
}

function showRailTip(btn) {
    let tip = document.getElementById('rail-tip');
    if (!tip) { tip = document.createElement('div'); tip.id = 'rail-tip'; document.body.appendChild(tip); }
    const r = btn.getBoundingClientRect();
    tip.textContent = btn.dataset.label || '';
    tip.style.top = (r.top + r.height / 2) + 'px';
    tip.classList.remove('hidden');
}
function hideRailTip() { const tip = document.getElementById('rail-tip'); if (tip) tip.classList.add('hidden'); }

// A row is lit while its program has an open window ('running') and gets the
// bright treatment while that window has focus ('active').
function markRunningApps() {
    const focused = activeWindowId();
    document.querySelectorAll('#launcher-rail .rail-btn').forEach(b => {
        const id = b.dataset.app;
        b.classList.toggle('running', !!openWindows[id]);
        b.classList.toggle('active', !!openWindows[id] && id === focused);
    });
}

// role=button / role=menuitem elements are divs with an onclick; let Enter and
// Space activate them the way a real <button> would.
document.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const t = e.target;
    if (!t || !t.matches || !t.matches('[role="button"], [role="menuitem"]')) return;
    e.preventDefault();
    t.click();
});

document.addEventListener('click', (e) => {
    const menu = document.getElementById('start-menu'), btn = document.getElementById('start-btn');
    if (startMenuOpen && menu && !menu.contains(e.target) && e.target !== btn) closeStartMenu();
    hideRailTip();
});

async function openApp(appId) {
    if (openWindows[appId]) {
        if (openWindows[appId].isMinimized) restoreApp(appId);
        else focusWindow(appId);
        return;
    }
    try {
        const allApps = await eel.list_apps()();
        const appDef = allApps.find(a => a.app_id === appId);
        if (!appDef) return showNotification("Software not available.", "warning");

        const appData = await eel.open_app(appId)();
        if (!appData || appData.error) { showNotification(appData ? appData.error : "No data from app", "critical"); return; }

        const container = document.getElementById('windows-container');
        const win = document.createElement('div');
        win.className = 'app-window open';
        win.id = `window-${appId}`;
        win.setAttribute('role', 'dialog');
        win.setAttribute('aria-label', appDef.name);
        win.tabIndex = -1;

        // Positions are inside #windows-container, which already sits between
        // the status bar, the launcher rail and the dock.
        if (appId === 'map') {
            // The map opens filling the work area
            setWindowFill(win);
            win.classList.add('maximized');
        } else if (appId === 'tutorial') {
            // Bottom-left by default so Remote's controls (top-left of its window)
            // and the World Map list panel (right edge) stay usable while Tutorial
            // is pinned above the other windows.
            const area = container.getBoundingClientRect();
            const w = Math.min(appDef.window_size[0], Math.max(300, area.width - 20));
            const h = Math.min(appDef.window_size[1], Math.max(200, area.height - 20));
            win.style.width = w + 'px';
            win.style.height = h + 'px';
            win.style.left = '16px';
            win.style.top = Math.max(0, area.height - h - 16) + 'px';
        } else {
            const area = container.getBoundingClientRect();
            const n = Object.keys(openWindows).length % 8;
            const w = Math.min(appDef.window_size[0], Math.max(300, area.width - 20));
            const h = Math.min(appDef.window_size[1], Math.max(200, area.height - 20));
            win.style.width = w + 'px';
            win.style.height = h + 'px';
            win.style.top = Math.max(0, Math.min(16 + n * 28, area.height - h)) + 'px';
            win.style.left = Math.max(0, Math.min(24 + n * 28, area.width - w)) + 'px';
        }
        win.style.zIndex = ++zIndexCounter;

        win.innerHTML = `
            <div class="title-bar" onpointerdown="startDrag(event, document.getElementById('window-${appId}'))" ondblclick="toggleMaximize('${appId}')">
                <div class="title-text">
                    <span class="win-state standby">STANDBY</span>
                    <h2 class="title-name">${appDef.name}</h2>
                    <span class="title-path">~/bin/${appId}</span>
                </div>
                <div class="win-controls">
                    <button class="win-btn win-min" onclick="minimizeApp('${appId}')" title="Minimise" aria-label="Minimise ${appDef.name}">_</button>
                    <button class="win-btn win-close" onclick="closeApp('${appId}')" title="Close (Esc)" aria-label="Close ${appDef.name}">x</button>
                </div>
            </div>
            <div class="window-content" id="content-${appId}"></div>
            <div class="resize-handle" onpointerdown="startResize(event, '${appId}')"></div>
        `;

        container.appendChild(win);
        openWindows[appId] = { el: win, appData, appDef, isMinimized: false };
        win.onpointerdown = () => focusWindow(appId);
        
        // Ensure new window is focused
        focusWindow(appId);
        
        renderApp(appId, appData);
    } catch (e) { console.error("OS: openApp failure", e); }
}

function activeWindowId() {
    for (const id of Object.keys(openWindows)) {
        const w = openWindows[id];
        if (!w.isMinimized && w.el.classList.contains('active')) return id;
    }
    return null;
}

// The top-most window that is still showing (used when the focused one is
// minimised or closed, so focus hands over instead of vanishing).
function topWindowId(excludeId) {
    let best = null, bestZ = -1;
    for (const id of Object.keys(openWindows)) {
        const w = openWindows[id];
        if (id === excludeId || w.isMinimized) continue;
        const z = parseInt(w.el.style.zIndex, 10) || 0;
        if (z > bestZ) { bestZ = z; best = id; }
    }
    return best;
}

// Keep the ACTIVE / STANDBY title badges, the [ACTIVE] dock chip and the lit
// rail rows in step with whichever window holds focus.
function refreshWindowStates() {
    const focused = activeWindowId();
    Object.entries(openWindows).forEach(([id, w]) => {
        const badge = w.el.querySelector('.win-state');
        if (badge) {
            const isActive = id === focused;
            badge.textContent = isActive ? 'ACTIVE' : 'STANDBY';
            badge.classList.toggle('active', isActive);
            badge.classList.toggle('standby', !isActive);
        }
    });
    const chip = document.getElementById('active-chip');
    if (chip) {
        const win = focused ? openWindows[focused] : null;
        const def = win && win.appDef;
        if (def) {
            chip.classList.remove('empty');
            chip.innerHTML = `<span class="chip-tag">[ACTIVE]</span> <span class="chip-glyph">${def.icon}</span> <span class="chip-name">${def.name}</span>`;
        } else {
            chip.classList.add('empty');
            chip.innerHTML = '<span class="chip-tag">[ACTIVE]</span> <span class="chip-name">&mdash;</span>';
        }
    }
    markRunningApps();
}

function minimizeApp(appId) {
    const win = openWindows[appId];
    if (!win) return;
    const wasActive = win.el.classList.contains('active');
    win.isMinimized = true;
    win.el.classList.add('minimized');
    win.el.classList.remove('active');
    if (wasActive) {
        const next = topWindowId(appId);
        if (next) { focusWindow(next); return; }
    }
    updateTaskbar();
    refreshWindowStates();
}

function restoreApp(appId) {
    const win = openWindows[appId];
    if (!win) return;
    win.isMinimized = false;
    win.el.classList.remove('minimized');
    focusWindow(appId);
}

function toggleMaximize(appId) {
    const win = openWindows[appId];
    if (!win) return;
    
    if (win.el.classList.contains('maximized')) {
        // Restore
        win.el.classList.remove('maximized');
        win.el.style.width = win.oldWidth || '600px';
        win.el.style.height = win.oldHeight || '400px';
        win.el.style.top = win.oldTop || '40px';
        win.el.style.left = win.oldLeft || '60px';
    } else {
        // Maximize
        win.oldWidth = win.el.style.width;
        win.oldHeight = win.el.style.height;
        win.oldTop = win.el.style.top;
        win.oldLeft = win.el.style.left;
        
        win.el.classList.add('maximized');
        setWindowFill(win.el);
    }
    
    if (appId === 'map' && mapInstance) {
        setTimeout(() => mapInstance.invalidateSize(), 200);
    }
}

// Fill the whole work area (the windows container).
function setWindowFill(el) {
    el.style.width = '100%';
    el.style.height = '100%';
    el.style.top = '0px';
    el.style.left = '0px';
}

function closeApp(appId) {
    const win = openWindows[appId];
    if (!win) return;
    if (appId === 'map' && mapInstance) { mapInstance.remove(); mapInstance = null; mapMarkers = {}; mapHitMarkers = {}; }
    if (appId === 'tutorial') stopTutorialAudio();
    const wasActive = win.el.classList.contains('active');
    win.el.remove();
    delete openWindows[appId];
    if (wasActive) {
        const next = topWindowId();
        if (next) { focusWindow(next); return; }
    }
    updateTaskbar();
    refreshWindowStates();
}

// Tutorial pin: while the Tutorial window is open and not minimised it sits
// one layer above every app window so the current step stays readable while
// using the apps it points at. It is placed at zIndexCounter + 1 without
// consuming the counter, so the focused app still owns zIndexCounter and the
// ACTIVE/STANDBY badge, taskbar chip and minimise-on-reclick keep working.
function pinTutorialAbove() {
    const tw = openWindows['tutorial'];
    if (!tw || tw.isMinimized) return;
    const topZ = parseInt(tw.el.style.zIndex, 10) || 0;
    if (topZ <= zIndexCounter) tw.el.style.zIndex = String(zIndexCounter + 1);
    tw.el.classList.add('pinned');
}

function focusWindow(appId) {
    const win = openWindows[appId];
    if (!win) return;
    if (win.isMinimized) { restoreApp(appId); return; }
    
    // Remove active class from all, add to this one
    Object.values(openWindows).forEach(w => w.el.classList.remove('active'));
    win.el.classList.add('active');
    
    win.el.style.zIndex = ++zIndexCounter;
    if (appId === 'tutorial') win.el.classList.add('pinned');
    else pinTutorialAbove();
    refreshWindowStates();
    updateTaskbar();
}

let resizeState = null;

// Pointer Events so dragging/resizing works with mouse, pen and touch alike.
function startResize(e, appId) {
    if (e.button !== undefined && e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const win = openWindows[appId].el;
    resizeState = {
        appId,
        win,
        startX: e.clientX,
        startY: e.clientY,
        startWidth: parseInt(win.style.width, 10) || win.offsetWidth,
        startHeight: parseInt(win.style.height, 10) || win.offsetHeight,
    };
    try {
        if (e.currentTarget && e.currentTarget.setPointerCapture) e.currentTarget.setPointerCapture(e.pointerId);
    } catch (err) { /* capture is best-effort */ }
}

// Phase 24: Global Logic Export
window.openApp = openApp;
window.toggleMaximize = toggleMaximize;
window.minimizeApp = minimizeApp;
window.restoreApp = restoreApp;
window.closeApp = closeApp;
window.startDrag = startDrag;
window.startResize = startResize;
window.winAction = winAction;

async function updateTaskbar() {
    const container = document.getElementById('taskbar-buttons');
    if (!container) return;
    try {
        const allApps = await eel.list_apps()();
        container.innerHTML = Object.keys(openWindows).map(appId => {
            const appDef = allApps.find(a => a.app_id === appId);
            const win = openWindows[appId];
            const isTop = !win.isMinimized && parseInt(win.el.style.zIndex) === zIndexCounter;
            return `<button class="taskbar-btn ${isTop ? 'active' : ''} ${win.isMinimized ? 'minimized' : ''}"
                onclick="winAction('${appId}')"><span class="tb-glyph">${appDef ? appDef.icon : '?'}</span>${appDef ? appDef.name : appId}</button>`;
        }).join('');
        refreshWindowStates();
    } catch (e) { console.error("OS: updateTaskbar failure", e); }
}

function winAction(appId) {
    const win = openWindows[appId];
    if (!win) return;
    if (win.isMinimized) restoreApp(appId);
    else if (parseInt(win.el.style.zIndex) === zIndexCounter) minimizeApp(appId);
    else focusWindow(appId);
}

function startDrag(e, win) {
    if (e.target.closest('.win-btn') || win.classList.contains('maximized')) return;
    if (e.button !== undefined && e.button !== 0) return;
    e.preventDefault();
    dragTarget = win;
    dragOffX = e.clientX - win.offsetLeft;
    dragOffY = e.clientY - win.offsetTop;
    try {
        if (e.currentTarget && e.currentTarget.setPointerCapture) e.currentTarget.setPointerCapture(e.pointerId);
    } catch (err) { /* capture is best-effort */ }
    win.style.zIndex = ++zIndexCounter;
    if (win.id !== 'window-tutorial') pinTutorialAbove();
    updateTaskbar();
}

document.addEventListener('pointermove', e => {
    if (dragTarget) {
        dragTarget.style.left = (e.clientX - dragOffX) + 'px';
        dragTarget.style.top = (e.clientY - dragOffY) + 'px';
    } else if (resizeState) {
        const s = resizeState;
        s.win.style.width = Math.max(300, s.startWidth + (e.clientX - s.startX)) + 'px';
        s.win.style.height = Math.max(200, s.startHeight + (e.clientY - s.startY)) + 'px';
        // Special case for map
        if (s.appId === 'map' && mapInstance) {
            mapInstance.invalidateSize();
        }
    }
});

function endPointerInteraction() {
    if (dragTarget) {
        // Snap to the edges of the work area and keep the title bar reachable
        const el = dragTarget, snapDist = 24;
        const area = el.parentElement.getBoundingClientRect(), rect = el.getBoundingClientRect();
        let left = rect.left - area.left, top = rect.top - area.top;
        if (left < snapDist) left = 0;
        if (top < snapDist) top = 0;
        if (area.width - (left + rect.width) < snapDist) left = area.width - rect.width;
        if (area.height - (top + rect.height) < snapDist) top = area.height - rect.height;
        left = Math.min(Math.max(left, 60 - rect.width), area.width - 60);
        top = Math.min(Math.max(top, 0), area.height - 26);
        el.style.left = left + 'px';
        el.style.top = top + 'px';
        dragTarget = null;
    }
    resizeState = null;
}

document.addEventListener('pointerup', endPointerInteraction);
document.addEventListener('pointercancel', endPointerInteraction);

function showDesktopMenu(e) {
    if (e.target.id !== 'desktop' && e.target.id !== 'windows-container') return;
    e.preventDefault();
    const menu = document.getElementById('desktop-menu');
    if (!menu) return;
    menu.classList.remove('hidden');
    // Keep the menu on screen near the right and bottom edges
    const mw = menu.offsetWidth, mh = menu.offsetHeight;
    menu.style.left = Math.min(e.clientX, window.innerWidth - mw - 4) + 'px';
    menu.style.top = Math.min(e.clientY, window.innerHeight - mh - 4) + 'px';
}

function closeDesktopMenu() { const menu = document.getElementById('desktop-menu'); if (menu) menu.classList.add('hidden'); }
function closeAllWindows() { Object.keys(openWindows).forEach(appId => closeApp(appId)); closeDesktopMenu(); }
function resetWorkspace() { closeAllWindows(); openApp('map'); openApp('tasks'); }
document.addEventListener('mousedown', (e) => { const dmenu = document.getElementById('desktop-menu'); if (dmenu && !dmenu.contains(e.target)) closeDesktopMenu(); });

async function refreshApp(appId) {
    if (!openWindows[appId]) return;
    try {
        const appData = await eel.open_app(appId)();
        if (appData && !appData.error) {
            openWindows[appId].appData = appData;
            renderApp(appId, appData);
        }
    } catch (e) { console.error(`OS: refreshApp(${appId}) failure`, e); }
}

function interactWithIP(ip) {
    if (!ip) return;
    if (gameState && ip === gameState.player.localhost_ip) return showNotification("Localhost connection ignored.", "info");
    showNotification(`Node Identified: ${ip}`, "info");
    if (openWindows['map']) {
        focusWindow('map');
        if (typeof focusMapNode === 'function') focusMapNode(ip);
    }
}

function renderApp(appId, data) {
    const container = document.getElementById(`content-${appId}`); if (!container) return;
    switch (appId) {
        case 'map': renderMap(container, data); break;
        case 'remote': renderRemote(container, data); break;
        case 'tasks': renderTasks(container, data); break;
        case 'missions': renderMissions(container, data); break;
        case 'finance': renderFinance(container, data); break;
        case 'messages': renderMessages(container, data); break;
        case 'hardware': renderHardware(container, data); break;
        case 'store': renderStore(container, data); break;
        case 'news': renderNews(container, data); break;
        case 'rankings': renderRankings(container, data); break;
        case 'logistics': renderLogistics(container, data); break;
        case 'company': renderCompany(container, data); break;
        case 'terminal': renderTerminal(container, data); break;
        case 'memory_banks': renderMemoryBanks(container, data); break;
        case 'tutorial': renderTutorial(container, data); break;
    }
}

function renderFileServerScreen(el, s) {
    const files = s.files || [];
    el.innerHTML = `<div style="padding:15px; overflow-y:auto; height:100%;"><div style="color:var(--cyan); font-weight:bold; margin-bottom:10px;">FILE SERVER</div>${files.map(f => `<div style="border:1px solid #222; padding:8px; margin-bottom:4px; display:flex; justify-content:space-between; align-items:center;"><div><span style="color:#fff;">${f.name}</span> <span style="color:var(--text-dim); font-size:9px;">(${f.size}GQ)</span></div><div style="display:flex; gap:4px;"><button class="menu-btn" style="font-size:9px;" onclick="serverCopyFile('${f.name}')">COPY</button><button class="menu-btn" style="font-size:9px; background:#300; color:#a55;" onclick="serverDeleteFile('${f.name}')">DEL</button></div></div>`).join('') || '<div style="color:#333; text-align:center;">No files</div>'}</div>`;
}

function renderLinksScreen(el, s) {
    const links = s.links || [];
    el.innerHTML = `<div style="padding:15px;"><div style="color:var(--cyan); font-weight:bold; margin-bottom:10px;">LINKS</div>${links.map(l => `<div style="color:var(--cyan); cursor:pointer; margin-bottom:4px; font-size:11px;" onclick="interactWithIP('${l.ip || l}')">${l.name || l.ip || l}</div>`).join('') || '<div style="color:#333; text-align:center;">Empty</div>'}</div>`;
}

function renderPasswordScreen(el, s) {
    el.innerHTML = `<div style="padding:40px; text-align:center;"><div style="color:var(--red); font-weight:bold;">PASSWORD REQUIRED</div><div style="color:var(--text-dim); font-size:9px; margin:10px 0;">${s.hint || ''}</div><input id="remote-password-input" type="password" onkeydown="if(event.key==='Enter')submitRemotePassword()" style="background:#000; border:1px solid var(--b-blue); color:#fff; padding:6px; font-family:monospace;" /> <button class="menu-btn" onclick="submitRemotePassword()">LOG IN</button> <button class="menu-btn" onclick="runPasswordBreaker()">RUN PASSWORD BREAKER</button></div>`;
}

// --- Server actions used by the screens the backend renders -------------
async function submitRemotePassword() {
    const input = document.getElementById('remote-password-input');
    if (!input || !currentRemoteIp) return;
    const res = await eel.submit_password(currentRemoteIp, input.value)();
    if (res.success) { showNotification("Access granted", "info"); refreshRemote(); }
    else { showNotification(res.error || "Access denied", "critical"); input.value = ''; input.focus(); }
}
async function runServerTool(toolName, targetType, targetId, label) {
    if (!currentRemoteIp) return;
    const res = await eel.execute_hack(currentRemoteIp, toolName, targetType, String(targetId))();
    if (res.success) showNotification(`${label}...`, "info");
    else showNotification(res.msg || res.error || "Failed", "critical");
    refreshRemote();
}
function runPasswordBreaker() { return runServerTool('Password Breaker', 'password', 'admin', 'Password Breaker running'); }
function serverCopyFile(name) { return runServerTool('File Copier', 'file', name, `Copying ${name}`); }
function serverDeleteFile(name) { return runServerTool('File Deleter', 'file', name, `Deleting ${name}`); }
function deleteRemoteLog(idx) { return runServerTool('Log Deleter', 'log', idx, 'Deleting log entry'); }

function renderConsoleScreen(el, s) {
    el.innerHTML = `<div style="padding:15px; background:#000; height:100%; font-family:monospace; color:var(--green);">${s.cwd || '~'}</div>`;
}

function renderTasks(el, data) {
    const tasks = data.tasks || [];
    el.innerHTML = `<div style="padding:15px; height:100%; display:flex; flex-direction:column; background:rgba(0,10,20,0.6);">
            <div style="color:var(--cyan); font-weight:bold; margin-bottom:15px;">CPU TASK SCHEDULER</div><div style="flex:1; overflow-y:auto; display:flex; flex-direction:column; gap:8px;">
                ${tasks.map(t => `<div style="border:1px solid #222; padding:10px; background:rgba(0,0,0,0.5); position:relative;">
                        <div style="display:flex; justify-content:space-between; margin-bottom:5px;"><div style="color:#fff; font-weight:bold; font-size:11px;">${t.tool || t.name}</div><div style="color:var(--orange); font-family:monospace; font-size:11px;">${(t.progress*100).toFixed(0)}%</div></div>
                        <div style="background:#111; height:2px; width:100%;"><div style="width:${t.progress*100}%; height:100%; background:var(--orange);"></div></div>
                        <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px;"><span style="color:var(--text-dim); font-size:8px;">TARGET: ${t.target || 'N/A'}</span><button class="menu-btn" style="font-size:7px; background:#300; border-color:#500; color:#a55;" onclick="stopTask(${t.id})">TERMINATE</button></div></div>`).join('') || '<div style="color:#333; text-align:center; padding-top:40px;">CPU IDLE</div>'}
            </div></div>`;
}

function renderMemoryBanks(el, data) {
    const files = data.files || [];
    el.innerHTML = `<div style="padding:15px; height:100%; display:flex; flex-direction:column; background:rgba(0,5,10,0.8);"><div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; display:flex; justify-content:space-between; align-items:center;"><span>VFS MEMORY BANKS</span><span style="font-size:9px; color:var(--text-dim);">${files.length} FILES</span></div><div style="flex:1; overflow-y:auto;"><div style="display:grid; grid-template-columns: repeat(auto-fill, minmax(85px, 1fr)); gap:20px; padding:10px;">${files.map(f => `<div class="vfs-icon" style="display:flex; flex-direction:column; align-items:center; gap:8px; cursor:pointer;" onclick="toggleTool('${f.id}')" oncontextmenu="event.preventDefault(); deleteVFSFile('${f.name}')"><div style="width:44px; height:44px; background:${f.loaded ? 'var(--cyan)' : '#111'}; border:1px solid ${f.loaded ? '#fff' : 'var(--p-blue)'}; display:flex; align-items:center; justify-content:center; font-size:18px; font-weight:bold; color:${f.loaded ? '#000' : '#888'}; box-shadow:${f.loaded ? '0 0 15px var(--cyan)' : 'none'};">${f.name.endsWith('.exe') ? 'EXE' : 'DAT'}</div><div style="font-size:9px; font-weight:500; color:${f.loaded ? '#fff' : '#bbb'}; text-align:center; word-break:break-all; max-width:85px; line-height:1.2;">${f.name}<br><span style="font-size:7px; opacity:0.7;">VERSION ${f.version}</span></div></div>`).join('')}</div></div><div style="border-top:1px solid #111; padding-top:10px; margin-top:10px; font-size:8px; color:var(--text-dim);">LEFT CLICK: LOAD/UNLOAD | RIGHT CLICK: DELETE</div></div>`;
}

async function toggleTool(id) { try { const res = await eel.toggle_tool(id)(); if (res.success) refreshApp('memory_banks'); } catch (e) {} }
async function deleteVFSFile(name) { if (!confirm(`Delete ${name}?`)) return; try { const res = await eel.delete_vfs_file(name)(); if (res.success) { showNotification(`Deleted ${name}`, "info"); refreshApp('memory_banks'); } else showNotification(res.error || "Failed", "critical"); } catch (e) {} }

function renderMap(el, data) {
    if (mapInstance) { mapInstance.remove(); mapInstance = null; mapMarkers = {}; mapHitMarkers = {}; }
    el.innerHTML = `<div style="display:grid; grid-template-columns: 1fr 200px; height:100%;"><div id="map-app-container" style="width:100%;height:100%;"></div><div style="background:rgba(0,10,20,0.9); border-left:1px solid #111; padding:10px; display:flex; flex-direction:column;"><div style="color:var(--cyan); font-weight:bold; font-size:9px; margin-bottom:10px;">NETWORK SEARCH</div><input id="map-search" type="text" placeholder="IP/Name..." style="width:100%; background:#000; border:1px solid #222; color:#fff; padding:4px; font-size:10px; outline:none;" oninput="searchMap(this.value)" /><div id="map-node-list" style="flex:1; overflow-y:auto; font-size:9px; margin-top:10px;"></div><div style="border-top:1px solid #111; padding-top:10px; margin-top:10px;"><div style="color:var(--yellow); font-size:9px; margin-bottom:5px;">SELECTED NODE</div><div id="map-selected-info" style="color:var(--text-dim); font-size:9px; margin-bottom:8px;">None</div><button id="map-connect-btn" class="menu-btn" style="width:100%; margin-bottom:5px; display:none;" onclick="mapConnectSelected()">CONNECT</button><button id="map-clear-chain-btn" class="menu-btn" style="width:100%; background:#300; color:#a55; display:none;" onclick="mapClearChain()">CLEAR CHAIN</button></div></div></div>`;
    setTimeout(() => initMapApp(data || {nodes: []}), 100);
}

function searchMap(query) { const list = document.getElementById('map-node-list'); if (!list || !lastMapNodes) return; const q = query.toLowerCase(); const filtered = lastMapNodes.filter(n => n.name.toLowerCase().includes(q) || n.ip.includes(q)); list.innerHTML = filtered.map(n => `<div class="user-name" style="padding:4px; border-bottom:1px solid #111; cursor:pointer;" onclick="focusMapNode('${n.ip}')">${n.name}<br><span style="color:var(--text-dim);">${n.ip}</span></div>`).join(''); }
function focusMapNode(ip) { const m = mapMarkers[ip]; if (m && mapInstance) { mapInstance.setView(m.getLatLng(), 4); m.openTooltip(); } }
async function mapConnectSelected() {
    if (!mapSelectedNode) return;
    currentRemoteIp = mapSelectedNode;
    const res = await eel.attempt_connect(mapSelectedNode)();
    if (res.success) {
        showNotification("Connected", "info");
        playCue('connect', 'connect');
        await openApp('remote');
        // openApp only focuses an already-open Remote; re-render it for the new server.
        refreshRemote();
    } else showNotification("Failed", "critical");
}
async function mapClearChain() { currentBounceChain = []; await eel.toggle_bounce('__clear__')(); updateMapVisuals(); }

function updateMapVisuals() {
    lastMapNodes.forEach(n => {
        const m = mapMarkers[n.ip]; if (!m) return;
        const inChain = currentBounceChain.includes(n.ip);
        const isSelected = mapSelectedNode === n.ip;
        m.setStyle({ color: isSelected ? '#fff' : (inChain ? '#ffaa00' : (n.type===1 ? '#56c8e6' : '#2f7f8f')), fillColor: isSelected ? '#fff' : (inChain ? '#ffaa00' : (n.type===1 ? '#56c8e6' : '#2f7f8f')), radius: n.type===1 ? 7 : (isSelected ? 6 : 5), weight: isSelected ? 2 : 1 });
    });
    drawBounceLines(lastMapNodes);
    const info = document.getElementById('map-selected-info'), connBtn = document.getElementById('map-connect-btn'), clearBtn = document.getElementById('map-clear-chain-btn');
    if (info) info.textContent = mapSelectedNode ? mapSelectedNode : 'None';
    if (connBtn) connBtn.style.display = mapSelectedNode ? 'block' : 'none';
    if (clearBtn) clearBtn.style.display = currentBounceChain.length > 0 ? 'block' : 'none';
}

async function initMapApp(data) {
    try { currentBounceChain = await eel.get_bounce_chain()(); } catch(e) { currentBounceChain = []; }
    lastMapNodes = data.nodes || []; mapSelectedNode = null;
    
    // Task 1 Fix: Populate the side list immediately
    searchMap('');

    try {
        const container = document.getElementById('map-app-container'); if (!container) return;
        mapInstance = L.map('map-app-container', { center:[30,0], zoom:2, attributionControl:true, maxBounds: [[-85, -280], [85, 280]], maxBoundsViscosity: 1.0 });
        
        // Phase 24: Resilient Geometry
        const resizeObserver = new ResizeObserver(() => {
            if (mapInstance) mapInstance.invalidateSize();
        });
        resizeObserver.observe(container);

        // Esri Dark Gray Canvas: keyless dark basemap. The old CARTO dark_all URL
        // now answers 200 with an "API KEY REQUIRED" placeholder tile.
        const mapAttribution = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors';
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
            noWrap: true, // RESTORE SINGULARITY: No horizontal world repeats
            bounds: [[-85, -180], [85, 180]],
            attribution: mapAttribution,
            maxZoom: 16
        }).addTo(mapInstance);
        L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}', {
            noWrap: true,
            bounds: [[-85, -180], [85, 180]],
            attribution: mapAttribution,
            maxZoom: 16
        }).addTo(mapInstance);
        
        lastMapNodes.forEach(n => {
            if (!n.x || !n.y) return;
            const inChain = currentBounceChain.includes(n.ip);
            const color = inChain ? '#ffaa00' : (n.type===1?'#56c8e6':'#2f7f8f');
            const marker = L.circleMarker([n.y, n.x], { radius:n.type===1?7:5, color:color, fillColor:color, fillOpacity:0.8 }).addTo(mapInstance);
            marker.bindTooltip(n.name.toUpperCase()+"<br>"+n.ip, { className:'hacker-tooltip', direction:'top' });
            // Invisible, larger hit target so the small dot is easy to click:
            // single click toggles a bounce hop, double-click connects.
            const hit = L.circleMarker([n.y, n.x], { radius: 13, stroke: false, fillColor: '#fff', fillOpacity: 0 }).addTo(mapInstance);
            const onSingleClick = async () => { mapSelectedNode = n.ip; currentBounceChain = await eel.toggle_bounce(n.ip)(); updateMapVisuals(); };
            const onDoubleClick = async (e) => {
                L.DomEvent.stopPropagation(e);
                currentRemoteIp = n.ip;
                const res = await eel.attempt_connect(n.ip)();
                if (res.success) {
                    showNotification("Connected to " + n.ip, "info");
                    playCue('connect', 'connect');
                    await openApp('remote');
                    // openApp only focuses an already-open Remote; re-render it for the new server.
                    refreshRemote();
                } else showNotification("Failed", "critical");
            };
            [marker, hit].forEach(m => { m.on('click', onSingleClick); m.on('dblclick', onDoubleClick); });
            mapMarkers[n.ip] = marker;
            mapHitMarkers[n.ip] = hit;
        });
        drawBounceLines(lastMapNodes); updateMapVisuals();
    } catch(e) { console.error("OS: initMapApp failed:", e); }
}

function drawBounceLines(nodes) { if (bouncePolyline) mapInstance.removeLayer(bouncePolyline); if (currentBounceChain.length < 2) return; const latlngs = currentBounceChain.map(ip => { const n = nodes.find(node => node.ip === ip); return n ? [n.y, n.x] : null; }).filter(ll => ll !== null); bouncePolyline = L.polyline(latlngs, { color:'#ffaa00', weight:1, dashArray:'4, 6', opacity:0.6 }).addTo(mapInstance); }

function renderRemote(el, data) {
    const chainStr = currentBounceChain.length > 0 ? currentBounceChain.join(' > ') : 'Direct';
    el.innerHTML = `<div style="display:grid; grid-template-columns: 220px 1fr; height:100%; font-size:10px; background:#000; overflow:hidden;"><div style="padding:12px; border-right:1px solid #111; display:flex; flex-direction:column; background:rgba(0,10,20,0.4);"><div style="margin-bottom:15px;"><div style="color:var(--cyan); font-weight:bold; font-size:9px; margin-bottom:5px;">TARGET NODE</div><input id="remote-ip-input" type="text" placeholder="0.0.0.0" value="${currentRemoteIp || ''}" style="width:100%; background:#000; border:1px solid #222; color:#fff; padding:6px; font-family:monospace; outline:none;" /><div style="display:grid; grid-template-columns: 1fr 1fr; gap:4px; margin-top:6px;"><button class="menu-btn" onclick="remoteConnect()">CONNECT</button><button class="menu-btn" onclick="remoteDisconnect()" style="background:#300; color:#a55;">DROP</button></div></div><div style="margin-bottom:15px; border-top:1px solid #111; padding-top:10px;"><div style="color:var(--yellow); font-size:9px; margin-bottom:8px; font-weight:bold;">SECURITY STACK</div><div id="stack-container" style="display:flex; flex-direction:column; gap:6px;">${['proxy','firewall','monitor','encrypter'].map(s => `<div><div style="display:flex; justify-content:space-between; margin-bottom:2px; font-size:8px;"><span style="text-transform:uppercase;">${s}</span><span id="txt-${s}" style="color:var(--text-dim);">INACTIVE</span></div><div style="background:#050505; height:3px; border:1px solid #111;"><div id="bar-${s}" style="width:0%; height:100%; background:var(--cyan);"></div></div></div>`).join('')}</div></div><div id="remote-route" style="font-size:8px; color:var(--text-dim); margin-top:auto;">ROUTE: ${chainStr}</div></div><div style="display:flex; flex-direction:column; background:#020408;"><div id="remote-header" style="padding:10px 15px; border-bottom:1px solid #111; display:flex; justify-content:space-between; align-items:center; background:#050505;"><div><div id="srv-name" style="color:var(--cyan); font-weight:bold; font-size:12px;">NOT CONNECTED</div><div id="srv-ip" style="color:var(--text-dim); font-size:9px;">0.0.0.0</div></div><div id="trace-indicator-remote" class="hidden" style="text-align:right; min-width:120px;"><div style="color:var(--red); font-weight:bold; font-size:8px; margin-bottom:2px;">TRACE DETECTED</div><div style="background:#200; height:4px; width:100%;"><div id="trace-fill-remote" style="width:0%; height:100%; background:var(--red);"></div></div></div></div><div id="remote-content" style="flex:1; overflow:auto;"></div></div></div>`;
    if (currentRemoteIp) refreshRemote();
}

async function remoteConnect() { const ip = document.getElementById('remote-ip-input').value; if(!ip) return; const res = await eel.attempt_connect(ip)(); if (res.success) { currentRemoteIp = ip; playCue('connect', 'connect'); refreshRemote(); } else showNotification("Failed: " + res.error, "critical"); }
async function remoteDisconnect() { await eel.disconnect()(); currentRemoteIp = null; playCue('disconnect', 'disconnect'); refreshApp('remote'); }

async function refreshRemote() {
    if (!currentRemoteIp) return;
    try {
        const data = await eel.get_remote_state(currentRemoteIp)(); const content = document.getElementById('remote-content'); if (!content) return;
        if (data && data.password_unlocked) { showNotification("Password cracked — you're in", "info"); playCue('cracked', 'crack'); }
        document.getElementById('srv-name').textContent = data.server.name; document.getElementById('srv-ip').textContent = data.server.ip;
        const sec = data.server.security; ['proxy','firewall','monitor','encrypter'].forEach(s => updateSecurityStackBar(s, sec[s]));
        const trace = document.getElementById('trace-indicator-remote'); if (trace) { if (data.trace_active) { trace.classList.remove('hidden'); document.getElementById('trace-fill-remote').style.width = data.trace_progress + '%'; } else trace.classList.add('hidden'); }
        const s = data.current_screen; if (s) {
            // innerHTML does not run <script> tags, so keep screen data here for viewRecord/modifyLogPrompt.
            if (s.recordbank) window._recordData = s.recordbank;
            if (s.logs) window._logData = s.logs;
            // Only redraw when the screen changed, so typing in a field isn't wiped by task updates.
            if (s.html) { if (content._lastHtml !== s.html) { content.innerHTML = s.html; content._lastHtml = s.html; } } else switch(s.type) { case 'menu': renderMenuScreen(content, s); break; case 'file_server': renderFileServerScreen(content, s); break; case 'logs': renderLogScreen(content, s); break; case 'bbs': renderBBSScreen(content, s); break; case 'links': renderLinksScreen(content, s); break; case 'academic': renderRecordScreen(content, s, "ACADEMIC", "cyan"); break; case 'criminal': renderRecordScreen(content, s, "CRIMINAL", "red"); break; case 'social_security': renderRecordScreen(content, s, "SOCSEC", "green"); break; case 'medical': renderRecordScreen(content, s, "MEDICAL", "orange"); break; case 'password': renderPasswordScreen(content, s); break; case 'console': renderConsoleScreen(content, s); break; } }
    } catch (e) { console.error("OS: refreshRemote failure", e); }
}

function updateSecurityStackBar(id, data) { 
    const bar = document.getElementById(`bar-${id}`), txt = document.getElementById(`txt-${id}`); 
    if (!bar || !txt) return; 
    if (data.active) { 
        txt.textContent = "LVL " + data.level; 
        txt.style.color = "var(--green)"; 
        bar.style.width = "100%"; 
        bar.style.background = "var(--cyan)";
    } else if (data.bypassed) {
        txt.textContent = "BYPASSED";
        txt.style.color = "var(--orange)";
        bar.style.width = "100%";
        bar.style.background = "var(--orange)";
    } else { 
        txt.textContent = "INACTIVE"; 
        txt.style.color = "#444"; 
        bar.style.width = "0%"; 
    } 
}
function renderMenuScreen(el, s) { 
    el.innerHTML = `
        <div style="padding:40px 20px; display:flex; flex-direction:column; align-items:center;">
            <div style="width:100%; max-width:600px; display:flex; flex-direction:column; gap:8px;">
                ${s.options.map(o => `<button class="menu-btn" style="text-align:left; padding:10px 15px; font-size:11px; letter-spacing:1px;" onclick="remoteNavigate(${o.screen_type})">${o.name.toUpperCase()}</button>`).join('')}
            </div>
        </div>`; 
}
async function remoteNavigate(type) { await eel.navigate_screen(currentRemoteIp, type)(); refreshRemote(); }
function renderLogScreen(el, s) { 
    el.innerHTML = `
        <div style="padding:20px; display:flex; flex-direction:column; align-items:center;">
            <div style="width:100%; max-width:800px;">
                <div style="color:var(--yellow); font-weight:bold; margin-bottom:15px; font-size:10px; letter-spacing:1px; border-bottom:1px solid #111; padding-bottom:5px; display:flex; justify-content:space-between;">
                    <span>ACCESS LOGS</span>
                    <span style="font-size:8px; color:var(--text-dim);">${s.logs.length} ENTRIES</span>
                </div>
                ${s.logs.map((log_entry, i) => `
                    <div style="display:flex; justify-content:space-between; align-items:center; font-family:monospace; font-size:9px; border-bottom:1px solid #111; padding:8px 0; background:rgba(0,0,0,0.2);">
                        <div style="flex:1; display:grid; grid-template-columns: 120px 1fr 120px; gap:10px;">
                            <span style="color:var(--text-dim);">${log_entry.time}</span>
                            <span style="color:var(--red); font-weight:bold;">${log_entry.subject}</span>
                            <span style="color:var(--cyan); cursor:pointer; text-align:right;" onclick="interactWithIP('${log_entry.from}')">${log_entry.from}</span>
                        </div>
                        <div style="margin-left:15px; display:flex; gap:5px;">
                            <button class="menu-btn" style="font-size:7px; padding:2px 4px;" onclick="modifyLogPrompt(${log_entry.index ?? i})">MOD</button>
                            <button class="menu-btn" style="font-size:7px; padding:2px 4px; background:#300; border-color:#500;" onclick="recoverLog(${i})">REC</button>
                        </div>
                    </div>`).join('') || '<div style="color:var(--text-dim); text-align:center; padding:20px;">No entries found.</div>'}
            </div>
        </div>`; 
}

async function modifyLogPrompt(idx) {
    const entry = (window._logData || []).find(l => l.index === idx);
    const newIp = prompt("New Source IP:", entry ? entry.from : "");
    if (newIp) {
        try {
            const res = await eel.modify_log(currentRemoteIp, idx, newIp)();
            if (res.success) { showNotification("Log entry altered", "info"); refreshRemote(); }
            else showNotification("Failed to alter log", "critical");
        } catch(e) {}
    }
}

async function recoverLog(idx) {
    try {
        const res = await eel.recover_log(currentRemoteIp, idx)();
        if (res.success) { showNotification("Log entry recovered", "info"); refreshRemote(); }
        else showNotification("Recovery failed", "critical");
    } catch(e) {}
}
function renderRecordScreen(el, s, title, theme) { 
    // Specialized Record Database UI (Phase 27)
    const records = s.recordbank || []; 
    window._recordData = records; // Store for JS access
    
    el.innerHTML = `
        <div style="padding:15px; display:grid; grid-template-columns: 240px 1fr; gap:15px; height:100%; background:rgba(0,0,0,0.4);">
            <div style="border-right:1px solid #222; overflow-y:auto; background:rgba(0,0,0,0.2); padding-right:10px;">
                <div style="color:var(--${theme}); font-weight:bold; margin-bottom:10px; font-size:10px; letter-spacing:1px; display:flex; justify-content:space-between;">
                    <span>${title} DATABASE</span>
                    <span style="font-size:8px; color:#444;">${records.length} ENTRIES</span>
                </div>
                ${records.map((r, i) => `
                    <div class="record-item" style="padding:8px 10px; border-bottom:1px solid #111; cursor:pointer; font-size:11px; display:flex; align-items:center; gap:8px;" onclick="viewRecord(${i}, '${theme}')">
                        <div style="width:4px; height:4px; border-radius:50%; background:var(--${theme});"></div>
                        <span style="color:#ccc;">${r.name.toUpperCase()}</span>
                    </div>`).join('')}
            </div>
            <div id="record-detail" style="padding:20px; color:var(--text-dim); display:flex; flex-direction:column; align-items:center; justify-content:center;">
                <div style="border:1px solid #222; padding:30px; background:rgba(0,0,0,0.3); text-align:center;">
                    <div style="color:#333; letter-spacing:3px; font-size:12px; font-weight:bold; margin-bottom:10px;">SECURE ACCESS REQUIRED</div>
                    <div style="color:#111; font-size:9px;">SELECT DATASET FOR DECRYPTION AND ANALYSIS</div>
                </div>
            </div>
        </div>`; 
}

function viewRecord(idx, theme) {
    const records = window._recordData || [], r = records[idx], detail = document.getElementById('record-detail'); 
    if (!r || !detail) return;
    
    // UI Elevate: Professional Dossier View
    detail.style.justifyContent = "flex-start";
    detail.style.alignItems = "stretch";
    
    const fields = r.fields || {};
    detail.innerHTML = `
        <div style="display:flex; gap:20px; border-bottom:1px solid #222; padding-bottom:20px; margin-bottom:20px;">
            <div style="width:120px; height:140px; border:2px solid var(--${theme}); background:#000; overflow:hidden; box-shadow:0 0 15px rgba(0,0,0,0.5);">
                <img src="https://i.pravatar.cc/150?u=${r.name}" style="width:100%; height:100%; object-fit:cover; filter:grayscale(100%) contrast(120%);" />
            </div>
            <div style="flex:1;">
                <div style="color:var(--${theme}); font-size:18px; font-weight:bold; letter-spacing:1px;">${r.name.toUpperCase()}</div>
                <div style="color:var(--text-dim); font-size:9px; margin-top:5px; font-family:monospace;">RECORD_ID: ${btoa(r.name).substring(0,12)}</div>
                <div style="margin-top:15px; display:flex; gap:10px;">
                    <button class="menu-btn" style="font-size:9px; padding:4px 10px;" onclick="showNotification('Record Exported to local buffer', 'info')">EXPORT</button>
                    <button class="menu-btn" style="font-size:9px; padding:4px 10px; background:#300; border-color:#500;" onclick="showNotification('Deletion requires Admin credentials', 'critical')">DELETE</button>
                </div>
            </div>
        </div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:15px; overflow-y:auto; padding-right:5px;">
            ${Object.entries(fields).map(([k,v]) => `
                <div style="background:rgba(0,0,0,0.3); border:1px solid #111; padding:8px; border-left:2px solid #222;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                        <span style="color:var(--text-dim); font-size:8px; text-transform:uppercase;">${k.replace('_',' ')}</span>
                        <button class="menu-btn" style="font-size:7px; padding:1px 4px;" onclick="alterField('${r.name}', '${k}', '${theme}')">ALTER</button>
                    </div>
                    <div style="color:#fff; font-size:11px; font-family:monospace; word-break:break-all;">${v}</div>
                </div>`).join('')}
        </div>`;
}

function alterField(recordName, fieldName, theme) {
    const records = window._recordData || [], r = records.find(rec => rec.name === recordName); if (!r) return;
    const newVal = prompt(`New value for ${fieldName}:`, r.fields[fieldName] || ''); if (newVal !== null) { eel.alter_record(currentRemoteIp, recordName, fieldName, newVal)().then(res => { if (res.success) { showNotification("Updated", "info"); refreshRemote(); } else showNotification("Failed", "critical"); }); }
}

async function renderFinance(el, data) { 
    try {
        const html = await eel.get_finance_html()();
        el.innerHTML = html;
    } catch (e) {
        el.innerHTML = `<div style="color:var(--red); padding:20px; text-align:center;">RENDER ERROR: ${e.message}</div>`;
    }
}
async function renderHardware(el, data) {
    data = data || {};
    const gw = data;
    const heatPct = Math.min(100, ((gw.heat || 0) / (gw.max_heat || 90)) * 100).toFixed(1);
    const powerPct = gw.psu_capacity > 0 ? ((gw.power_draw / gw.psu_capacity) * 100).toFixed(1) : 0;
    const tasks = data.tasks || [], vfsMap = data.vfs_map || [];
    const ramUsed = (data.ram_used || 0), ramTotal = (data.ram_slots || 8);
    const ramPct = ((ramUsed / ramTotal) * 100).toFixed(1);
    const storageUsed = (data.storage_used || 0), storageTotal = (data.storage_capacity || 24);
    const storagePct = ((storageUsed / storageTotal) * 100).toFixed(1);
    
    // Thermal Color Logic
    let heatColor = "var(--green)";
    if (data.heat > 60) heatColor = "var(--orange)";
    if (data.heat > 80) heatColor = "var(--red)";

    el.innerHTML = `<div style="padding:15px; display:grid; grid-template-columns: 200px 1fr; gap:15px; height:100%; overflow-y:auto;"><div style="border-right:1px solid #111; padding-right:10px;"><div style="color:var(--cyan); font-weight:bold; margin-bottom:10px; display:flex; justify-content:space-between;"><span>${data.name || 'GATEWAY'}</span><span style="font-size:8px; color:#555;">v2.1</span></div>${data.is_melted ? '<div style="color:var(--red); font-weight:bold; text-align:center; padding:20px; border:1px solid var(--red); background:rgba(255,0,0,0.1);">CRITICAL HARDWARE FAILURE: MELTDOWN</div>' : `
        <div style="font-size:8px; color:var(--text-dim); margin-bottom:2px;">THERMALS: ${data.heat.toFixed(1)}°C / ${data.max_heat.toFixed(0)}°C</div><div style="background:#111; height:4px; margin-bottom:8px;"><div style="width:${heatPct}%; height:100%; background:${heatColor}; transition: width 0.3s, background 0.3s;"></div></div>
        <div style="font-size:8px; color:var(--text-dim); margin-bottom:2px;">POWER LOAD: ${data.power_draw.toFixed(1)}W / ${data.psu_capacity.toFixed(0)}W</div><div style="background:#111; height:4px; margin-bottom:8px;"><div style="width:${powerPct}%; height:100%; background:var(--green);"></div></div>
        <div style="font-size:8px; color:var(--text-dim); margin-bottom:2px;">ACTIVE RAM: ${ramUsed}/${ramTotal}GQ</div><div style="background:#111; height:4px; margin-bottom:8px;"><div style="width:${ramPct}%; height:100%; background:var(--cyan);"></div></div>
        <div style="font-size:8px; color:var(--text-dim); margin-bottom:2px;">VFS STORAGE: ${storageUsed}/${storageTotal}GQ</div><div style="background:#111; height:4px; margin-bottom:8px;"><div style="width:${storagePct}%; height:100%; background:var(--p-blue);"></div></div>
        
        <div style="color:var(--yellow); font-size:9px; font-weight:bold; margin-top:15px; margin-bottom:5px; border-bottom:1px solid #222;">SYSTEM MAINTENANCE</div>
        <button class="menu-btn" style="width:100%; font-size:9px; padding:4px; margin-bottom:5px;" onclick="defragVFS()">DEFRAGMENT VFS</button>
        <button class="menu-btn" style="width:100%; font-size:9px; padding:4px; color:var(--red); border-color:var(--red);" onclick="nukeGateway()">GATEWAY NUKE</button>

        <div style="font-size:9px; color:var(--yellow); margin-bottom:4px; margin-top:15px;">PHYSICAL VFS MAP</div><div style="display:grid; grid-template-columns: repeat(8,1fr); gap:1px; background:#050505; padding:2px; border:1px solid #111;">${vfsMap.map(o => `<div style="height:8px; background:${o ? 'var(--p-blue)' : '#111'}; opacity:${o?1:0.3};"></div>`).join('')}</div>`}</div>
        
        <div><div style="color:var(--yellow); font-weight:bold; margin-bottom:8px; display:flex; justify-content:space-between;"><span>PROCESSOR STACK</span><span style="font-size:8px; color:var(--text-dim);">BUS: ${(data.storage_overclock*100).toFixed(0)}MHz</span></div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:8px; margin-bottom:15px;">${data.cpus ? data.cpus.map(c => `
            <div style="border:1px solid #222; padding:6px; background:rgba(0,0,0,0.4); border-left:2px solid ${c.health < 50 ? 'var(--red)' : 'var(--cyan)'};">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                    <span style="color:#fff; font-size:8px; font-weight:bold;">CORE ${c.id}</span>
                    <span style="color:var(--text-dim); font-size:8px;">${c.health.toFixed(0)}% HP</span>
                </div>
                <div style="color:var(--cyan); font-size:12px; font-weight:bold; margin-bottom:5px;">${c.speed.toFixed(2)}GHz</div>
                <div style="display:flex; align-items:center; gap:5px;">
                    <input type="range" min="100" max="300" value="${(c.overclock || 1.0) * 100}" step="10" style="flex:1; height:2px;" onchange="setCPUOC(${c.id}, this.value)">
                    <span style="font-size:8px; color:var(--yellow); width:25px; text-align:right;">${(c.overclock*100).toFixed(0)}%</span>
                </div>
            </div>`).join('') : ''}</div>
        
        <div style="color:var(--yellow); font-weight:bold; margin-bottom:8px;">MEMORY OVERCLOCK</div>
        <div style="border:1px solid #222; padding:10px; background:rgba(86,200,230,0.05); margin-bottom:15px;">
            <div style="display:flex; align-items:center; gap:10px;">
                <input type="range" min="100" max="300" value="${(data.ram_overclock || 1.0) * 100}" step="10" style="flex:1;" onchange="setRAMOC(this.value)">
                <span style="color:var(--cyan); font-weight:bold; font-size:12px;">${(data.ram_overclock*100).toFixed(0)}MHz</span>
            </div>
            <div style="font-size:8px; color:var(--text-dim); margin-top:5px;">WARNING: High clocks increase thermal load and component degradation.</div>
        </div>

        <div style="color:var(--yellow); font-weight:bold; margin-bottom:8px;">ACTIVE PROCESSES</div>
        <div style="border:1px solid #222; background:rgba(0,0,0,0.2); min-height:100px;">
            ${(tasks.length > 0 ? tasks : [{tool: 'System Idle', progress: 0}]).map(t => `
            <div style="padding:6px; font-size:9px; border-bottom:1px solid #111; display:flex; justify-content:space-between; align-items:center;">
                <div style="display:flex; flex-direction:column;">
                    <span style="color:#fff; font-weight:bold;">${t.tool || t.tool_name || '?'}</span>
                    <span style="color:var(--text-dim); font-size:7px;">TARGET: ${t.target || t.target_ip || 'LOCAL'}</span>
                </div>
                <div style="text-align:right;">
                    <div style="color:var(--orange); font-weight:bold;">${((t.progress || 0) * 100).toFixed(0)}%</div>
                    <div style="background:#111; width:60px; height:2px; margin-top:2px;"><div style="width:${(t.progress*100)}%; height:100%; background:var(--orange);"></div></div>
                </div>
            </div>`).join('')}
        </div></div></div>`;
}

// Sliders are in percent (100 = stock); the engine takes a multiplier (1.0 = stock).
async function setCPUOC(id, val) { try { await eel.set_cpu_overclock(id, parseInt(val) / 100)(); refreshApp('hardware'); } catch(e) {} }
async function setRAMOC(val) { try { await eel.set_ram_overclock(parseInt(val) / 100)(); refreshApp('hardware'); } catch(e) {} }
async function nukeGateway() { if (!confirm("CRITICAL WARNING: This will permanently destroy all data and melt your gateway. Continue?")) return; if (!confirm("ARE YOU ABSOLUTELY SURE?")) return; try { await eel.gateway_nuke()(); } catch(e) {} }


function renderRankings(el, data) { const r = data.rankings || []; el.innerHTML = `<div style="padding:15px; height:100%; overflow-y:auto;"><div style="color:var(--cyan); font-weight:bold; margin-bottom:15px;">AGENT RANKINGS</div>${r.map((a, i) => `<div style="display:flex; justify-content:space-between; padding:6px; border-bottom:1px solid #111; ${a.is_player?'background:rgba(86,200,230,0.1);':''}"> <span style="color:${a.is_player?'var(--cyan)':'#888'}">${i+1}. ${a.name}</span><span style="color:var(--green);">${a.rating}</span></div>`).join('')}</div>`; }
function renderMessages(el, data) {
    const m = (data.messages || []).slice().reverse(); window._messageData = m;
    el.innerHTML = `<div style="padding:15px; height:100%; overflow-y:auto;">${m.map((msg, i) => `<div style="border:1px solid #222; padding:10px; margin-bottom:5px; cursor:pointer; ${msg.is_read ? 'opacity:0.6;' : ''}" onclick="openMessage(${i})"><div style="display:flex; justify-content:space-between; font-weight:bold;"><span>${msg.is_read ? '' : '\u25CF '}${msg.from}</span><span style="color:var(--text-dim);">Tick ${msg.created_at_tick}</span></div><div style="color:var(--yellow);">${msg.subject}</div><div id="msg-body-${i}" style="display:none; white-space:pre-wrap; color:#ccc; margin-top:8px; font-size:10px; border-top:1px solid #222; padding-top:8px;"></div></div>`).join('') || '<div style="color:var(--text-dim); text-align:center;">Inbox empty</div>'}</div>`;
}
async function openMessage(i) {
    const msg = (window._messageData || [])[i], body = document.getElementById(`msg-body-${i}`); if (!msg || !body) return;
    const open = body.style.display === 'none'; body.style.display = open ? 'block' : 'none'; body.textContent = msg.body || '';
    if (open && !msg.is_read) { msg.is_read = true; try { await eel.mark_message_read(msg.id)(); } catch (e) {} }
}
function renderLogistics(el, data) { const m = data.manifests || []; el.innerHTML = `<div style="padding:15px; height:100%; overflow-y:auto;"><div style="color:var(--yellow); font-weight:bold; margin-bottom:10px;">GLOBAL SHIPMENTS</div>${m.map(x => `<div style="border:1px solid #222; padding:10px; margin-bottom:8px; display:flex; justify-content:space-between; align-items:center; background:rgba(0,10,20,0.3);"><div><div style="color:#fff; font-weight:bold;">${x.cargo}</div><div style="color:var(--text-dim); font-size:9px;">${x.origin} -> ${x.destination}</div><div style="color:var(--cyan); font-size:8px; margin-top:4px;">Carrier: ${x.carrier} | Sec: ${x.security.toFixed(1)}</div></div><div style="text-align:right;"><div style="color:var(--orange); font-weight:bold;">${(x.progress*100).toFixed(1)}%</div><div style="color:var(--text-dim); font-size:8px;">${x.vehicle_type}</div>${x.vehicle_ip ? `<button class="menu-btn" style="font-size:7px; padding:1px 4px; margin-top:4px;" onclick="interactWithIP('${x.vehicle_ip}')">HACK VEHICLE</button>` : ''}</div></div>`).join('') || '<div style="color:var(--text-dim); text-align:center; padding-top:20px;">No shipments currently tracked.</div>'}</div>`; }
function renderTerminal(el, data) { const prompt = (data && data.prompt) || 'terminal'; el.innerHTML = `<div style="padding:15px; font-family:monospace; height:100%; display:flex; flex-direction:column;"><div id="terminal-output" style="flex:1; overflow-y:auto; color:#aaa;">Sovereign shell. Type help for commands.</div><div style="display:flex; margin-top:5px;"><span style="color:var(--green); margin-right:5px;">${prompt}</span><input id="terminal-input" style="flex:1; background:transparent; border:none; color:#fff; outline:none;" onkeydown="if(event.key==='Enter')execTerminalCmd()" autofocus /></div></div>`; }

function renderCompany(el, data) {
    if (!data.owned) { el.innerHTML = `<div style="padding:40px; text-align:center;"><div style="color:var(--yellow); font-weight:bold; font-size:14px; margin-bottom:15px;">CORPORATE REGISTRATION</div><input id="new-comp-name" placeholder="COMPANY NAME" style="background:#000; border:1px solid #0af; color:#fff; padding:8px; margin-bottom:15px; outline:none; text-align:center;" /><br><div style="display:grid; grid-template-columns: 1fr 1fr; gap:10px; max-width:300px; margin:0 auto;"><button class="menu-btn" onclick="foundCompany(3)">PMC</button><button class="menu-btn" onclick="foundCompany(2)">LOGISTICS</button></div><div style="color:var(--text-dim); font-size:9px; margin-top:15px;">Cost: 10,000c</div></div>`; return; }
    const squads = data.squads || [], vehicles = data.vehicles || [], manifests = data.manifests || [];
    el.innerHTML = `<div style="padding:15px; height:100%; display:flex; flex-direction:column; overflow-y:auto;"><div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:15px;"><div><div style="color:var(--cyan); font-weight:bold; font-size:16px;">${data.name}</div><div style="font-size:9px; color:var(--text-dim);">TYPE: ${data.type} | STOCK: ${data.stock_price.toFixed(2)}c</div></div><div style="text-align:right;"><div style="color:var(--green); font-weight:bold; font-size:14px;">${data.balance.toLocaleString()}c</div><div style="font-size:8px; color:var(--text-dim);">TREASURY</div></div></div>${data.type === 'PMC' ? `<div style="margin-bottom:20px;"><div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-bottom:8px; border-bottom:1px solid #222; padding-bottom:4px;">TACTICAL SQUADS</div>${squads.map(s => `<div style="border:1px solid #222; padding:8px; margin-bottom:5px; background:rgba(255,0,0,0.05); display:flex; justify-content:space-between; align-items:center;"><div><div style="color:#fff; font-weight:bold;">${s.name}</div><div style="color:var(--text-dim); font-size:8px;">Combat: ${s.combat.toFixed(1)} | Loc: ${s.location}</div></div><div style="text-align:right;"><div style="color:var(--cyan); font-size:9px;">${s.status}</div></div></div>`).join('') || '<div style="color:var(--text-dim); font-size:9px; text-align:center;">No squads enlisted.</div>'}</div>` : ''}<div style="margin-bottom:20px;"><div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-bottom:8px; border-bottom:1px solid #222; padding-bottom:4px;">ACTIVE FLEET</div><div style="display:grid; grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); gap:5px;">${vehicles.map(v => `<div style="border:1px solid #222; padding:5px; text-align:center; background:rgba(86,200,230,0.05);"><div style="color:#fff; font-size:9px; font-weight:bold;">${v.name}</div><div style="color:var(--text-dim); font-size:8px;">${v.type} | ${v.status}</div></div>`).join('') || '<div style="color:var(--text-dim); font-size:9px; grid-column: 1 / -1; text-align:center;">No active assets.</div>'}</div></div><div><div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-bottom:8px; border-bottom:1px solid #222; padding-bottom:4px;">ACTIVE CONTRACTS</div>${manifests.map(m => `<div style="border:1px solid #222; padding:8px; margin-bottom:5px; display:flex; justify-content:space-between; align-items:center;"><div><div style="color:#fff; font-size:10px;">${m.cargo}</div><div style="color:var(--text-dim); font-size:8px;">${m.origin} -> ${m.destination}</div></div><div style="text-align:right;"><div style="color:var(--orange); font-size:10px; font-weight:bold;">${(m.progress*100).toFixed(1)}%</div></div></div>`).join('') || '<div style="color:var(--text-dim); font-size:9px; text-align:center;">No active contracts.</div>'}</div></div></div>`;
}

function renderBBSScreen(el, s) { const missions = s.missions || []; el.innerHTML = `<div style="padding:15px; overflow-y:auto; height:100%; background:rgba(0,10,20,0.4);"><div style="color:var(--cyan); font-weight:bold; margin-bottom:15px; border-bottom:1px solid #222; padding-bottom:5px;">PUBLIC MISSION BOARD</div>${missions.map(m => `<div style="border:1px solid #222; padding:12px; margin-bottom:8px; background:rgba(0,0,0,0.3); display:flex; justify-content:space-between; align-items:center;"><div><div style="color:#fff; font-size:11px; font-weight:bold; margin-bottom:3px;">${m.employer || m.type}</div><div style="color:var(--text-dim); font-size:9px; line-height:1.2;">${m.description || ''}</div><div style="color:var(--green); font-size:10px; margin-top:5px; font-family:monospace;">${m.payment.toLocaleString()} Credits</div></div><div style="display:flex; flex-direction:column; gap:4px;"><button class="menu-btn" style="font-size:9px;" onclick="serverAcceptMission(${m.id})">ACCEPT</button><button class="menu-btn" style="font-size:9px; background:#222;" onclick="serverNegotiateMission(${m.id})">NEGOTIATE</button></div></div>`).join('') || '<div style="color:#333; text-align:center; padding-top:20px;">No public contracts listed.</div>'}</div>`; }
function renderStore(el, data) {
    const software = data.software || [], gateways = data.gateways || [], addons = data.addons || [], balance = data.balance || 0;
    // For modular hardware, we'll use a placeholder for now or query a new catalog
    el.innerHTML = `<div style="padding:15px; height:100%; overflow-y:auto; background:rgba(0,10,20,0.5);"><div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px; border-bottom:1px solid #222; padding-bottom:8px;"><div style="color:var(--cyan); font-weight:bold; font-size:14px;">HARDWARE & SOFTWARE STORE</div><div style="color:var(--green); font-size:12px; font-weight:bold;">${balance.toLocaleString()}c</div></div><div class="store-grid" style="display:grid; grid-template-columns: 1fr 1fr; gap:20px;">
        <div>
            <div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-bottom:10px;">SOFTWARE CATALOG</div>
            ${software.map(s => `<div style="border:1px solid #222; padding:8px; margin-bottom:5px; background:rgba(0,0,0,0.3); display:flex; justify-content:space-between; align-items:center;"><div><div style="color:#fff; font-size:10px;">${s.name} v${s.version}</div><div style="color:var(--text-dim); font-size:8px;">${s.size}GQ</div></div><button class="menu-btn" style="font-size:9px;" onclick="serverBuySoftware('${s.name}', ${s.version})">${s.price}c</button></div>`).join('')}
        </div>
        <div>
            <div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-bottom:10px;">GATEWAY SYSTEMS</div>
            ${gateways.map(g => `<div style="border:1px solid #222; padding:8px; margin-bottom:5px; background:rgba(86,200,230,0.05); display:flex; justify-content:space-between; align-items:center;"><div style="color:#fff; font-size:10px;">${g.name}</div><button class="menu-btn" onclick="serverBuyGateway('${g.name}')">${g.price}c</button></div>`).join('')}
            <div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-top:15px; margin-bottom:10px;">MODULAR UPGRADES</div>
            <div style="display:flex; gap:5px; margin-bottom:10px;">
                <button class="menu-btn" style="font-size:8px;" onclick="showHardwareCategory('cpu')">CPUs</button>
                <button class="menu-btn" style="font-size:8px;" onclick="showHardwareCategory('modem')">MODEMS</button>
                <button class="menu-btn" style="font-size:8px;" onclick="showHardwareCategory('memory')">MEMORY</button>
            </div>
            <div id="hardware-category-list"></div>
            <div style="color:var(--yellow); font-size:10px; font-weight:bold; margin-top:15px; margin-bottom:10px;">ADDONS</div>
            ${addons.map(a => `<div style="border:1px solid #222; padding:8px; margin-bottom:5px; background:rgba(255,170,0,0.05); display:flex; justify-content:space-between; align-items:center;"><div style="color:#fff; font-size:10px;">${a.name}</div><button class="menu-btn" onclick="serverBuyAddon('${a.name}')">${a.price}c</button></div>`).join('')}
        </div>
    </div></div>`;
}

async function showHardwareCategory(cat) {
    const list = document.getElementById('hardware-category-list'); if (!list) return;
    list.innerHTML = '<div style="color:var(--text-dim); font-size:9px;">Loading catalog...</div>';
    // This requires a new bridge to get individual hardware items from constants
    const items = await eel.get_hardware_upgrades(cat)();
    list.innerHTML = items.map(i => `<div style="border:1px solid #111; padding:6px; margin-bottom:3px; display:flex; justify-content:space-between; align-items:center; background:rgba(0,0,0,0.2);"><div style="color:#ccc; font-size:9px;">${i.name}</div><button class="menu-btn" style="font-size:8px;" onclick="serverBuyModular('${cat}', '${i.name}')">${i.price}c</button></div>`).join('');
}

async function serverBuyModular(type, model) {
    let res;
    if (type === 'cpu') res = await eel.buy_cpu(0, model)();
    else if (type === 'modem') res = await eel.buy_modem(model)();
    else if (type === 'memory') res = await eel.buy_memory(model)();
    
    showNotification(res.success ? `Upgraded ${type}` : (res.error || "Failed"), res.success ? "info" : "critical");
    if (res.success) { refreshApp('store'); refreshApp('hardware'); }
}

function renderMissions(el, data) {
    const active = data.active || [], available = data.available || [];
    const card = (m, btn) => `<div style="border:1px solid #222; padding:10px; margin-bottom:5px; background:rgba(0,0,0,0.3); display:flex; justify-content:space-between; align-items:center; gap:10px;"><div><div style="color:#fff; font-size:11px;">${m.employer || m.type}: ${m.description || ''}</div>${m.brief ? `<div class="mission-brief" style="color:var(--text-dim); font-size:9px; line-height:1.4; white-space:pre-line; margin:5px 0;">${m.brief}</div>` : ''}<div style="color:var(--green); font-size:9px;">Payment: ${m.payment}c${m.target_ip ? ` | Target: <span style="color:var(--cyan); cursor:pointer;" onclick="interactWithIP('${m.target_ip}')">${m.target_ip}</span>` : ''}</div></div>${btn}</div>`;
    el.innerHTML = `<div style="padding:15px; overflow-y:auto; height:100%; background:rgba(0,10,20,0.4);">
        <div style="color:var(--yellow); font-weight:bold; margin-bottom:10px; border-bottom:1px solid #222; padding-bottom:5px;">ACTIVE CONTRACTS</div>
        ${active.map(m => card(m, `<button class="menu-btn" style="font-size:9px;" onclick="completeMission(${m.id})">COMPLETE</button>`)).join('') || '<div style="color:#333; text-align:center; margin-bottom:10px;">No active contracts</div>'}
        <div style="color:var(--cyan); font-weight:bold; margin:15px 0 10px; border-bottom:1px solid #222; padding-bottom:5px;">MISSION BOARD</div>
        ${available.map(m => card(m, `<button class="menu-btn" style="font-size:9px;" onclick="serverAcceptMission(${m.id})">ACCEPT</button>`)).join('') || '<div style="color:#333; text-align:center;">No missions available</div>'}
    </div>`;
}
async function completeMission(id) {
    const res = await eel.complete_mission(id)();
    if (res.success) { showNotification(`Mission complete: +${res.payment}c`, "info"); playCue('complete', 'cash'); }
    else showNotification(res.error || "Not done yet", "critical");
    refreshApp('missions'); refreshApp('messages');
}
function renderNews(el, data) { const articles = data.news || []; el.innerHTML = `<div style="padding:15px; overflow-y:auto; height:100%; background:rgba(0,5,10,0.8);"><div style="color:var(--cyan); font-weight:bold; margin-bottom:10px;">NEWS FEED</div>${articles.map(a => `<div style="border:1px solid #222; padding:10px; margin-bottom:5px; background:rgba(0,0,0,0.4);"><div style="color:#fff; font-size:11px;">${a.headline}</div><div style="color:var(--text-dim); font-size:9px;">${a.date}</div>${a.body ? `<div style="color:var(--text-dim); font-size:9px; line-height:1.45; margin-top:5px;">${a.body}</div>` : ''}</div>`).join('') || '<div style="color:#333; text-align:center;">No news</div>'}</div>`; }

// ---------------------------------------------------------------------------
// Tutorial: onboarding steps come from core/apps/tutorial.py (copy, audio and
// verification). Voice is one OGG per step under assets/audio/tutorial/;
// muting is remembered, narration is on by default, and closing the window
// stops playback. The first-login auto-open lives in maybeOpenTutorial().
// ---------------------------------------------------------------------------
let tutorialAudio = null;
let tutorialPollTimer = null;

function stopTutorialAudio() {
    if (tutorialAudio) { try { tutorialAudio.pause(); } catch (e) {} tutorialAudio = null; }
    if (tutorialPollTimer) { clearInterval(tutorialPollTimer); tutorialPollTimer = null; }
}
function tutorialVoiceMuted() {
    try { return localStorage.getItem('sb.tutorialMuted') === '1'; } catch (e) { return false; }
}
function setTutorialVoiceMuted(muted) {
    try { localStorage.setItem('sb.tutorialMuted', muted ? '1' : '0'); } catch (e) { /* storage may be off */ }
}

// First login on a profile: open the tutorial once. The flag lives on the
// profile in Python, so it never reopens by itself; the rail can reopen it.
async function maybeOpenTutorial() {
    try {
        if (!window.eel || !eel.tutorial_get_state) return;
        const st = await eel.tutorial_get_state()();
        if (!st || st.seen) return;
        await eel.tutorial_mark_seen()();
        await openApp('tutorial');
    } catch (e) { console.warn("OS: tutorial auto-open failed", e); }
}

function renderTutorial(el, data) {
    const steps = (data && data.steps) || [];
    if (!steps.length) { el.innerHTML = '<div style="padding:20px; color:var(--text-dim);">No training steps loaded.</div>'; return; }
    stopTutorialAudio();
    let currentStep = Math.max(0, Math.min(Number(data.step) || 0, steps.length - 1));
    let verified = !!steps[currentStep].informational;
    let muted = tutorialVoiceMuted();
    const replaying = !!(data && data.done);

    el.innerHTML = `<div style="padding:20px; display:flex; flex-direction:column; height:100%;">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
            <div id="tutorial-progress-text" style="color:var(--text-dim); font-size:9px; letter-spacing:1px; font-family:monospace;"></div>
            <div style="display:flex; gap:4px;">
                <button type="button" id="tutorial-mute" class="menu-btn" style="font-size:8px; padding:2px 6px;"></button>
                <button type="button" id="tutorial-replay" class="menu-btn" style="font-size:8px; padding:2px 6px;" aria-label="Replay step narration">REPLAY</button>
            </div>
        </div>
        <div id="tutorial-progress" role="progressbar" aria-valuemin="1" aria-label="Tutorial progress" style="display:flex; gap:3px; margin-bottom:14px;"></div>
        <div id="tutorial-step-body" style="flex:1; overflow-y:auto; display:flex; flex-direction:column;"></div>
        <audio id="tutorial-audio" preload="auto"></audio>
    </div>`;

    const markVerified = () => {
        verified = true;
        const btn = document.getElementById('tutorial-next'), act = document.getElementById('tutorial-action');
        if (btn) btn.disabled = false;
        if (act && !steps[currentStep].informational) {
            act.style.color = 'var(--green)';
            act.innerText = 'STEP COMPLETED. PRESS NEXT.';
        }
    };

    const renderProgress = () => {
        const text = document.getElementById('tutorial-progress-text');
        if (text) text.textContent = `STEP ${currentStep + 1} OF ${steps.length}`;
        const bar = document.getElementById('tutorial-progress');
        if (!bar) return;
        bar.setAttribute('aria-valuemax', String(steps.length));
        bar.setAttribute('aria-valuenow', String(currentStep + 1));
        bar.setAttribute('aria-valuetext', `Step ${currentStep + 1} of ${steps.length}`);
        bar.innerHTML = steps.map((_, i) => `<span style="flex:1; height:3px; background:${i <= currentStep ? 'var(--cyan)' : '#222'};${i === currentStep ? ' box-shadow:0 0 6px var(--cyan);' : ''}"></span>`).join('');
    };

    const syncMuteButton = () => {
        const btn = document.getElementById('tutorial-mute');
        if (!btn) return;
        btn.textContent = muted ? 'VOICE: OFF' : 'VOICE: ON';
        btn.setAttribute('aria-pressed', String(!muted));
        btn.setAttribute('aria-label', muted ? 'Unmute narration' : 'Mute narration');
    };

    const playStepAudio = () => {
        const audio = document.getElementById('tutorial-audio');
        const s = steps[currentStep];
        if (!audio || !s || !s.audio) return;
        tutorialAudio = audio;
        audio.src = `assets/audio/tutorial/${s.audio}`;
        try { audio.currentTime = 0; } catch (e) {}
        const p = audio.play();
        if (p && p.catch) p.catch(() => { /* autoplay may wait for a click */ });
    };

    const bindStepButtons = () => {
        const next = document.getElementById('tutorial-next');
        if (next) next.onclick = async () => {
            if (currentStep < steps.length - 1) { currentStep++; onStepChange(); return; }
            try { await eel.tutorial_mark_done()(); } catch (e) {}
            stopTutorialAudio();
            closeApp('tutorial');
        };
        const skip = document.getElementById('tutorial-skip');
        if (skip) skip.onclick = () => { if (currentStep < steps.length - 1) { currentStep++; onStepChange(); } };
    };

    const updateUI = () => {
        const s = steps[currentStep];
        const body = document.getElementById('tutorial-step-body');
        if (!body) return;
        const done = verified && !s.informational;
        const last = currentStep === steps.length - 1;
        const replayNote = (replaying && currentStep === 0)
            ? '<div id="tutorial-replay-note" style="color:var(--orange); font-size:10px; font-family:monospace; margin-bottom:10px;">Tutorial complete — replaying from the top.</div>'
            : '';
        body.innerHTML = `${replayNote}<div style="color:var(--cyan); font-weight:bold; font-size:16px; margin-bottom:10px;">${s.title}</div>
            <div style="color:#ccc; font-size:12px; line-height:1.5; flex:1;">${s.text}</div>
            <div style="border-top:1px solid #222; padding-top:15px; margin-top:15px;">
                <div id="tutorial-action" style="color:${done ? 'var(--green)' : 'var(--yellow)'}; font-size:10px; margin-bottom:10px; font-family:monospace;">${done ? 'STEP COMPLETED. PRESS NEXT.' : s.action}</div>
                <div style="display:flex; gap:6px;">
                    <button type="button" id="tutorial-next" class="menu-btn" style="flex:1;" ${verified ? '' : 'disabled'}>${last ? 'FINISH' : 'NEXT STEP'}</button>
                    ${last ? '' : '<button type="button" id="tutorial-skip" class="menu-btn" style="flex:0 0 auto; background:#1a1a1a; font-size:9px;" aria-label="Skip this step">SKIP STEP</button>'}
                </div>
            </div>`;
        bindStepButtons();
    };

    const checkStep = async () => {
        if (!document.getElementById('window-tutorial')) { stopTutorialAudio(); return; }
        const s = steps[currentStep];
        if (!s || s.informational || verified) return;
        const idx = currentStep;
        try {
            const ok = await eel.call_app_func('tutorial', 'verify_step', idx)();
            if (ok === true && idx === currentStep && !verified) markVerified();
        } catch (e) {}
    };

    function onStepChange() {
        verified = !!steps[currentStep].informational;
        renderProgress();
        updateUI();
        try { eel.tutorial_set_step(currentStep)(); } catch (e) {}
        if (!muted) playStepAudio();
        checkStep();
    }

    document.getElementById('tutorial-mute').onclick = () => {
        muted = !muted;
        setTutorialVoiceMuted(muted);
        syncMuteButton();
        if (muted) { if (tutorialAudio) tutorialAudio.pause(); } else playStepAudio();
    };
    document.getElementById('tutorial-replay').onclick = () => playStepAudio();

    syncMuteButton();
    renderProgress();
    updateUI();
    if (!muted) playStepAudio();
    checkStep();
    tutorialPollTimer = setInterval(checkStep, 1000);
}

// ---------------------------------------------------------------------------
// System voice lines (SOVEREIGN SHELL, one OGG per event under
// assets/audio/voice/) and the SFX master mute. Voice and SFX are separate
// features with their own persisted toggles ('sb.voiceMuted', 'sb.sfxMuted');
// neither plays before the first user gesture (autoplay policy). Each event
// fires exactly one cue: the voice line if it can play, otherwise the SFX
// fallback (see playCue).
// ---------------------------------------------------------------------------
const VoiceSystem = {
    base: 'assets/audio/voice/',
    current: null,
    queue: [],
    lastPlayed: {},
    antiSpamMs: 3000,
    maxQueueWaitMs: 1500,
    interacted: false,
    init() {
        // Arm playback on the first real user gesture.
        const arm = () => { this.interacted = true; };
        ['pointerdown', 'mousedown', 'keydown', 'touchstart'].forEach(ev =>
            document.addEventListener(ev, arm, { capture: true, passive: true }));
        this.syncToggle();
    },
    muted() {
        try { return localStorage.getItem('sb.voiceMuted') === '1'; } catch (e) { return false; }
    },
    setMuted(muted) {
        try { localStorage.setItem('sb.voiceMuted', muted ? '1' : '0'); } catch (e) { /* storage may be off */ }
        if (muted) this.stop();
        this.syncToggle();
    },
    toggle() { this.setMuted(!this.muted()); },
    syncToggle() {
        const btn = document.getElementById('voice-toggle');
        if (!btn) return;
        const on = !this.muted();
        btn.classList.toggle('active', on);
        btn.classList.toggle('muted', !on);
        btn.setAttribute('aria-pressed', String(on));
        btn.setAttribute('aria-label', on ? 'Mute system voice' : 'Unmute system voice');
        const cap = document.getElementById('voice-state');
        if (cap) cap.textContent = on ? 'ON' : 'OFF';
    },
    play(key) {
        if (!key || this.muted() || !this.interacted) return false;
        const now = Date.now();
        if (this.lastPlayed[key] && now - this.lastPlayed[key] < this.antiSpamMs) return false;
        // Drop lines that have been waiting too long so stale cues never talk.
        this.queue = this.queue.filter(q => now - q.at <= this.maxQueueWaitMs);
        this.lastPlayed[key] = now;
        this.queue.push({ key, at: now });
        this.drain();
        return true;
    },
    drain() {
        if (this.current) return;
        while (this.queue.length) {
            const item = this.queue.shift();
            if (Date.now() - item.at > this.maxQueueWaitMs) continue;
            const audio = new Audio(`${this.base}${item.key}.ogg`);
            this.current = audio;
            let finished = false;
            const done = () => {
                if (finished) return;
                finished = true;
                clearTimeout(watchdog);
                if (this.current === audio) { this.current = null; this.drain(); }
            };
            // Watchdog: a failed/stalled element must not block the queue forever.
            const watchdog = setTimeout(done, 4000);
            audio.onended = done;
            audio.onerror = done;
            const p = audio.play();
            if (p && p.catch) p.catch(() => done());
            return;
        }
    },
    stop() {
        this.queue = [];
        if (this.current) {
            const audio = this.current;
            this.current = null;
            try { audio.pause(); } catch (e) { /* already stopped */ }
        }
    },
};

// One cue per event: the voice line if it plays, else the synth SFX fallback.
function playCue(voiceKey, sfxType) {
    const played = voiceKey ? VoiceSystem.play(voiceKey) : false;
    if (!played && sfxType) playUISound(sfxType);
    return played;
}

function sfxMuted() {
    try { return localStorage.getItem('sb.sfxMuted') === '1'; } catch (e) { return false; }
}
function syncSfxToggle() {
    const btn = document.getElementById('sfx-toggle');
    if (!btn) return;
    const on = !sfxMuted();
    btn.classList.toggle('active', on);
    btn.classList.toggle('muted', !on);
    btn.setAttribute('aria-pressed', String(on));
    btn.setAttribute('aria-label', on ? 'Mute interface sounds' : 'Unmute interface sounds');
    const cap = document.getElementById('sfx-state');
    if (cap) cap.textContent = on ? 'ON' : 'OFF';
}
function setSfxMuted(muted) {
    try { localStorage.setItem('sb.sfxMuted', muted ? '1' : '0'); } catch (e) { /* storage may be off */ }
    syncSfxToggle();
}
function toggleSfxMuted() {
    setSfxMuted(!sfxMuted());
    if (!sfxMuted()) playUISound('notify'); // audible confirmation when turning it back on
}

document.addEventListener('DOMContentLoaded', () => {
    VoiceSystem.init();
    syncSfxToggle();
});

async function serverBuySoftware(name, version) { const res = await eel.buy_software(name, version)(); showNotification(res.success ? `Purchased ${name}` : (res.error || "Failed"), res.success ? "info" : "critical"); if (res.success) { refreshApp('store'); refreshRemote(); } }
async function serverBuyGateway(name) { const res = await eel.buy_gateway(name)(); showNotification(res.success ? `Purchased ${name}` : (res.error || "Failed"), res.success ? "info" : "critical"); if (res.success) { refreshApp('store'); refreshRemote(); } }
async function serverBuyCooling(name) { const res = await eel.buy_cooling(name)(); showNotification(res.success ? `Purchased ${name}` : (res.error || "Failed"), res.success ? "info" : "critical"); if (res.success) { refreshApp('store'); refreshRemote(); } }
async function serverBuyPSU(name) { const res = await eel.buy_psu(name)(); showNotification(res.success ? `Purchased ${name}` : (res.error || "Failed"), res.success ? "info" : "critical"); if (res.success) { refreshApp('store'); refreshRemote(); } }
async function serverBuyAddon(name) { const res = await eel.buy_addon(name)(); showNotification(res.success ? `Purchased ${name}` : (res.error || "Failed"), res.success ? "info" : "critical"); if (res.success) { refreshApp('store'); refreshRemote(); } }

eel.expose(update_hud);
function update_hud(data) {
    if(!gameState) { 
        gameState = data; 
        MusicManager.play('default'); 
    } else { 
        gameState.clock = { ...data.clock }; 
        gameState.player = { ...data.player }; 
        if (!MusicManager.currentId) MusicManager.play('default');
    }
    const prevTrace = lastTraceState || { active: false, progress: 0 };
    const nextTrace = data.trace || { active: false, progress: 0 };
    if (!nextTrace.active) traceHalfCued = false;
    else {
        if (!prevTrace.active) { traceHalfCued = false; playCue('trace', 'trace'); }
        if (!traceHalfCued && nextTrace.progress >= 0.5) { traceHalfCued = true; playCue('trace_half', 'trace'); }
    }
    lastTraceState = nextTrace;
    const traceInd = document.getElementById('trace-indicator'), traceBar = document.getElementById('trace-bar-fill');
    if(traceInd && traceBar && data.trace) {
        if(data.trace.active) { 
            traceInd.classList.remove('hidden'); 
            traceBar.style.width = (data.trace.progress*100)+'%'; 
            MusicManager.play('tense'); 
        } else { 
            traceInd.classList.add('hidden'); 
            MusicManager.play('default'); 
        }
    }
    applyTraceGuard(data.trace);
    updateHUD();
}
eel.expose(update_tasks);
function update_tasks(tasks) { if (!gameState) return; ['hardware','remote','memory_banks','tasks'].forEach(id => { if(openWindows[id]) id==='remote'?refreshRemote():refreshApp(id); }); }

eel.expose(trigger_event);
function trigger_event(evt) {
    if (evt.type === 'npc_map_blip') {
        drawNPCBlip(evt.source_ip, evt.target_ip, evt.duration);
    } else if (evt.type === 'conflict_shift') {
        showNotification(evt.msg, "warning");
        refreshBorders();
    } else if(evt.type==="forensics_update") showNotification(`Investigator reached ${evt.node}`, "warning"); 
    else if(evt.type==="forensics_lost") showNotification("Trail broken", "info");
    else if(evt.type==="warning" || evt.type==="bank_robbery_warning") { showNotification(evt.message || "Warning issued", "warning"); playCue('warning', null); }
    else if(evt.type==="fine") { showNotification(`Fine: ${evt.amount}c deducted`, "warning"); playCue('warning', null); }
    else if(evt.type==="mission_failed") { showNotification(evt.description ? `Contract failed: ${evt.description}` : "Contract failed", "critical"); playCue('failed', 'fail'); }
    else if(evt.type==="npc_claimed_mission") { showNotification(evt.headline || "A rival claimed a contract", "warning"); playCue('failed', 'fail'); }
    else if(evt.type==="arrest") { showArrestOverlay(evt); MusicManager.play('death'); playCue('arrest', 'fail'); } 
    else if(evt.type==="disavowed") { showDisavowedOverlay(evt); MusicManager.play('death'); } 
    else if(evt.type==="profile_deleted") { alert("PROFILE DELETED"); location.reload(); }
    else if(evt.type==="released") { document.getElementById('arrest-overlay')?.remove(); showNotification("Released", "info"); MusicManager.play('default'); playCue('released', null); } 
    else if(evt.type==="disavow_countdown") showNotification(`DISAVOWED: ${evt.ticks_left} ticks`, "critical"); 
    else if(evt.type==="game_over") { alert("GAME OVER: " + evt.msg); location.reload(); }
}

function showNotification(msg, type = "info") {
    const stack = document.getElementById('notif-stack'); if (!stack) return;
    const item = document.createElement('div'); item.className = `notif-item ${type}`;
    const icons = { info: 'i', warning: '!', critical: 'X' }; item.innerHTML = `<div class="notif-icon notif-${type}">${icons[type] || 'i'}</div><div class="notif-text">${msg}</div>`;
    stack.appendChild(item); setTimeout(() => item.classList.add('show'), 10);
    setTimeout(() => { item.classList.remove('show'); setTimeout(() => item.remove(), 400); }, 5000); playUISound(type === 'critical' ? 'alert' : 'notify');
}

function playUISound(type) {
    let muted = false;
    try { muted = localStorage.getItem('sb.sfxMuted') === '1'; } catch (e) { /* storage may be off */ }
    if (muted) return;
    if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    if (!audioCtx) return;
    if (audioCtx.state === 'suspended') { try { audioCtx.resume(); } catch (e) {} }
    const now = audioCtx.currentTime;
    // One synth voice per note; `at` offsets it within the cue.
    const blip = (opts) => {
        const osc = audioCtx.createOscillator(), gain = audioCtx.createGain();
        osc.connect(gain); gain.connect(audioCtx.destination);
        const t0 = now + (opts.at || 0), dur = opts.dur || 0.1;
        osc.type = opts.type || 'sine';
        osc.frequency.setValueAtTime(opts.from, t0);
        if (opts.to && opts.to !== opts.from) {
            if (opts.linear) osc.frequency.linearRampToValueAtTime(opts.to, t0 + dur);
            else osc.frequency.exponentialRampToValueAtTime(opts.to, t0 + dur);
        }
        const peak = typeof opts.gain === 'number' ? opts.gain : 0.04;
        gain.gain.setValueAtTime(peak, t0);
        gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
        osc.start(t0); osc.stop(t0 + dur + 0.02);
    };
    if (type === 'click') { const osc = audioCtx.createOscillator(), gain = audioCtx.createGain(); osc.connect(gain); gain.connect(audioCtx.destination); osc.type = 'sine'; osc.frequency.setValueAtTime(800, now); osc.frequency.exponentialRampToValueAtTime(100, now + 0.1); gain.gain.setValueAtTime(0.05, now); gain.gain.exponentialRampToValueAtTime(0.01, now + 0.1); osc.start(now); osc.stop(now + 0.1); }
    else if (type === 'notify') { const osc = audioCtx.createOscillator(), gain = audioCtx.createGain(); osc.connect(gain); gain.connect(audioCtx.destination); osc.type = 'triangle'; osc.frequency.setValueAtTime(440, now); osc.frequency.setValueAtTime(880, now + 0.1); gain.gain.setValueAtTime(0.03, now); gain.gain.exponentialRampToValueAtTime(0.01, now + 0.3); osc.start(now); osc.stop(now + 0.3); }
    else if (type === 'alert') { const osc = audioCtx.createOscillator(), gain = audioCtx.createGain(); osc.connect(gain); gain.connect(audioCtx.destination); osc.type = 'sawtooth'; osc.frequency.setValueAtTime(100, now); osc.frequency.linearRampToValueAtTime(300, now + 0.2); gain.gain.setValueAtTime(0.03, now); gain.gain.linearRampToValueAtTime(0, now + 0.2); osc.start(now); osc.stop(now + 0.2); }
    else if (type === 'connect') { blip({ type: 'triangle', from: 520, to: 520, at: 0, dur: 0.09, gain: 0.035 }); blip({ type: 'triangle', from: 780, to: 780, at: 0.1, dur: 0.11, gain: 0.035 }); }
    else if (type === 'disconnect') { blip({ type: 'triangle', from: 660, to: 330, at: 0, dur: 0.15, gain: 0.035 }); }
    else if (type === 'crack') { blip({ type: 'sine', from: 320, to: 1280, at: 0, dur: 0.2, gain: 0.04 }); }
    else if (type === 'trace') { blip({ type: 'square', from: 880, to: 880, at: 0, dur: 0.07, gain: 0.03 }); blip({ type: 'square', from: 880, to: 880, at: 0.13, dur: 0.07, gain: 0.03 }); }
    else if (type === 'mission') { blip({ type: 'triangle', from: 523.25, to: 523.25, at: 0, dur: 0.12, gain: 0.035 }); blip({ type: 'triangle', from: 783.99, to: 783.99, at: 0.13, dur: 0.14, gain: 0.035 }); }
    else if (type === 'fail') { blip({ type: 'triangle', from: 392, to: 392, at: 0, dur: 0.14, gain: 0.035 }); blip({ type: 'triangle', from: 261.63, to: 261.63, at: 0.15, dur: 0.18, gain: 0.035 }); }
    else if (type === 'cash') { blip({ type: 'sine', from: 1046.5, to: 1046.5, at: 0, dur: 0.08, gain: 0.03 }); blip({ type: 'sine', from: 1318.5, to: 1318.5, at: 0.08, dur: 0.08, gain: 0.03 }); blip({ type: 'sine', from: 1568, to: 1568, at: 0.16, dur: 0.14, gain: 0.03 }); }
}

document.addEventListener('mousedown', (e) => { if (e.target.tagName === 'BUTTON' || e.target.classList.contains('start-item') || e.target.classList.contains('menu-btn')) playUISound('click'); });
document.addEventListener('keydown', async (e) => {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
    // A focused button/role=button keeps Enter and Space for itself.
    const onControl = !!(e.target.closest && e.target.closest('button, a, select, [role="button"], [role="menuitem"]'));
    if (e.key === 'Escape') { const topWinId = Object.keys(openWindows).sort((a, b) => parseInt(openWindows[b].el.style.zIndex) - parseInt(openWindows[a].el.style.zIndex))[0]; if (topWinId) closeApp(topWinId); }
    // "[" folds the launcher rail to its glyph column and back.
    if (e.key === '[' && !e.ctrlKey && !e.metaKey && !e.altKey) toggleRail();
    if (e.code === 'Space' && !onControl) { e.preventDefault(); const currentSpeed = gameState?.clock?.speed_multiplier || 1; await setSpeed(currentSpeed > 0 ? 0 : 1); showNotification(currentSpeed > 0 ? "Simulation Paused" : "Simulation Resumed", "info"); }
    // Ctrl+Tab cycles open windows. Plain Tab belongs to the browser: it moves
    // keyboard focus, and intercepting it trapped focus on <body> for good.
    if (e.key === 'Tab' && e.ctrlKey) { e.preventDefault(); const ids = Object.keys(openWindows).sort((a, b) => parseInt(openWindows[a].el.style.zIndex) - parseInt(openWindows[b].el.style.zIndex)); if (ids.length > 1) focusWindow(ids[0]); }
    if (e.altKey && e.key >= '1' && e.key <= '9') { const index = parseInt(e.key) - 1, ids = Object.keys(openWindows); if (ids[index]) focusWindow(ids[index]); }
});

function showArrestOverlay(evt) {
    const bailHtml = evt.bail_amount ? `<div style="color:var(--green); margin-top:10px;">Bail: ${evt.bail_amount}c <button onclick="payBailFromOverlay()" class="menu-btn" style="background:var(--green); color:#000; border:none; margin-left:5px;">PAY</button></div>` : '';
    const overlay = document.createElement('div'); overlay.id = 'arrest-overlay'; overlay.style.cssText = 'position:fixed; inset:0; background:rgba(0,0,0,0.95); z-index:10000; display:flex; flex-direction:column; align-items:center; justify-content:center; font-family:Consolas,monospace;';
    overlay.innerHTML = `<div style="max-width:500px; border:2px solid var(--red); padding:30px; background:#100; text-align:center;"><div style="color:var(--red); font-size:24px; font-weight:bold; margin-bottom:15px; text-shadow:0 0 10px var(--red);">ARRESTED</div><div style="color:#ccc; font-size:12px; margin-bottom:20px; line-height:1.6;"><div style="color:var(--orange); margin-bottom:10px;">OFFICIAL NOTICE OF ARREST</div><div>Reason: ${evt.reason || 'Investigation Complete'}</div><div>Jail Sentence: ${evt.jail_ticks || '?'} ticks</div><div>Balance Seized: ${evt.balance_remaining || 0}c remaining</div><div>Arrest Count: ${evt.arrest_count || 1}</div>${bailHtml}</div><button onclick="document.getElementById('arrest-overlay').remove()" class="menu-btn" style="background:var(--red); color:#fff; border:none; padding:8px 20px;">ACKNOWLEDGE</button></div>`;
    document.body.appendChild(overlay);
}

async function payBailFromOverlay() { try { const res = await eel.pay_bail()(); if (res.success) { showNotification(`Bail paid!`, "info"); document.getElementById('arrest-overlay')?.remove(); } else showNotification("Failed: " + (res.error || "unknown"), "critical"); } catch (e) {} }
function showDisavowedOverlay(evt) {
    const overlay = document.createElement('div'); overlay.id = 'disavowed-overlay'; overlay.style.cssText = 'position:fixed; inset:0; background:rgba(0,0,0,0.95); z-index:10000; display:flex; flex-direction:column; align-items:center; justify-content:center; font-family:Consolas,monospace;';
    overlay.innerHTML = `<div style="max-width:500px; border:2px solid var(--orange); padding:30px; background:#210; text-align:center;"><div style="color:var(--orange); font-size:24px; font-weight:bold; margin-bottom:15px; text-shadow:0 0 10px var(--orange);">DISAVOWED</div><div style="color:#ccc; font-size:12px; margin-bottom:20px; line-height:1.6;"><div style="color:var(--red); margin-bottom:10px;">PROFILE MARKED FOR DELETION</div><div>Reason: Multiple arrests</div></div><button onclick="document.getElementById('disavowed-overlay').remove(); location.reload();" class="menu-btn" style="background:var(--orange); color:#000; border:none; padding:8px 20px; font-weight:bold;">DELETE & RESTART</button></div>`;
    document.body.appendChild(overlay);
}

async function stopTask(id) { await eel.stop_task(id)(); refreshApp('tasks'); refreshApp('memory_banks'); }

async function applyTool(type, id) {
    if (!currentRemoteIp) return;
    // For now, we assume a selected tool or find the first active one
    const state = await eel.get_remote_state(currentRemoteIp)();
    const activeTool = state.local_ram.find(t => t.active);
    if (!activeTool) return showNotification("No active tool in RAM", "warning");

    const res = await eel.execute_hack(currentRemoteIp, activeTool.name, type, id.toString())();
    if (res.success) showNotification(`Executing ${activeTool.name}...`, "info");
    else showNotification(res.msg || "Hack failed", "critical");
    refreshRemote();
}

async function sendConsoleCmd() {
    const input = document.getElementById('console-input');
    const output = document.getElementById('console-output');
    if (!input || !currentRemoteIp) return;
    const cmd = input.value.trim();
    if (!cmd) return;
    input.value = '';
    const res = await eel.console_command(currentRemoteIp, cmd)();
    if (output) {
        output.innerHTML += `<div style="color:var(--green);">$ ${cmd}</div>`;
        if (res.output) res.output.forEach(line => { output.innerHTML += `<div>${line}</div>`; });
        if (res.error) output.innerHTML += `<div style="color:var(--red);">${res.error}</div>`;
        output.scrollTop = output.scrollHeight;
    }
}

async function serverAcceptMission(id) {
    const res = await eel.accept_mission(id)();
    if (res.success) { showNotification("Contract Accepted", "info"); playCue('accepted', 'mission'); refreshApp('missions'); refreshRemote(); }
    else showNotification(res.error || "Failed", "critical");
}

async function serverNegotiateMission(id) {
    const res = await eel.negotiate_mission(id)();
    if (res.success) { showNotification(`New Payment: ${res.new_payment}c`, "info"); refreshRemote(); }
    else showNotification(res.error || "Negotiation failed", "critical");
}

async function redirectTransportPrompt(manifestId) {
    const dest = prompt("Enter new destination IP or Name:");
    if (dest) {
        const res = await eel.redirect_transport(currentRemoteIp, manifestId, dest)();
        if (res.success) { showNotification("Shipment Redirected", "info"); refreshRemote(); }
        else showNotification(res.error || "Failed", "critical");
    }
}

async function sabotageTransportSecurity(manifestId) {
    const res = await eel.sabotage_transport(currentRemoteIp, manifestId)();
    if (res.success) { showNotification("Security Sabotaged", "info"); refreshRemote(); }
    else showNotification(res.error || "Failed", "critical");
}

async function foundCompany(type) {
 const name = document.getElementById('new-comp-name').value.trim(); if (name) { const res = await eel.found_company(name, type)(); if (res.success) { showNotification("Charter Granted", "info"); refreshApp('company'); } else alert(res.error); } }
async function execTerminalCmd() {
    const inp = document.getElementById('terminal-input'), out = document.getElementById('terminal-output'); const cmd = inp.value.trim(); inp.value = ''; out.innerHTML += `<div style="color:var(--green);">$ ${cmd}</div>`;
    if (cmd === 'ls') { const gs = await eel.get_game_state()(); out.innerHTML += `<div>${gs.vfs.join(' ')}</div>`; } else if (cmd === 'help') out.innerHTML += `<div>Commands: ls, clear, help</div>`; else if (cmd === 'clear') out.innerHTML = ''; out.scrollTop = out.scrollHeight;
}
window.onload = () => { initLogin(); };

async function updateCPUOverclock(id, val) {
    await eel.set_cpu_overclock(id, parseFloat(val))();
    refreshApp('hardware');
}
async function updateRAMOverclock(val) {
    await eel.set_ram_overclock(parseFloat(val))();
    refreshApp('hardware');
}
async function updateStorageOverclock(val) {
    await eel.set_storage_overclock(parseFloat(val))();
    refreshApp('hardware');
}
async function defragVFS() {
    const res = await eel.defrag_vfs()();
    if(res.success) showNotification(`Defrag complete. Reclaimed: ${res.reclaimed}`, "info");
    refreshApp('hardware');
    refreshApp('memory_banks');
}
