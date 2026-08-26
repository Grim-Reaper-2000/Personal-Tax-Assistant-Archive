# Agent Josh web experience

This directory contains the standalone responsive web surface:

- `index.html` is the cinematic landing experience.
- `app.html` is the responsive Agent Josh conversation surface.
- `assets/maritime-fog-hero.png` is the original cinematic fog-and-water background.
- `landing.css` adds moving fog, water reflections, grain, and the Orange title reveal, so the experience remains complete without video.
- `landing.js` generates a gentle, non-repeating sea sound with the Web Audio API. Sound is on by default where browser autoplay rules permit and otherwise begins with the first pointer or keyboard interaction; no stock audio file is required.
- The landing sequence asks for a commander name, keeps it locally in the browser, and carries it into the conversation labels.
- On entry, the welcome text dissolves into the fog first; the maritime scene then fades away as the responsive workspace comes into focus.
- `app.js` connects to the existing shared Agent Josh `/health` and `/chat` endpoints. Human messages are labelled with the chosen `Commander` name and AI replies are labelled `Agent Josh`.
- The first visit opens a six-part setup mission for Commander identity, inference readiness, ONESOURCE environments, solution-to-environment routing, HighQ, and a final readiness review. The same experience remains available from **Settings**.
- Connection credentials are posted directly to the Agent Josh service and cleared from the page after saving. Browser storage contains only the Commander display name, an optional developer service override, and a non-secret first-run dismissal flag.

## Preview locally

From the repository root, serve the workspace on a local port:

```powershell
python -m http.server 4173
```

Open `http://localhost:4173/web/`. The Agent Josh backend remains a separate process at `http://localhost:8000` by default. Add `?setup=1` to `app.html` to force the first-run mission to open during review. Developers can use the existing `?api=` query override when the service runs elsewhere; the address is intentionally not exposed as an end-user setting.

The web wizard consumes the current sanitized `/tenants`, `/tenants/test`, named product-routing, and `/health` contracts. The ONESOURCE step tests only whether a tenant credential connects; it does not ask users to declare product entitlements. The Routing step shows the supported solution catalogue and maps each solution directly to a named environment, with the workspace default used only as a fallback. Its intelligence step uses `/inference/settings` and `/inference/test` to configure Open Arena, OpenAI, Anthropic, or another OpenAI-compatible API. Open Arena asks for its bearer token and workflow ID; compatible APIs ask for their name, API base address, bearer/API key, and model. Credentials are remembered in Agent Josh’s per-user service configuration, cleared from the page after submission, and never written to browser storage. An environment-level `LLM_PROVIDER` remains an installation lock and prevents the web surface from switching to an unapproved provider.

## Add the Thames fog video

Place the clip at:

```text
web/assets/thames-fog.mp4
```

No code change is required. The landing page checks for that file, plays it muted and inline when available, and automatically retains the CSS atmosphere beneath it. Keep a web-friendly H.264 MP4 version for broad browser support. Reduced-motion users always receive the static fallback.

The checked-in experience contains no copied site source, page composition, or third-party visual assets. The maritime background was generated specifically for this project from the original Thames-in-heavy-fog brief and contains no text, logos, identifiable people, or third-party marks. The Thomson Reuters logo is the official white SVG supplied by the internal TR brand skill.
