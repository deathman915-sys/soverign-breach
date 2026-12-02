# Google Labs Stitch x Sovereign Breach — Measured UI Fit Report

**Lane:** C (research only — no game-code edits)
**Target:** `D:\pyth\onlink_clone` (branch `prototyping`)
**Report written:** 2026-12-02 23:39 NZDT (measured system clock; start of lane 23:35:49 +13:00)
**Method:** live `web_fetch` of Google-owned pages + local filesystem/keychain forensics + local test gate execution. No Stitch feature is described below that was not read in a fetched source; everything else is marked **NOT ESTABLISHED**.
**Baseline measured during this lane:** `python -m pytest tests/test_web_assets_offline.py tests/test_record_ui.py -q` -> **21 passed** (run with `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider` so the audit wrote nothing into the repo tree).

---

## 0. Verdict (five lines)

1. Stitch is real and is what the Architect thinks it is: a Google Labs experiment (Gemini 2.5 Pro at launch) that turns a text prompt or an image/wireframe into UI designs **and front-end code**, with Figma paste-out — but it is a **browser session behind a Google sign-in**, not a local tool.
2. It is **installed on this machine** as a Chrome "install as app" shortcut (app id `lddnimjipbbddlhlepklhhnneknkjcie`, origin `stitch.google.com`, installed today 2026-12-02 21:46 NZDT) — and it has **no local binary, no local model, no offline path**.
3. The hard blocker is not the UI, it is the **hand-off**: every text fetch of the app returns only an SPA title shell, so an autonomous agent can neither drive Stitch nor read its output; a human must generate, download/paste, and hand the text over.
4. Fit is **real but narrow**: Stitch is useful as a *visual reference generator for the chrome-level screens* (login, HUD, taskbar) and for restyling the Python-rendered server screens — it is **not** a drop-in restyler, because this repo's screens are server-side f-strings injected with `innerHTML`, and a static gate forbids every remote asset.
5. Recommended: use Stitch to produce **one self-contained HTML reference per screen**, transcribe CSS into the single palette authority and markup into `ScreenHTMLBuilder`, and gate with `pytest` + `scripts/ui_smoke.py`. **Do not** paste a Stitch export into the repo, and do not start with the record dossier or the Leaflet map.

---

## 1. What Stitch is and what it produces (sourced)

All claims below come from Google's own announcement, fetched successfully from this machine. Citation table first, then the substance.

| # | Claim | Source | Retrieval |
|---|-------|--------|-----------|
| S1 | Stitch is a new experiment from Google Labs that turns prompt and image inputs into complex UI designs and **frontend code** in minutes | [developers.googleblog.com — "From idea to app: Introducing Stitch"](https://developers.googleblog.com/en/stitch-a-new-way-to-design-uis/) (MAY 20, 2025, Vincent Nallatamby / Arnaud Benard / Sam El-Husseini) | **Full body read** (HTTP 200) |
| S2 | It leverages the multimodal capabilities of **Gemini 2.5 Pro** | same post | full body |
| S3 | **Generate UI from natural language** — describe color palettes or desired UX in plain English | same post | full body |
| S4 | **Generate UI from images or wireframes** — whiteboard sketch, screenshot, rough wireframe | same post | full body |
| S5 | **Rapid iteration / multiple variants** — experiment with layouts, components, styles | same post | full body |
| S6 | **Paste to Figma** — generated design pasted into Figma for further refinement | same post | full body |
| S7 | **Export front-end code** — "Stitch generates clean, functional front-end code based on your design" | same post | full body |
| S8 | The product surface is a website: `stitch.withgoogle.com` | same post | full body |
| S9 | As of 2026-12-02 that URL redirects cross-origin to `https://stitch.google.com`, which returns HTTP 200 titled **"Stitch - Design with AI"** and **no server-rendered body** | measured `web_fetch` | direct observation |
| S10 | A successor/companion product exists: **"Introducing Stitch Loop: A new way to build and evolve products"**, published 2026-11-18 | [Google Labs RSS feed](https://blog.google/innovation-and-ai/models-and-research/google-labs/rss/) item -> [article](https://blog.google/innovation-and-ai/models-and-research/google-labs/stitch-loop/) | RSS item read; **article body NOT retrievable** (see §2) |
| S11 | RSS description, verbatim: "Stitch Loop is an always-on product agent from Google Labs that works non-stop to help lean teams build better products." | same RSS feed | full description text |

What that adds up to, in plain terms: **text/image in -> UI design + code out, with a Figma bridge**. The announcement positions it as closing the design/development hand-off gap, explicitly for designers and developers working together.

### 1.1 What the sources do **not** say (and therefore what this report will not claim)

The announcement names "front-end code", "clean, functional front-end code" — and **never names the output stack**. It does not say HTML/CSS, does not say React, does not say Tailwind, does not say whether the export is a single file, a ZIP, or a copy-to-clipboard payload. Any report that asserts "Stitch outputs plain HTML/CSS" is asserting something Google's own announcement does not state.

This matters enormously for this repo, so it is treated as the **first thing to measure** on the first real export (§7 step 4), not as an assumption.

### 1.2 Web reachability from this machine

The web **is** reachable: `developers.googleblog.com` returned HTTP 200 with full body; `blog.google` returned HTTP 200 but only the `<title>` (its article bodies are not served to this fetcher); search engines (DuckDuckGo lite) returned a bot-challenge page; `support.google.com/stitch` silently redirects to the generic help root. So this is **not** an offline-machine case — it is a *JS-rendered-content* case, which is itself the decisive automation fact (§3).

---

## 2. What I could not establish from Google sources

Recorded explicitly so no downstream lane inherits a guess as fact.

| # | Open question | Why it stayed open | Consequence for this repo |
|---|---|---|---|
| U1 | Stitch's actual export format (HTML+CSS vs React/Tailwind/JSX) | The only Google page read in full (S1) does not name the stack | Must be measured on first export; if it emits Tailwind/React, only the CSS is reusable here |
| U2 | Stitch Loop's feature set, pricing, or whether it touches local code | `blog.google/.../stitch-loop/` returned HTTP 200 with **title only**; `?hl=en` and `/amp/` variants identical. A developers-blog slug guess 404'd | Ignore Stitch Loop entirely for planning until its body is readable |
| U3 | Quota / rate limits / paid tier requirements | Not on the announcement page; help centre has no Stitch article reachable | Assume each generation is a metered cloud call |
| U4 | Terms of service / licensing of generated markup | No terms page fetched (app is a login-walled SPA; docs not published) | Treat output as *design reference*, re-express by hand (§8 R1) |
| U5 | Region / age gating | Not stated on the fetched page | Unknown; the app is installed and reachable from here |
| U6 | Whether Stitch has any API or CLI | No mention anywhere fetched | **Assume none** — plan for a human-in-the-loop export |
| U7 | Whether the installed app currently loads for this Chrome profile | Would require launching the GUI and logging in; out of scope for a read-only lane | The shortcut and origin are proven; the signed-in session is not |

---

## 3. Local installation evidence (measured, not guessed)

The Architect's belief that Stitch "is installed as a Chrome app" is **correct**. Exact findings:

| Artifact | Measured value |
|---|---|
| Start Menu shortcut | `C:\Users\death\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Chrome Apps\Stitch.lnk` |
| Shortcut target | `C:\Program Files\Google\Chrome\Application\chrome_proxy.exe` |
| Shortcut arguments | ` --profile-directory=Default --app-id=lddnimjipbbddlhlepklhhnneknkjcie` (note the leading space, as stored) |
| Working directory | `C:\Program Files\Google\Chrome\Application` |
| Icon | `...\User Data\Default\Web Applications\_crx_lddnimjipbbddlhlepklhhnneknkjcie\Stitch.ico,0` |
| Web-app resource dir | `%LOCALAPPDATA%\Google\Chrome\User Data\Default\Web Applications\_crx_lddnimjipbbddlhlepklhhnneknkjcie\` containing **only** `Stitch.ico` (197,920 bytes) and `Stitch.ico.md5` (16 bytes) |
| Install timestamp | Preferences entry `"lddnimjipbbddlhlepklhhnneknkjcie":{"install_source":0,"install_timestamp":"13440674769637499"}` -> **2026-12-02T08:46:09Z UTC** = **2026-12-02 21:46 NZDT** (installed ~1 h 50 m before this report) |
| App origin | Preferences strings carry `stitch.google.com:443`; no `stitch.withgoogle.com` app origin appears (consistent with the measured redirect in S9) |
| Chrome build | `158.0.8127.89`, `C:\Program Files\Google\Chrome\Application\chrome.exe` present |
| Google account in profile | `"account_info"` appears **once** in `Default\Preferences` (count only — identity was deliberately not read) |

Search method: `fd -i stitch` over `%LOCALAPPDATA%\Google\Chrome\User Data` and both Start Menu trees, plus `rg` over `Default\Preferences`. Nothing else Stitch-related exists on disk.

**What this proves and what it does not.** It proves a *packaged website shortcut*: packaged Chrome web apps are an id + icon + URL record, launched through `chrome_proxy.exe --app-id=...`. The entire local footprint of Stitch is a 197 KB icon. There is **no Stitch binary, no model weights, no cache of a generated project, and no offline capability**. Every generation is a network call to Google.

---

## 4. Prerequisites, and what an autonomous agent CANNOT do

### 4.1 Prerequisites (measured or directly implied by the installed artifact)

1. A **Google account signed in** to the Chrome profile (measured: one `account_info` entry) — Stitch is a Google Labs web experiment.
2. **Google Chrome** (measured: 158.0.8127.89) and a real GUI session; the shortcut is `chrome_proxy.exe --app-id=...`, i.e. it opens a Chrome app window.
3. **Network access to `stitch.google.com`** (measured reachable today, HTTP 200). Offline = the tool does not exist.
4. **An interactive generation + export step**: prompt (or image upload), pick a variant, then Figma-paste and/or code-export (S6/S7). Both are UI actions.

### 4.2 What cannot be automated by an agent (each tied to an observation)

| # | Cannot do | Evidence |
|---|---|---|
| A1 | **Authenticate** | Google sign-in is interactive; no credential material is in scope for an agent, and the profile's session belongs to the Architect |
| A2 | **Read the app's UI state** | Every text fetch returns a shell: `https://stitch.google.com/` -> HTTP 200 body = only `Stitch - Design with AI`; `/faq` -> same shell. The product is client-rendered JS, so a non-GUI agent sees nothing |
| A3 | **Click through the app** | Would require driving the Architect's live foreground Chrome window via `cua-driver`; generation itself is a cloud call with unknown latency/quota (U3), and the result lands in the app's own project list, not on disk |
| A4 | **Fetch the artifact deterministically** | No API/CLI was found or documented (U6). The code export must be downloaded or copied by a human, then handed to the agent as text/files |
| A5 | **Certify provenance/licence** | Terms not published in any page fetched (U4) — an agent cannot assert the generated markup is safe to vendor |
| A6 | **Reproduce a run** | Stitch is generative; the same prompt is not guaranteed to yield the same markup, so it cannot sit inside an automated CI loop |

**Net effect:** Stitch is a **human-in-the-loop design instrument**. The agent's role starts *after* the export exists as text. Any workflow that pretends otherwise is fiction.

---

## 5. Repo constraints that decide the fit (measured, with file:line)

This is the part that turns "could be nice" into a verdict.

| # | Constraint | Evidence | Consequence for Stitch output |
|---|---|---|---|
| C1 | **No remote assets, statically enforced** | `tests/test_web_assets_offline.py:35-38` fails on any `src=`/`href=` matching `https?://` in `index.html`; `:26` bans `unpkg.com`, `basemaps.cartocdn.com`, `pravatar.cc`, `cdn.jsdelivr.net`, `cdnjs.cloudflare.com`; `:45-61` walks every `.js/.html/.css` outside `vendor/` and fails on those hosts | A typical generated page that links Google Fonts / Tailwind CDN / an icon pack turns the suite **red on the first line**. Vendoring or inlining is mandatory |
| C2 | **The shell loads files directly — no build step** | `web/index.html:7-10` (vendored Leaflet CSS/JS + `/eel.js` + `css/style.css`), `:316-318` (`libopenmpt.js`, `chiptune2.js`, `js/os.js`) | No bundler, no transpiler. Only plain CSS/JS that a browser can consume as-is is admissible |
| C3 | **Two competing palettes; the inline one wins** | `web/index.html:11-17` defines an inline `:root` **after** the `style.css` link at `:10`; `web/css/style.css:6-18` defines a second `:root`. Colours disagree: `--cyan` is `#66ccff` inline vs `#00aaff` in CSS; `--p-blue` `#0000ff` vs `#0044bb`; `--green` `#00ff00` vs `#00ff66`; `--red` `#ff3333` vs `#ff3300`; `--text-dim` `#999999` vs `#88aacc` | Same specificity, later document order wins -> **the `style.css` values for every shared key are dead**. A Stitch palette written into `style.css` alone would silently do nothing. Fix the authority before any restyle |
| C4 | **Remote screens are Python-rendered HTML strings** | `core/remote_controller.py:22` `class ScreenHTMLBuilder` (16 static builders, `:26`-`:471`); all 17 screen renderers return `"html": html` (grep `"html": html` -> 17 hits, e.g. `:559-589`, `:667-697`) | Stitch markup for a server screen must be **transcribed into Python f-strings**, inside `escape()`-based builders — not saved as an `.html` file |
| C5 | **The client injects that string with `innerHTML`** | `web/js/os.js:728`: `if (s.html) content.innerHTML = s.html;` | `innerHTML` **never executes injected `<script>`** (the project already paid for this: `tests/test_record_ui.py:98-116`). Only handler *attributes* (`onclick=`) work |
| C6 | **The record payload contract** | `core/remote_controller.py:549-589` puts `recordbank` in the payload; `web/js/os.js:728` must keep `window._recordData = s.recordbank`; `tests/test_web_assets_offline.py:92-96` asserts both | Any dossier restyle keeps the payload hand-off and that exact client assignment |
| C7 | **Markup contracts on the record screen** | `tests/test_record_ui.py:91-96` requires `onclick="viewRecord(0` and `(1`; `:113` forbids `window._recordData` in the HTML; `:126-140` calls `ScreenHTMLBuilder.build_record_screen_html(...)` directly | The builder's **signature** and click-handler shape are frozen. Cosmetics are free; structure is not |
| C8 | **Map contract** | `tests/test_web_assets_offline.py:81-96`: `countries.geojson` present and used, **no `tileLayer(`**, `L.geoJSON(` present, `function recordIdenticon` present, `data:image/svg+xml` present | A Stitch map panel is admissible as *chrome around* the Leaflet canvas; the basemap renderer itself is off-limits |
| C9 | **The rig pins the asset list it verifies** | `scripts/ui_smoke.py:46-62` `SCRIPTS` fetches a fixed list (`/css/style.css`, `/js/os.js`, `/countries.geojson`, vendored Leaflet, `serenity.s3m`) and records status+bytes | Adding a new stylesheet/script means editing the rig too, or the new asset ships unverified |
| C10 | **Measured rig blind spot** | `scripts/ui_smoke.py:365-369` measures `document.getElementById('remote-view')`, but `#remote-view` exists only in `web/js/main.js:10`, a module `web/index.html` never loads; the live remote panel is `#remote-content` (`web/js/os.js:724`) | That phase reports `0` **whether or not** the screen rendered. Do not treat `remote_view_children` as evidence; the `.record-entry` / `#record-detail img` phases (`ui_smoke.py:410-425`, `:453-456`) are the real proof |

Baseline gate run during this lane (read-only, no cache written):

```
$env:PYTHONDONTWRITEBYTECODE='1'; python -m pytest tests/test_web_assets_offline.py tests/test_record_ui.py -q -p no:cacheprovider
.....................                                                    [100%]
# => 21 passed
```

---

## 6. Fit / gap analysis: Stitch's output vs this repo

| Capability needed here | What Stitch offers (sourced) | Repo reality | Verdict |
|---|---|---|---|
| Whole-screen visual composition for a dark terminal OS | Text->UI generation + variants (S1, S3, S5) | Hand-authored inline CSS in `index.html:11-201` + 162-line `style.css` | **Good fit** for *ideas*: fastest way to see 3 layout variants of a screen nobody has time to mock up |
| Server-screen markup | Code export (S7) | Python f-strings, `escape()`, 17 builders (`remote_controller.py:22-471`) | **Transcription required.** Stitch emits a page; the repo needs a fragment inside a Python string with escaped data |
| CSS artists | "Clean, functional front-end code" (S7) | `style.css` is tiny and already token-driven | **Best real payoff**: lift the colour/spacing/typography decisions, drop the framework |
| Framework-free output | **NOT ESTABLISHED** (U1) | No build step (C2), no npm, no bundler | **Conditional.** If the export is Tailwind/React, only the CSS survives the filter |
| Offline determinism | Not offered (cloud app, §4) | Static gate forbids remote assets (C1) | **Gap:** every asset must be re-vendored/inlined by hand |
| Component interactivity | Not documented for exports | `onclick` attributes only; no framework (C5) | **Gap:** Stitch's JS (if any) is inert under `innerHTML`; handlers must be re-wired to existing globals (`remoteNavigate`, `viewRecord`, ...) |
| Iteration speed | Variants in minutes (S5) | Run app -> open screen -> rig -> screenshot | **Win:** Stitch explores layout faster than the local render loop |
| Aesthetic identity (2010 Uplink-style cyber-terminal) | Generic by default; theming via prompt (S3) | Deliberate 9-11 px uppercase letter-spaced monospace, hairline borders, scanline overlay (`index.html:176-181`) | **Risk:** drift toward modern SaaS idiom (§8 R3) |

**Bottom line:** Stitch addresses the *design-understanding* half of the problem (what should this screen look like) very well, and the *implementation* half almost not at all. The value is captured only if an agent does the transcription step deliberately — which is exactly what the repo's own architecture already invites, because `ScreenHTMLBuilder` concentrates the markup in one Python file.

---

## 7. Recommended workflow (numbered, concrete)

### Step 0 — Baseline before touching anything

```powershell
cd D:\pyth\onlink_clone
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest tests/test_web_assets_offline.py tests/test_record_ui.py -q -p no:cacheprovider   # expect 21 passed (measured)
python -m pytest -q                                                                                 # full suite baseline
python scripts/ui_smoke.py --port 8765 --cdp-port 9333
# then read %TEMP%\sb_ui_smoke\report.json: errors_count must be 0, page_console must hold no EXCEPTION lines
```

Keep the six PNGs (`01_login.png` … `06_record_detail.png`) as the *before* set. Aesthetic drift is the one failure mode no test catches.

### Step 1 — Fix the palette authority first (one authority, no Stitch involved)

Consolidate `web/index.html:11-17` and `web/css/style.css:6-18` into a single source of truth **before** importing any generated palette (C3). Otherwise every Stitch colour lands in the layer that loses the cascade and the change appears to do nothing — a defect that reads exactly like "the agent's edit failed".

### Step 2 — Screen order (highest payoff, lowest contract risk first)

| Order | Screen | Where it lives | Why this position |
|---|---|---|---|
| **1** | Login screen + HUD + taskbar + start menu | `web/index.html:183-304` (markup), `:11-201` (CSS), `css/style.css` | Pure shell markup, **no Python renderer**, no payload contract; only C1 binds it. Biggest first-impression payoff. |
| **2** | Remote menu / password / file-server / logs / BBS screens | `ScreenHTMLBuilder.build_menu_html` `remote_controller.py:26`, `.build_password_html:39`, `.build_file_server_html:49`, `.build_logs_html:77`, `.build_bbs_html:109` | Server strings with **no markup assertions** beyond C1; low blast radius |
| **3** | Sales / news / rankings / company-info panels | `remote_controller.py:163`, `:308`, `:333`, `:394` | Same class of change, more of them; batch by committee |
| **4** | Record dossier (academic/criminal/social/medical) | `remote_controller.py:411` `build_record_screen_html` | Highest player value **and** densest contract: C6 + C7 + the rig's `record_screen_visual` phase. Do it last, with the rig green beforehand. |
| — | Map app | `web/js/os.js:633-708` | **Not recommended now** — C8 freezes the basemap path; restyle the surrounding panel only, if at all |

### Step 3 — Prompting Stitch (human step; the agent cannot do this — §4)

Prompt for a *reference*, with the repo's facts stated explicitly:

- "Single self-contained HTML file. Inline `<style>` block. **No** external fonts, `<link>`, `<script>`, CDN, or framework."
- Palette and idiom spelled out: pure `#000` background, monospace (Consolas), 9-11 px uppercase labels with `letter-spacing: 1px`, 1 px hairline borders (`#112244` on dark blue `#001133`), cyan `#00aaff` accents, no border radius, no shadows except a faint cyan glow.
- Ask for the *same* screen twice with different layout arrangements (variants, S5) so there is something to choose between.

Do not attempt to reproduce the game in Stitch; ask for the **look of one screen**.

### Step 4 — Hand-off and format measurement (agent, first real export)

The exported code must arrive as **text in chat or a scratch file outside the repo tree**. Then, before any transcription, record the format answer to U1:

> "Does this export contain a framework/Tailwind/React, remote URLs, or `<script>` blocks?"

Whatever it contains decides the salvage rate: plain CSS + plain markup transcribes ~1:1; Tailwind classes must be expanded into the repo's own CSS; React/JSX is design-only.

### Step 5 — Transcription rules (agent; the actual write)

| Stitch artifact | Lands in | Rules |
|---|---|---|
| Colour/spacing/type decisions | `web/css/style.css` (or the single authority chosen in step 1) | Reuse existing custom properties (`--cyan`, `--text-dim`, `--border`, `--win-bg`); introduce new tokens rather than hex literals |
| Shell markup (login/HUD/taskbar) | `web/index.html` body | Keep every `id` the rig and `os.js` depend on: `#login-screen`, `#login-name`, `#login-code`, `#login-proceed`, `#taskbar`, `#windows-container`, `#hud-top`, `#notif-stack`, `#start-menu` |
| Server-screen markup | Python f-strings in `core/remote_controller.py` | `escape()` every data value; double every literal `{`/`}` in f-strings; keep `class="menu-btn"`, `class="... record-entry"`, `id="record-detail"`, `onclick="viewRecord(i, theme)"`; never add `<script>` |
| Any JS behaviour | Do not port | Only `onclick=` attributes calling existing globals (`remoteNavigate`, `viewRecord`, `serverCopyFile`, …) — C5 |

Forbidden regardless of what Stitch produced (all fail C1): `<link href="http…">`, `<script src="http…">`, `@import url(http…)`, `url(http…)` in CSS, Google Fonts, Tailwind CDN, icon CDNs.

### Step 6 — Verification ladder before any commit

1. **Static gate:** `python -m pytest tests/test_web_assets_offline.py tests/test_record_ui.py -q` -> must stay at **21 passed**.
2. **Full suite:** `python -m pytest -q` -> markup strings are asserted elsewhere in the suite; a shifted string can redden a distant test.
3. **Headless rig:** `python scripts/ui_smoke.py --port 8765 --cdp-port 9333`; then assert in `%TEMP%\sb_ui_smoke\report.json`:
   - `errors_count == 0`;
   - `page_console` contains no `EXCEPTION` line (a broken template literal shows up here, not in pytest);
   - `phases.open_all_apps.data.results[*].window_created == true` for all apps;
   - `phases.record_screen_visual.data.screens[*].record_items` still ~76 per bank (the measured pre-change value) and `detail.is_svg_data_uri == true`;
   - `phases.record_detail_frame.data.detail_text_len > 0`.
   - Do **not** trust `phases.remote_view_dom` (C10).
4. **Visual gate:** compare `01_login.png` … `06_record_detail.png` against the step-0 set. State what changed and why. "It renders" is not "it still looks like Sovereign Breach".
5. **Commit only after 1-4 pass.** One screen per commit, so a regression attributes to a single markup change. If a new CSS/JS file was added, update `scripts/ui_smoke.py:46-62` in the same commit (C9).

### Step 7 — Stop conditions

Abandon the Stitch branch of work if any of these holds: the export is framework-bound beyond CSS salvage; the licence question (U4) cannot be answered from Google's terms; the palette task takes longer to reconcile than hand-editing; or the screenshots read as a *different product* (see R3).

---

## 8. Risks

| # | Risk | Evidence / nature | Mitigation |
|---|---|---|---|
| **R1** | **Licensing / terms of generated markup** | Google Labs experiment terms were **not fetched** (U4). An agent cannot certify provenance | Treat exports as *design reference* and re-express the CSS by hand; do not vendor a wholesale export until the Architect has read the Stitch/Google Labs terms |
| **R2** | **Account + network dependency** | Measured: app is `chrome_proxy.exe --app-id=…` pointing at `stitch.google.com`; one Google account in the profile; zero local binary | Never place Stitch in a CI or build path. It is a design-time, online-only instrument |
| **R3** | **Aesthetic drift** | Repo identity is deliberate 2010-cyber-terminal (`index.html:176-181` scanlines, uppercase 9-11 px labels, hairline borders). Stitch's default idiom trends modern product UI | Prompt with hard constraints (step 3); keep the existing tokens; enforce the screenshot gate (step 6.4). Drift is the *expected* failure, not the unlikely one |
| **R4** | **Agent cannot click through the app** | Measured: every fetch returns the SPA shell only (A2, A3) | Human generates + exports; agent transcribes. Budget the Architect's clicks into the workflow instead of pretending they can be automated |
| **R5** | **Remote assets sneak in** | C1 is a static gate and will fire — but only if someone remembers to run it before commit | Step 6.1 first, every time; eyeball the diff for `http` literals |
| **R6** | **Dual-palette silent no-op** | C3: inline `:root` overrides `style.css` `:root` for every shared key | Step 1 consolidation, done once, before any theming |
| **R7** | **Python string hazards** | f-string braces in generated CSS/markup must be doubled; record names already go through `escape()` (`remote_controller.py:424`) | Transcribe deliberately, then let the 21-test gate prove the builders still produce valid strings |
| **R8** | **Rig blindness mistaken for green** | C10: `remote-view` phase is structurally always 0 | Rely on `.record-entry` / `#record-detail img` phases; consider fixing `ui_smoke.py:365-369` to `#remote-content` |
| **R9** | **Non-determinism / unknown quota** | Generative cloud call; limits unknown (U3) | Never promise a reproducible screenshot from a Stitch run; store the chosen export text alongside the commit message if it must be revisited |

---

## 9. What I could NOT verify (honest ledger)

1. **Stitch's export stack** — the only Google page read in full never names it (U1). Do not plan around "it emits plain HTML/CSS" until one export is inspected.
2. **Stitch Loop's capabilities** — the article body was unreadable through this fetcher (title only, all URL variants); I know only the RSS one-liner quoted in S11.
3. **Quota, pricing, region/age gating, account tier** (U3, U5).
4. **Terms/licensing of generated markup** (U4).
5. **Whether the installed app loads for this profile** — would need a GUI login session (U7).
6. **Whether Stitch output contains external assets** — must be measured on the first real export.
7. **I did not run `scripts/ui_smoke.py` this lane** (it boots the Eel server plus headless Chrome; the research mandate did not require it and AGENTS.md budgets such rigs). The measured baseline is the **static gates only: 21 passed**. The rig numbers quoted in step 6.3 (12/12 windows, ~76 records/bank) come from the project's own 2026-12-02 diary record, not from a run in this lane.
8. **Search engines were unusable** (bot challenge), so discovery relied on Google's own RSS feed + direct URL fetches. There may be Google pages about Stitch I never saw.

---

## 10. Appendix — sources, commands, evidence index

### Citations
- [From idea to app: Introducing Stitch, a new way to design UIs — Google Developers Blog, 2025-05-20](https://developers.googleblog.com/en/stitch-a-new-way-to-design-uis/) (full body read)
- [Google Labs RSS feed (items through 2026-11-24)](https://blog.google/innovation-and-ai/models-and-research/google-labs/rss/) (Stitch Loop item, 2026-11-18)
- [Introducing Stitch Loop (article body not retrievable)](https://blog.google/innovation-and-ai/models-and-research/google-labs/stitch-loop/)
- [Stitch app](https://stitch.google.com/) (HTTP 200, SPA shell; `<title>Stitch - Design with AI</title>`)
- [Legacy app URL](https://stitch.withgoogle.com/) (cross-origin redirect -> `stitch.google.com`)

### Local commands used
```powershell
# app forensics
fd -i stitch "$env:LOCALAPPDATA\Google\Chrome\User Data"
fd -i stitch "$env:APPDATA\Microsoft\Windows\Start Menu"
$s = New-Object -ComObject WScript.Shell; $s.CreateShortcut("...\Chrome Apps\Stitch.lnk")
rg -i -o -m 10 'stitch.{0,90}' "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Preferences"
[DateTime]::FromFileTimeUtc(13440674769637499 * 10).ToString("o")   # -> 2026-12-02T08:46:09Z

# static gates (wrote nothing into the tree)
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest tests/test_web_assets_offline.py tests/test_record_ui.py -q -p no:cacheprovider
```

### Evidence index (file:line)
- Shell markup/CSS: `web/index.html:11-17` (inline `:root`), `:176-181` (scanlines), `:183-304` (login), `:206-253` (HUD/taskbar), `:316-318` (script tags)
- Palette duplication: `web/css/style.css:6-18`
- Screen builders: `core/remote_controller.py:22`, `:26`, `:39`, `:49`, `:77`, `:109`, `:163`, `:308`, `:333`, `:394`, `:411`
- Payload/route: `core/remote_controller.py:504` (`get_screen_data`), `:549` (`_render_record_bank`), `:823` (`get_remote_state`)
- Client injection + record hand-off: `web/js/os.js:575` (`renderApp`), `:712` (`renderRemote`), `:721` (`refreshRemote`), `:724`, `:728`
- Static offline gate: `tests/test_web_assets_offline.py:26`, `:35-38`, `:45-61`, `:81-96`
- Record contracts: `tests/test_record_ui.py:91-96`, `:98-116`, `:126-140`
- Rig: `scripts/ui_smoke.py:46-62`, `:365-369`, `:410-425`, `:453-456`

---

### Concurrent-modification note (measured)

`core/` was **being edited by another lane while this report was written**: `core/mission_engine.py` 23:38:55, `core/record_bank.py` 23:38:55, `core/remote_controller.py` **23:39:43** (local). Every anchor above was therefore re-verified *after* that write: `class ScreenHTMLBuilder` stayed at `:22`, `build_record_screen_html` at `:411`, `escape(r["name"])` at `:424`, and the `"html": html` count stayed at 17 — but `_render_menu_screen` moved `665 -> 667` and `get_remote_state` moved `821 -> 823`. **Cite these anchors by symbol, not by line number**, until that lane lands. The `.pytest_cache` in the repo root predates this lane (latest entries 2026-09-11 / 2026-10-03), and the `.pyc` files timestamped 23:40:01 belong to modules the other lane had just modified — they postdate this lane's test run, which used `-p no:cacheprovider` and `PYTHONDONTWRITEBYTECODE=1`.

---

*Report scope: research only. The single file written by this lane is this document; no game code, test, or script was modified, and no git command was run.*
