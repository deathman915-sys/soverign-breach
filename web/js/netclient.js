/**
 * Sovereign Breach - JSON WebSocket client (no framework).
 *
 * LocalNet.connect() -> Promise of {session, role}
 * LocalNet.call(op, ...args) -> Promise of the op result
 * LocalNet.on(event, fn) -> unsubscribe function
 *
 * Reconnects up to 3 times with 1 s / 2 s backoff after an unexpected close and
 * fires the '__close__' event so the shell can show a "link lost" veil. A
 * close with code 4401 (pairing rejected) is not retried.
 */
(function (global) {
    'use strict';

    const RECONNECT_DELAYS = [1000, 2000, 2000];

    const LocalNet = {
        ws: null,
        nextId: 1,
        pending: new Map(),
        listeners: Object.create(null),
        session: null,
        role: null,
        ready: false,
        hello: null,
        _helloPromise: null,
        _resolveHello: null,
        _rejectHello: null,
        _reconnectAttempts: 0,
        _reconnectTimer: null,
        _closedByUser: false,
        _veil: null,

        url() {
            const proto = (location.protocol === 'https:') ? 'wss://' : 'ws://';
            return proto + location.host + '/ws';
        },

        token() {
            try {
                const params = new URLSearchParams(location.search);
                return params.get('token') || params.get('pair') || null;
            } catch (e) {
                return null;
            }
        },

        helloInfo() {
            return this.hello || { session: this.session, role: this.role };
        },

        connect() {
            if (this.ready && this.ws) return Promise.resolve(this.helloInfo());
            if (this._helloPromise) return this._helloPromise;
            this._closedByUser = false;
            const p = new Promise((resolve, reject) => {
                let socket;
                try {
                    socket = new WebSocket(this.url());
                } catch (e) {
                    reject(e);
                    return;
                }
                this.ws = socket;
                let settled = false;
                this._resolveHello = (info) => { if (!settled) { settled = true; resolve(info); } };
                this._rejectHello = (err) => { if (!settled) { settled = true; reject(err); } };

                socket.onopen = () => {
                    try {
                        socket.send(JSON.stringify({ op: '__hello__', args: [this.token()] }));
                    } catch (e) {
                        this._rejectHello(e);
                    }
                };
                socket.onmessage = (evt) => this._onMessage(evt.data);
                socket.onerror = () => { /* close follows */ };
                socket.onclose = (evt) => this._onClose(evt);
            });
            this._helloPromise = p;
            return p;
        },

        call(op, ...args) {
            return this.connect().then(() => new Promise((resolve, reject) => {
                const id = this.nextId++;
                this.pending.set(id, { resolve, reject });
                try {
                    this.ws.send(JSON.stringify({ id: id, op: String(op), args: args }));
                } catch (e) {
                    this.pending.delete(id);
                    reject(e);
                }
            }));
        },

        on(event, fn) {
            if (typeof fn !== 'function') return () => {};
            const list = this.listeners[event] || (this.listeners[event] = []);
            list.push(fn);
            return () => {
                const i = list.indexOf(fn);
                if (i >= 0) list.splice(i, 1);
            };
        },

        close() {
            this._closedByUser = true;
            if (this._reconnectTimer) {
                clearTimeout(this._reconnectTimer);
                this._reconnectTimer = null;
            }
            if (this.ws) {
                try { this.ws.close(); } catch (e) { /* already closed */ }
            }
        },

        // -- internals -------------------------------------------------
        _onMessage(raw) {
            let msg;
            try {
                msg = JSON.parse(raw);
            } catch (e) {
                return;
            }
            if (!msg || typeof msg !== 'object') return;

            if (msg.ev === '__hello__') {
                const info = msg.data || {};
                this.session = info.session || null;
                this.role = info.role || null;
                this.hello = { session: this.session, role: this.role };
                this.ready = true;
                this._reconnectAttempts = 0;
                this._hideVeil();
                if (this._resolveHello) this._resolveHello(this.hello);
                this._fire('__hello__', this.hello);
                return;
            }

            if (msg.ev) {
                this._fire(msg.ev, msg.data);
                return;
            }

            if (Object.prototype.hasOwnProperty.call(msg, 'id')) {
                const entry = this.pending.get(msg.id);
                if (!entry) return;
                this.pending.delete(msg.id);
                if (msg.ok) entry.resolve(msg.result);
                else entry.reject(new Error(msg.error || 'op failed'));
            }
        },

        _onClose(evt) {
            const wasReady = this.ready;
            this.ready = false;
            this.ws = null;
            this._helloPromise = null;
            if (this._rejectHello) {
                this._rejectHello(new Error('connection closed'));
                this._rejectHello = null;
            }
            this._resolveHello = null;
            for (const entry of this.pending.values()) {
                try { entry.reject(new Error('connection closed')); } catch (e) { /* ignore */ }
            }
            this.pending.clear();

            const code = evt && evt.code ? evt.code : 0;
            const info = { code: code, reason: (evt && evt.reason) || '' };
            this._fire('__close__', info);

            if (code === 4401) {
                this._showVeil('PAIRING REQUIRED // reopen with /?pair=CODE');
                return;
            }
            this._showVeil(wasReady ? 'LINK LOST // reconnecting...' : 'CONNECTING...');
            if (this._closedByUser) return;
            this._scheduleReconnect();
        },

        _scheduleReconnect() {
            if (this._reconnectTimer || this._closedByUser) return;
            if (this._reconnectAttempts >= RECONNECT_DELAYS.length) return;
            const delay = RECONNECT_DELAYS[this._reconnectAttempts++];
            this._reconnectTimer = setTimeout(() => {
                this._reconnectTimer = null;
                if (this._closedByUser) return;
                this.connect().catch(() => { /* _onClose schedules the next try */ });
            }, delay);
        },

        _fire(event, data) {
            const list = this.listeners[event];
            if (!list || !list.length) return;
            list.slice().forEach((fn) => {
                try { fn(data); } catch (e) { console.error('LocalNet listener failed', event, e); }
            });
        },

        _showVeil(text) {
            if (typeof document === 'undefined' || !document.body) return;
            let veil = document.getElementById('net-veil');
            if (!veil) {
                veil = document.createElement('div');
                veil.id = 'net-veil';
                veil.setAttribute('role', 'status');
                veil.innerHTML = '<div class="net-veil-box"><div class="net-veil-title">S//B LINK</div><div class="net-veil-text"></div></div>';
                document.body.appendChild(veil);
            }
            const textEl = veil.querySelector('.net-veil-text');
            if (textEl) textEl.textContent = text;
            veil.classList.remove('hidden');
        },

        _hideVeil() {
            if (typeof document === 'undefined') return;
            const veil = document.getElementById('net-veil');
            if (veil) veil.remove();
        },
    };

    global.LocalNet = LocalNet;

    // Fill the LAN pairing block on the login gate (only when /api/config says
    // the server is in LAN mode). Failures are silent (e.g. legacy Eel mode).
    function loadPairingInfo() {
        if (typeof fetch !== 'function') return;
        fetch('/api/config', { credentials: 'same-origin' })
            .then((res) => (res.ok ? res.json() : null))
            .then((cfg) => {
                if (!cfg || !cfg.lan) return;
                const el = document.getElementById('pairing-code');
                if (!el) return;
                el.classList.remove('hidden');
                el.textContent = cfg.pairing_code
                    ? ('LAN PAIRING CODE // ' + cfg.pairing_code)
                    : 'LAN MODE // pairing required';
            })
            .catch(() => { /* not served by the WebSocket server */ });
    }

    if (typeof document !== 'undefined') {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => { loadPairingInfo(); LocalNet.connect().catch(() => {}); });
        } else {
            loadPairingInfo();
            LocalNet.connect().catch(() => {});
        }
    }
})(typeof window !== 'undefined' ? window : globalThis);
