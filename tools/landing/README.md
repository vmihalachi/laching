# @laching/landing

A desk companion's landing page as Vite plugins: every home page rendered from one template per language, the
hand-translated legal pages given canonical and hreflang links, `sitemap.xml`, the Cloudflare `_headers` with a CSP
that hashes the inline scripts, and the social cards and icons rendered from SVG with resvg. The page itself (its
template, script, styles, data and brand) stays the app's; this is the plumbing every Laching app's page repeated.

```ts
import { companionLanding, escapeHtml, scriptJson } from "@laching/landing";
import { defineConfig } from "vite-plus";

const landing = companionLanding({
  root: __dirname,
  siteUrl: "https://example.app",
  appStoreUrl: null, // "coming soon" until the listing is live
  contactEmail: "hello@example.app",
  languages, // { code, path, label, nativeName, ogLocale, aliases?, notFor? }[]
  defaultLanguageCode: "en",
  locales, // code → src/i18n/<code>.json
  placeholders: (key, language, locale) =>
    key === "runtimeJson" ? scriptJson(locale.runtime) : undefined,
  jsonLd: (language, locale) => ({
    "@context": "https://schema.org",
    "@type": "SoftwareApplication" /* … */,
  }),
  og: {
    dir: `${__dirname}/og`,
    iconPath: `${__dirname}/public/favicon.svg`,
    fontFamily: "Fredoka",
    iconBackground: "#FFF8E7",
  },
});

export default defineConfig({ ...landing, fmt: {}, lint: {} });
```

Its `build` holds the pages' inputs and `cssTarget`, `landingCssTarget`: Vite+'s default browsers with Safari and iOS
lowered to 15, so the built media queries keep their `max-width` and `min-width` form instead of `width<=720px`, which
Safari before 16.4 ignores (iPhones on iOS 15 would get the desktop layout), and `modulePreload: { polyfill: false }`:
no `modulepreload` polyfill on any page, whose `fetch()` the CSP's `connect-src 'none'` blocks in Safari before 17 (which
then loads the modules from their script tags). A landing that sets its own `build` spreads `landing.build` into it.

`{{langRedirectScript}}`, on the default language's home page, sends a visitor to the language they last picked: the
code the page's own script saves as `localStorage.lang` when a switcher link (`[data-lang]`) is clicked, matched
exactly, so a saved default language stays. Without one it sends a visitor by their browser's first language (a code,
an alias or the same base), skipping the `notFor` tags.

`{{languageSwitcher}}` as `"menu"` (the default) shows the current language's code in its `<summary>` and names it by
that code first: `aria-label="DE, Sprache: Deutsch"` is the code, the switcher's label (the locale's
`nav.languageLabel`, or `languageSwitcherLabel`) and the native name. The name then holds the words on screen, so a
voice control user can say "click DE" (WCAG 2.5.3, Label in Name).

Every page the kit builds (the home pages, `404.html`, the legal pages and `pages`) gets `themeScript` at the end of
its head, after its `theme-color` metas: before the first paint it sets the theme the page's toggle saved
(`localStorage.theme`, `"light"` or `"dark"`) as `data-theme` on `<html>` and gives every `theme-color` meta the
colour of the one whose `media` selects that theme (for dark, `(prefers-color-scheme: dark)` or
`not (prefers-color-scheme: light)`; a `media` that isn't one such feature is skipped), so choosing dark on a light
system darkens the browser bar on every page, not only on the home page whose own script recolours the metas. The CSP
hashes it like the other inline scripts. A landing whose pages each carry their own inline `<script>` that reads
`localStorage.theme` and sets only `data-theme` (the home pages, `404.html` and the hand-written pages alike) can
delete that copy from every one of them once it is on a kit with `themeScript`: the kit's script does the same and also
sets `theme-color`. `themeScript: false` leaves it out.

The template's `{{key}}` placeholders are the app's own (`placeholders`, asked first), then the generated ones:
`langRedirectScript`, `storeButton`, `storeButtonBig`, `contactEmail`, `legal<Page>Url`, `jsonLd`,
`languageSwitcher` (`"menu"`, `"inline"` or a function), `hreflangLinks`, `ogLocale`, `ogLocaleAlternates`,
`moreFrom`, then the locale's dotted keys. Locale files must share the default's keys. `moreFrom` lists the sibling
apps for a footer: `{ apps: { name, url, tagline?: (locale, language) => string }[], label: (locale, language) =>
string, builtOn?: { url, label: (locale, language) => string } }`, rendered as a `.more-from` block
(`.more-from-label`, `.more-from-apps`, `.more-from-tagline`, `.built-on`) with every value escaped and no styles; an
app whose `url` is `siteUrl` is left out, so the landings can share one list, and without the option `{{moreFrom}}`
renders nothing. Like every placeholder it is filled only in the template's pages (the home pages and `404.html`):
hand-written pages get their canonical and hreflang tags but no placeholders, so their footers write the list
themselves. `pages` adds hand-written pages beyond the legal ones (a comparison, a guide), each in the languages it
lists, with canonical, hreflang and sitemap entries among those languages only. `csp.mediaSrc` allows recorded audio,
`headers` adds `_headers` rules, `extraPlugins` runs the app's own plugins between the hosting and social-asset ones.

## Store links

`macStoreButton(appStoreUrl, locale, big)` uses `locale.store.mac` for a live link and `locale.store.soon` for a
plain message when the URL is null. For other stores use `storeButton({ url, label, soon, store, big })`. The optional
`store` sets `data-store` for platform ordering. `className` defaults to `button` and supplies the base of the
`-soon` and `-big` modifiers. Labels and attributes are escaped. Supply the published listing URL or null.

The landings use localized text. Remove `appleIcon` imports and inline drawings of store logos when upgrading.
The package includes no badge artwork, remote scripts or fonts. If a landing later uses a badge, get the localized
file directly from the store. [Apple's badge guidelines](https://developer.apple.com/app-store/marketing/guidelines/)
specify the unmodified artwork, at least 40 px high on screen with a quarter of its height clear around it,
and the App Store badge first when several badges appear together. The text links use no such artwork.

## Checking and deploying a landing

Each landing keeps its triggers and concurrency policy. In `.github/workflows/deploy.yml` use the release tag
from the parent app's `companion.json` in place of `vX.Y.Z` and the site's default branch in place of `main`.

```yaml
name: Deploy
on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: deploy-${{ github.ref }}
  cancel-in-progress: false

jobs:
  landing:
    uses: vmihalachi/laching/.github/workflows/landing-deploy.yml@vX.Y.Z
    secrets:
      CLOUDFLARE_API_TOKEN: ${{ github.event_name != 'pull_request' && secrets.CLOUDFLARE_API_TOKEN || '' }}
```

Commit `package-lock.json`. With Node 24 the shared workflow runs `npm ci`, `vp check`, `npm run build`, `vp test run`,
`laching-landing check` and `npm run site-check` in that order. Only a push to the default branch or an explicit
dispatch on it can deploy. That step uses the calling repository's `CLOUDFLARE_API_TOKEN` secret and
`CLOUDFLARE_ACCOUNT_ID` variable. The reusable workflow owns the Wrangler version. No deployment credentials are
needed to test a pull request.

The app's `companion.py pins` and `bump` cover these workflow refs independently of the kit's npm version. Commit
the landing workflow and lockfile in its repository before updating the app's gitlink. A dirty landing workflow
stops a bump before any pins move.

## Recorded voices

`createVoices(voiceDir)` reads a character's recordings for the page: the `manifest.json` that `tools/voice.py` writes
and the clips beside it (`<language>/<voice>/<clip id>.m4a`). It changes no page by itself: the app's `placeholders`
ask it for what the page's script plays, and its `plugin()` publishes the clips that were asked for.

```ts
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { companionLanding, createVoices, scriptJson, snapshotVoices } from "@laching/landing";

const appVoices = resolve(__dirname, "../voices/Voice"); // the app's voice folder, when the app is around
const voiceDir = resolve(__dirname, "app-data/voice"); // the landing's committed snapshot
// Inside the app's repository the snapshot is rewritten from the app's voice folder; on its own the landing builds
// from the committed one.
if (existsSync(appVoices))
  snapshotVoices({ source: appVoices, out: voiceDir, clipIds: ["hello", "knock"] });
const voices = createVoices(voiceDir);

const landing = companionLanding({
  // …
  placeholders: (key, language, locale) =>
    key === "runtimeJson"
      ? scriptJson({
          ...locale.runtime,
          hello: voices.clips(language.code, "hello"), // { <voice>: { audio, duration, mouth } }
          knock: voices.parts(language.code, "knock"), // { <voice>: [setup, punchline] }
          voices: voices.voices(language.code), // the default first
          mouthFPS: voices.mouthFPS,
          partBeat: voices.partBeat,
        })
      : undefined,
  csp: { mediaSrc: "'self'" },
  extraPlugins: [voices.plugin()],
});
```

- `voices(language)` lists the language's voices, its default first and the others by id, and nothing for a language
  the manifest doesn't have. `clips` and `parts` then return `undefined`, so a page in that language is silent. The
  app's testing or shipping status doesn't apply: a language in the manifest gets every one of its voices.
- `clips(language, id)` is one clip id in every voice: `audio` (a content-hashed path under `/assets/voice/`),
  `duration` in seconds and `mouth`, one level from 0 to 3 per 1/`mouthFPS` s.
- `parts(language, id)` is a phrase in every voice as the clips it is said in, in order: the one clip `<id>` for a
  line, or `<id>.1`, `<id>.2`, … for a joke recorded in parts. The page plays one part, waits `partBeat` seconds with
  the mouth shut (1.2, the apps' `PhraseTiming.partBeat`, also exported as `voicePartBeat`) and plays the next.
- A clip that was asked for and isn't recorded fails the build, as do a joke with one part and voices that disagree
  on a phrase's parts.
- `plugin()` writes the clips the pages asked for into the build and serves them in dev; a page fetches a clip only
  when the character says that line. Recorded audio needs `csp.mediaSrc`.

`snapshotVoices({ source, out, clipIds })` is for a landing in its own repository, which builds without the app around
it: it keeps in `out` the manifest cut to `clipIds` (a clip id, or a phrase with its parts) and those clips, writes a
file only when its bytes change and removes every other file under `out`, so it refuses a folder that has files but no
`manifest.json`, and one that overlaps `source`. The page's words (the app's String Catalog) stay the app's to
snapshot.

## Checking the built site

`laching-landing check [dist] [--config vite.config.ts]` reads the landing's Vite config (the one in the current folder
unless `--config` names another) and checks the built site in `dist` (the config's `build.outDir` unless given),
offline, after `vp build`. It prints one line per problem and exits 1 on any, 2 on an unknown argument, a config that is
missing or doesn't load, no `companionLanding` in it or no built site. `checkLanding(dist, options)` is the same check
as a function, returning the problems. It finds:

- a dead link (`href`, `src`, `srcset`, resolved as Cloudflare Pages serves `dist`) or a dead `#anchor`;
- hreflang that isn't reciprocal, a missing or extra `x-default`, a page missing from its own set, and a canonical that
  isn't the page itself;
- a language without its home page, a legal page or one of `pages`, and, without a `support` legal page, a home page
  with no `mailto:` link to `contactEmail` (the home page is then the support URL);
- a legal page, in any language, that never names one of `stores` (`{ apple?, microsoft?, google? }`, each the
  listing's URL or `null` before it's live; named App Store, Microsoft Store and Google Play) or `platforms` (the app's
  own words, such as `["Mac", "Windows"]`). `nameAliases` accepts other words per language and name, such as
  `{ it: { Mac: ["macOS"] } }`.

`stores`, `platforms` and `nameAliases` change no page: they're what the check holds the legal pages to. The check is
a separate step, not part of the build, so a landing adopts it in its deploy when its pages pass.

Released from Laching's `release.yml` on each `vX.Y.Z` tag that changes `tools/landing` since the version on npm, at
the tag's version (the `version` here is a placeholder), so its versions skip the Laching releases that leave it alone:
its `npm` job publishes the tarball to npm through trusted publishing (no stored token; provenance attached). The
release's dispatch is the human gate: nothing is published without someone running `release.yml`. The trusted
publisher on npmjs.com is repository `vmihalachi/laching`, workflow `release.yml`, environment `npm`, allowed to
`npm publish`; the package's publishing access is "Require two-factor authentication and disallow tokens". npm attaches
a trusted publisher only to a package that exists, so the package is created once by hand, then `npm trust github
@laching/landing --repo vmihalachi/laching --file release.yml --env npm` adds the publisher.

Peer dependencies: `vite-plus` and `@resvg/resvg-js`. Develop with `npm ci`, `npx vp test run`,
`npx vp check` and `npx tsc --noEmit`.
