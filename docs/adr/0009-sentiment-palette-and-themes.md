# 0009 — Blue/orange sentiment colours on warm neutrals, light and dark

**Status:** Accepted (2026-12-14).

## Context

The first UI was dark graphite with green/red verdicts and an amber accent. Two problems:
green/red failed a colour-vision check (ΔE 5.0 under deuteranopia, below the 8 target of
the dataviz validator), and an all-dark screen did not suit a product about people's words.
The owner also asked for both light and dark themes.

## Decision

- **Recommended = blue, not recommended = orange.** It is Steam's own review-score
  convention and passes the validator in both themes (ΔE ≈ 26 light, ≈ 25 dark).
  Light `#2563c9` / `#d9622b`, dark `#5b9bf0` / `#e5763a`.
- **These two hues mean sentiment and nothing else.** Buttons, the F1 line, the champion
  dot and selection use the ink colour of the ramp.
- **Warm paper neutrals** (`#f7f5f1` page in light, `#161513` in dark), defined once as CSS
  variables in `web/src/app/globals.css`.
- **Theme follows the OS**, a three-way toggle (light, dark, system) overrides it and is kept
  in `localStorage`; an inline script in `<head>` applies it before first paint.

## Consequences

- Charts encode sentiment as split bars (blue base, orange top); every verdict also carries
  a text label, so colour is never the only cue.
- The theme choice is per browser, not per account; the server always renders the system
  theme first.
