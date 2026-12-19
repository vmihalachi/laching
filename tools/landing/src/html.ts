import type { Language, Locale } from "./types.js";
import { readPath } from "./locales.js";

export function escapeAttr(value: string) {
  return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

export function escapeHtml(value: string) {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/** A value inlined into a `<script>`: `<` escaped so the data can't close the tag. */
export function scriptJson(value: unknown) {
  return JSON.stringify(value).replace(/</g, "\\u003c");
}

const globeIcon =
  '<svg class="globe" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3Z"/></svg>';

/**
 * A `<details>` dropdown behind a globe: every language by native name and code. Nothing with one language. Its
 * summary shows the current code and is named by it first (`"DE, Sprache: Deutsch"`), so the name holds the words on
 * screen and a voice control user can say "click DE" (WCAG 2.5.3, Label in Name).
 */
export function menuLanguageSwitcher(
  languages: readonly Language[],
  current: Language,
  label: string,
) {
  if (languages.length < 2) return "";
  const items = languages
    .map(
      (language) =>
        `<li><a href="${language.path}" lang="${language.code}" hreflang="${language.code}" data-lang="${language.code}"${
          language.code === current.code ? ' aria-current="page"' : ""
        }><span>${language.nativeName}</span><span class="language-code">${language.label}</span></a></li>`,
    )
    .join("");
  return `<details class="language-switcher"><summary aria-label="${escapeAttr(
    `${current.label}, ${label}: ${current.nativeName}`,
  )}" title="${escapeAttr(label)}">${globeIcon}<span>${
    current.label
  }</span><svg class="caret" viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg></summary><ul class="language-menu">${items}</ul></details>`;
}

/** The codes in a row (`<nav class="languages">`), each titled with its native name. Nothing with one language. */
export function inlineLanguageSwitcher(
  languages: readonly Language[],
  current: Language,
  label: string,
) {
  if (languages.length < 2) return "";
  const items = languages
    .map(
      (language) =>
        `<a href="${language.path}" lang="${language.code}" hreflang="${language.code}" data-lang="${language.code}" title="${escapeAttr(
          language.nativeName,
        )}"${language.code === current.code ? ' aria-current="page"' : ""}>${language.label}</a>`,
    )
    .join("");
  return `<nav class="languages" aria-label="${escapeAttr(label)}">${items}</nav>`;
}

/**
 * On the default page only: sends a visitor to the language they last picked in the switcher (the code the page's
 * script saves as `localStorage.lang`, matched exactly, so a saved default stays here), or else to their browser's
 * preferred language (or an alias of one), skipping the tags a language says it isn't for.
 */
export function langRedirectScript(
  languages: readonly Language[],
  defaultLanguage: Language,
  language: Language,
) {
  if (language !== defaultLanguage || languages.length < 2) return "";
  const others = languages.filter((candidate) => candidate !== defaultLanguage);
  const paths = Object.fromEntries(
    others.flatMap((other) =>
      [other.code, ...(other.aliases ?? [])].map((tag) => [tag.toLowerCase(), other.path]),
    ),
  );
  // An empty skip list costs ~20 bytes of inline script and keeps one template. Lower-cased like the codes and the
  // aliases: the script compares them with the browser's language in lower case.
  const skip = others.flatMap((other) => (other.notFor ?? []).map((tag) => tag.toLowerCase()));
  return `<script>try { const paths = ${JSON.stringify(paths)}; const skip = ${JSON.stringify(
    skip,
  )}; const saved = localStorage.getItem("lang"); const wanted = (saved || navigator.languages?.[0] || navigator.language || "").toLowerCase(); const base = wanted.split("-")[0]; const path = saved ? paths[wanted] : skip.some((tag) => wanted.startsWith(tag)) ? undefined : paths[wanted] || paths[base] || Object.entries(paths).find(([code]) => code.split("-")[0] === base)?.[1]; if (path) location.replace(path + location.hash); } catch {}</script>`;
}

/** Localized text for one listing. A missing URL renders the availability message without a link. */
export interface StoreButtonOptions {
  url: string | null;
  label: string;
  soon: string;
  /** The optional data-store used by a landing that puts the visitor's platform first. */
  store?: string;
  /** Base class, also used for the -big and -soon modifiers. Defaults to button. */
  className?: string;
  big?: boolean;
}

/** Render a store link or a plain availability message. The landing supplies all copy and needs no artwork. */
export function storeButton({
  url,
  label,
  soon,
  store,
  className = "button",
  big,
}: StoreButtonOptions) {
  const base = escapeAttr(className);
  const classes = `${base}${url ? "" : ` ${base}-soon`}${big ? ` ${base}-big` : ""}`;
  const attrs = `class="${classes}"${store ? ` data-store="${escapeAttr(store)}"` : ""}`;
  return url
    ? `<a ${attrs} href="${escapeAttr(url)}"><span>${escapeHtml(label)}</span></a>`
    : `<span ${attrs}><span>${escapeHtml(soon)}</span></span>`;
}

/** The default Mac App Store button, using the locale's store.mac and store.soon. */
export function macStoreButton(appStoreUrl: string | null, locale: Locale, big: boolean) {
  return storeButton({ url: appStoreUrl, label: locale.store.mac, soon: locale.store.soon, big });
}

/** One sibling app in a "More from" list, its labels already in the page's language. */
export interface MoreFromApp {
  name: string;
  url: string;
  tagline?: string;
}

/**
 * A "More from" list (`.more-from`): `label`, then each app linked by name (`.more-from-apps`, an optional
 * `.more-from-tagline` after it), then an optional "Built on" link (`.built-on`). Everything escaped, no styles;
 * nothing when there's neither an app nor a "Built on" link.
 */
export function moreFromList(
  label: string,
  apps: readonly MoreFromApp[],
  builtOn?: { url: string; label: string },
) {
  if (!apps.length && !builtOn) return "";
  const items = apps
    .map(
      ({ name, url, tagline }) =>
        `<li><a href="${escapeAttr(url)}">${escapeHtml(name)}</a>${
          tagline ? ` <span class="more-from-tagline">${escapeHtml(tagline)}</span>` : ""
        }</li>`,
    )
    .join("");
  const list = apps.length
    ? `<p class="more-from-label">${escapeHtml(label)}</p><ul class="more-from-apps">${items}</ul>`
    : "";
  const built = builtOn
    ? `<p class="built-on"><a href="${escapeAttr(builtOn.url)}">${escapeHtml(builtOn.label)}</a></p>`
    : "";
  return `<div class="more-from">${list}${built}</div>`;
}

/**
 * Fills `{{ key }}` from `generated` (its own keys) or the locale (dotted keys); throws on a missing key, a key that
 * isn't a scalar, or anything left unresolved.
 */
export function renderTemplate(
  html: string,
  languageCode: string,
  locale: Locale,
  generated: (key: string) => string | undefined,
) {
  const rendered = html.replace(/{{\s*([\w.-]+)\s*}}/g, (_placeholder, key: string) => {
    const value = generated(key);
    if (value !== undefined) return value;

    const localized = readPath(locale, key);
    if (localized === undefined) {
      throw new Error(`Missing i18n key "${key}" for locale "${languageCode}"`);
    }
    if (typeof localized === "object") {
      throw new Error(`i18n key "${key}" for locale "${languageCode}" must be a scalar`);
    }
    return String(localized);
  });

  const unresolved = rendered.match(/{{[^}]+}}/g);
  if (unresolved) {
    throw new Error(`Unresolved i18n placeholders for ${languageCode}: ${unresolved.join(", ")}`);
  }

  return rendered;
}

/**
 * The pre-paint theme script `companionLanding` puts in every page's head: the theme the visitor chose with the page's
 * toggle (`localStorage.theme`, "light" or "dark"; anything else is the system's) set as `data-theme` on `<html>`,
 * and every `theme-color` meta given the colour of the one whose `media` selects that theme, so the browser bar
 * matches the page instead of the system's scheme from the first paint. A `media` is read as one
 * `prefers-color-scheme: light|dark` feature, optionally behind `screen and` or `all and` (themselves optionally behind
 * `only`) and optionally behind `not` (which selects the other theme), in any case and spacing. Any other `media` (a
 * list, a second feature, `only` with no media type) is skipped, and with no meta for the theme the metas keep their
 * colours. With no choice saved it changes nothing; the home page's own script keeps both in step when the toggle
 * changes the theme.
 */
export const themeScript = String.raw`<script>try { const theme = localStorage.getItem("theme"); if (theme === "light" || theme === "dark") { document.documentElement.dataset.theme = theme; const metas = [...document.querySelectorAll('meta[name="theme-color"]')]; const color = metas.find((meta) => { const match = /^\s*(?:(not)\s+|only\s+(?=(?:all|screen)\s))?(?:(?:all|screen)\s+and\s+)?\(\s*prefers-color-scheme\s*:\s*(light|dark)\s*\)\s*$/.exec(meta.media.toLowerCase()); return match !== null && (match[2] === theme) !== (match[1] !== undefined); })?.content; if (color) for (const meta of metas) meta.content = color; } } catch {}</script>`;
