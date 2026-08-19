# Agent Josh web experience

This directory contains the public cinematic entry experience for the authenticated Agent Josh website.

- `index.html` is the cinematic landing experience served at `/` by the authoritative Python `WebsiteHost`.
- `assets/maritime-fog-hero.png` is the generated cinematic fog-and-water fallback background.
- `landing.css` provides the atmospheric fog, water, grain, reflection, mobile/coarse-pointer layout, safe-area handling, focus treatment and reduced-motion behaviour.
- `landing.js` provides pointer parallax, optional generated sea ambience, optional Thames video detection, and the controlled transition into `/app/onboarding`.
- The public landing does **not** persist identity, provider data, backend addresses, credentials, conversation history or business context in browser storage.
- Identity and setup belong to the authenticated backend-derived onboarding flow; the public page never invents or duplicates onboarding state.
- The old standalone `app.html` / `app.js` direct-chat client is intentionally not part of this surface. Authenticated product routes stay behind `WebsiteHost` and the Prompt 2 session/authorisation/CSRF contract.

## Host integration

Run the authoritative Agent Josh website host rather than serving this directory as an independent application. The host serves only the allowlisted public landing assets and keeps `/app/*` protected.

The optional Thames fog video may be placed at:

```text
web/assets/thames-fog.mp4
```

The landing checks for that file with a bounded `HEAD` request, plays it muted and inline when available, and retains the generated fallback underneath it. Reduced-motion users do not load the motion video.

## Typography

The stylesheet contains the intended Clario font-family declarations but the clean-room repository does not currently contain the referenced licensed Clario font files. Browsers therefore use the declared system fallback. Licensed brand font delivery must be handled explicitly by an approved deployment/design-system asset source rather than copied into this repository implicitly.

The checked-in experience contains no copied site source, page composition, or third-party visual assets. The maritime fallback was generated specifically for this project and contains no text, logos, identifiable people, or third-party marks.
