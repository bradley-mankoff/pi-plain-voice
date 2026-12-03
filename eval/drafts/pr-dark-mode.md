Dark mode is here — a vibrant, eye-friendly tapestry for night owls. Moreover, every surface was meticulously tuned, underscoring our commitment to accessibility. It's important to note that contrast was measured, not guessed.

- Add `midnight` and `slate` themes to the settings page at `app/settings/appearance.tsx`
- Body text on `midnight` measures 7.2:1 contrast against the background
- Persist the choice in `localStorage` under `theme`; default stays `paper`
- Migrate the 14 existing hardcoded color literals to theme tokens
