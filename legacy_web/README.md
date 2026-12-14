# legacy_web

These JavaScript modules were moved out of `web/js/` because `web/index.html`
never loaded them: the live game UI is entirely `web/js/os.js` plus the HTML that
`core/remote_controller.py` builds. They are kept here as reference for features
that may be ported into `os.js` later (finance tabs, mission tabs, LAN view,
remote widgets, the 11k-line detailed world map data). Nothing imports them.
