# Agent Josh web experience

This directory contains the public cinematic entry experience and authenticated workspace experience for Agent Josh.

- `index.html` is the cinematic landing experience served at `/` by the authoritative Python `WebsiteHost`. Its first viewport states the broader business story without assuming firm/client mode.
- `assets/maritime-fog-hero.png` is the generated cinematic fog-and-water fallback background.
- `landing.css` provides the atmospheric fog, water, grain, reflection, mobile/coarse-pointer layout, safe-area handling, focus treatment and reduced-motion behaviour.
- `landing.js` provides pointer parallax, optional generated sea ambience, optional Thames video detection, and the controlled transition into backend-owned `/app` routing.
- `workspaces.html` is the primary authenticated business entry. It lists persisted workspaces, creates firm-engagement and corporate internal-tax-function contexts, and switches the server-owned active configuration without treating Client as universal.
- `client-onboarding.html`, `product.css` and `product.js` provide the live firm-engagement Client onboarding child flow. It begins empty and shows no client, readiness claim or workflow result until Companies House and HighQ return verified data.
- `josh.html` is reserved for the explicitly isolated Acme rehearsal at `/app/rehearsal/acme`; it is not the live workspace and cannot be served by a production cockpit composition.
- The local rehearsal path is `/` -> completed `/app/onboarding` setup review -> `/app/workspaces` -> workspace-scoped `/app/administration` -> `/app/rehearsal/acme`. The persistent workspace switcher remains available in Settings and the cockpit.
- Operational settings dispatch through `WorkspaceScopedSettingsTransport`; credentials remain write-only and receive workspace-scoped secret references, while non-secret configuration is versioned independently for each workspace.
- Corporate workspace configuration is implemented for intelligence, connections, tenants, routes and permissions. The Skills panel truthfully reports that no corporate business skills are implemented yet.
- Rehearsal configuration uses the real `SettingsService` and `AdministrationService` against process-local configuration, secrets, connection tests and activity. Those adapters make the controls interactive without durable storage, network calls or external writes.
- Enter fades the Agent Josh title while retaining the maritime scene. Authenticated returning users receive the backend-exposed Commander welcome and continue to Workspaces. First-time users enter a Commander presentation name through the existing CSRF-protected `profile.update` operation, then transition to the server-owned configuration review at `/app/onboarding?first_run=1`.
- Once inside Agent Josh, the brand and the explicit **Return to landing** navigation item reopen the cinematic landing page without changing setup state. Returning users still skip configuration.
- The public landing does **not** persist identity, provider data, backend addresses, credentials, conversation history or business context in browser storage.
- The Commander name is presentation-only and never grants permission. Identity, readiness and setup remain authenticated and backend-derived; the public page never invents or duplicates onboarding state.
- The old standalone `app.html` / `app.js` direct-chat client is intentionally not part of this surface. Authenticated product routes stay behind `WebsiteHost` and the Prompt 2 session/authorisation/CSRF contract.

## Host integration

Run the authoritative Agent Josh website host rather than serving this directory as an independent application. The host serves only the allowlisted public landing assets and keeps `/app/*` protected.

The optional Thames fog video may be placed at:

```text
web/assets/thames-fog.mp4
```

The landing checks for that file with a bounded `HEAD` request, plays it muted and inline when available, and retains the generated fallback underneath it. Reduced-motion users do not load the motion video.

## Typography

The stylesheet uses an installed Clario face when available and otherwise falls back to Arial. The clean-room repository does not contain licensed Clario font files; approved deployments may supply them through the brand asset pipeline.

The checked-in experience contains no copied site source, page composition, or third-party visual assets. The maritime fallback was generated specifically for this project and contains no text, logos, identifiable people, or third-party marks.
