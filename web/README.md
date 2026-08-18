# Agent Josh web experience

This directory contains the standalone responsive web surface:

- `index.html` is the cinematic landing experience.
- `app.html` is the responsive Agent Josh conversation surface.
- `assets/maritime-fog-hero.png` is the original cinematic fog-and-water background.
- `landing.css` adds moving fog, water reflections, grain, and the Orange title reveal, so the experience remains complete without video.
- `landing.js` generates a gentle, non-repeating sea sound with the Web Audio API. Sound is on by default where browser autoplay rules permit and otherwise begins with the first pointer or keyboard interaction; no stock audio file is required.
- The landing sequence asks for an agent name, keeps it locally in the browser, and carries it into the conversation labels.
- On entry, the welcome text dissolves into the fog first; the maritime scene then fades away as the responsive workspace comes into focus.
- `app.js` connects to the existing shared Agent Josh `/health` and `/chat` endpoints. User messages are labelled with the chosen agent name and replies are labelled `Agent Josh`.

## Preview locally

From the repository root, serve the workspace on a local port:

```powershell
python -m http.server 4173
```

Open `http://localhost:4173/web/`. The Agent Josh backend remains a separate process at `http://localhost:8000` by default. The app's **Connection settings** control can point to another local service address.

## Add the Thames fog video

Place the clip at:

```text
web/assets/thames-fog.mp4
```

No code change is required. The landing page checks for that file, plays it muted and inline when available, and automatically retains the CSS atmosphere beneath it. Keep a web-friendly H.264 MP4 version for broad browser support. Reduced-motion users always receive the static fallback.

The checked-in experience contains no copied site source, page composition, or third-party visual assets. The maritime background was generated specifically for this project and contains no text, logos, identifiable people, or third-party marks.
