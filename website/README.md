# Vocanaut website — static source and deployment

The product site is a zero-dependency static website. The Russian and English pages are generated from a shared accessible template and translated content. No backend, external API key, CDN, runtime framework or LLM is required.

## Build and preview

From the repository root:

```powershell
node website/build.mjs
node website/check.mjs
python -m http.server 8769 --bind 127.0.0.1 --directory docs
```

Open `http://127.0.0.1:8769/` (RU) or `http://127.0.0.1:8769/en/` (EN). GitHub Pages serves the exact committed `docs/` tree; all assets and language links use relative paths compatible with `/Vocanaut/`. Existing `?lang=ru` links work; `?lang=en` redirects to the static EN page. The site also exposes real language links and meaningful content without JavaScript.

- `website/content.mjs`: localized public copy and interaction state, link inventory.
- `website/build.mjs`: static HTML and bilingual sitemap generation.
- `docs/assets/site.css`: design system, responsive layout and motion.
- `docs/assets/site.js`: accessible gallery/dialog, example agent stages, knowledge, workflow, architecture selection and motion toggle.
- `website/generate-assets.py`: optional Pillow-based regeneration of exact branded artwork, responsive WebP, icon derivatives and social preview. Uses the checked-in original supplied icon and safe native screenshots. Never uses private databases or generates false product UI.

Rebuild both pages after any content or template edit. The build requires Node.js; it needs no npm dependency install. Regenerate assets only when needed with `python website/generate-assets.py` (Pillow required).

## Release and privacy gates

The marketing site is prepared for the intended launch positioning, including configurable autonomous workflows. Before production publication, re-check the actual release assets and availability of all advertised operations against the final product version, especially any full-automation capabilities and external integrations. Do not make unverified claims in a deployed page. Current-source architecture, controls and limits are documented in `docs/architecture.md`, `docs/data-integrations.md`, `PRIVACY.md`, `SECURITY.md` and `ROADMAP.md`.

Use only anonymized synthetic examples; do not ship the actual personal database, credentials, account history, NDA numbers or private screenshots. Never change the noncommercial license or application code as part of the website.

The GitHub Pages workflow publishes only from `main`. The feature branch / draft PR must not be merged or deployed before the author's explicit final visual approval. Check both languages, every interactive control, focus, Escape, reduced motion, responsive sizes, broken links, console, contrast and actual screenshots. Run Lighthouse/axe where the local HTTP environment permits; record real measurements and blockers.
