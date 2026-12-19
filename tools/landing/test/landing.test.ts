import { createHash } from "node:crypto";
import { cpSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { inflateSync } from "node:zlib";
import { build } from "vite-plus";
import { afterAll, beforeAll, describe, expect, it } from "vite-plus/test";
import { landingCheckOptions, main } from "../src/cli.js";
import {
  checkLanding,
  companionLanding,
  createRenderer,
  headersFile,
  icoFromPngs,
  langRedirectScript,
  macStoreButton,
  socialAssets,
  storeButton,
  themeScript,
  type Language,
  type LandingCheckOptions,
} from "../src/index.js";

const root = resolve(import.meta.dirname, "fixture-site");
const languages: readonly Language[] = [
  { code: "en", path: "/", label: "EN", nativeName: "English", ogLocale: "en_US" },
  { code: "it", path: "/it/", label: "IT", nativeName: "Italiano", ogLocale: "it_IT" },
];
const locales = Object.fromEntries(
  languages.map(({ code }) => [
    code,
    JSON.parse(readFileSync(join(root, `src/i18n/${code}.json`), "utf8")),
  ]),
);

describe("text store buttons", () => {
  const locale = { store: { mac: "Mac & iOS", soon: "Presto <qui>" } };

  it("uses localized link text or a plain announcement, including the big variant", () => {
    expect(macStoreButton("https://apps.apple.com/?a=1&b=2", locale, false)).toBe(
      '<a class="button" href="https://apps.apple.com/?a=1&amp;b=2"><span>Mac &amp; iOS</span></a>',
    );
    expect(macStoreButton(null, locale, true)).toBe(
      '<span class="button button-soon button-big"><span>Presto &lt;qui&gt;</span></span>',
    );
  });

  it("preserves platform hooks and escapes both the store and the label", () => {
    const options = {
      store: 'windows"',
      className: "store",
      label: "Store <Win>",
      soon: "In arrivo",
    };
    expect(storeButton({ ...options, url: "https://apps.microsoft.com/" })).toBe(
      '<a class="store" data-store="windows&quot;" href="https://apps.microsoft.com/"><span>Store &lt;Win&gt;</span></a>',
    );
    expect(storeButton({ ...options, url: null })).toBe(
      '<span class="store store-soon" data-store="windows&quot;"><span>In arrivo</span></span>',
    );
  });
});

function landing(overrides: Partial<Parameters<typeof companionLanding>[0]> = {}) {
  return companionLanding({
    root,
    siteUrl: "https://fixture.example",
    appStoreUrl: null,
    contactEmail: "hello@fixture.example",
    languages,
    defaultLanguageCode: "en",
    locales,
    legalPages: ["privacy"],
    placeholders: (key, language) => (key === "own" ? `own-${language.code}` : undefined),
    jsonLd: (language, locale) => ({
      name: "Fixture",
      inLanguage: language.code,
      description: locale.meta.description,
    }),
    og: {
      dir: join(root, "og"),
      iconPath: join(root, "public/favicon.svg"),
      fontFamily: "Fixture",
      iconBackground: "#FFF8E7",
    },
    ...overrides,
  });
}

/** Runs the page plugin's HTML hook the way Vite does for the file at `path`: the page and the tags it injects. */
function render(path: string, overrides = {}) {
  const plugin = landing(overrides).plugins[0] as any;
  const file = path.endsWith("/") ? `${path}index.html` : path;
  return plugin.transformIndexHtml.handler(readFileSync(join(root, `.${file}`), "utf8"), {
    path: file,
  }) as {
    html: string;
    tags: { tag: string; attrs?: Record<string, string>; children?: string }[];
  };
}

/** The page `render` returns, without its injected tags. */
function page(path: string, overrides = {}) {
  return render(path, overrides).html;
}

/** What `themeScript` runs, between its tags. */
const themeScriptBody = themeScript.slice("<script>".length, -"</script>".length);

describe("companionLanding", () => {
  it("renders every home page from the template, in its language", () => {
    const en = page("/");
    const it_ = page("/it/");
    expect(en).toContain("<title>Fixture</title>");
    expect(it_).toContain("<title>Prova</title>");
    expect(it_).toContain("Ciao own-it");
    expect(en).toContain('<meta property="og:locale" content="en_US" />');
    expect(en).toContain('<meta property="og:locale:alternate" content="it_IT" />');
    expect(en).toContain(
      '<link rel="alternate" hreflang="it" href="https://fixture.example/it/" />',
    );
    expect(en).toContain(
      '<link rel="alternate" hreflang="x-default" href="https://fixture.example/" />',
    );
    expect(it_).toContain('href="/it/privacy/#data"');
    expect(en).toContain('<script type="application/ld+json">{"name":"Fixture","inLanguage":"en"');
    expect(en).toContain("Coming soon");
    expect(en).toContain('aria-current="page"><span>English</span>');
  });

  it("puts the redirect script on the default page only", () => {
    expect(page("/")).toContain('const saved = localStorage.getItem("lang")');
    expect(page("/it/")).not.toContain("localStorage");
  });

  it("redirects the root by the saved language, else by the browser's", () => {
    const redirectLanguages: readonly Language[] = [
      languages[0]!,
      { ...languages[1]!, notFor: ["it-ch"] },
      { code: "pt-BR", path: "/pt-br/", label: "PT", nativeName: "Português", ogLocale: "pt_BR" },
      {
        code: "zh-Hans",
        path: "/zh-hans/",
        label: "中文",
        nativeName: "简体中文",
        ogLocale: "zh_CN",
        aliases: ["zh"],
        // As a browser writes the tags: they match in any case, like the codes and the aliases.
        notFor: ["zh-Hant", "zh-TW"],
      },
    ];
    const script = langRedirectScript(
      redirectLanguages,
      redirectLanguages[0]!,
      redirectLanguages[0]!,
    );
    const [open, close] = ["<script>", "</script>"];
    expect(script.startsWith(open) && script.endsWith(close)).toBe(true);
    const body = script.slice(open.length, -close.length);
    /** Where the script sends a visitor with `saved` in `localStorage.lang` and `browser` as their first language. */
    function destination(saved: string | null, browser: string) {
      let replaced: string | undefined;
      new Function("localStorage", "navigator", "location", body)(
        { getItem: (key: string) => (key === "lang" ? saved : null) },
        { languages: [browser], language: browser },
        { hash: "#faq", replace: (url: string) => (replaced = url) },
      );
      return replaced;
    }
    expect(destination(null, "it-IT")).toBe("/it/#faq");
    expect(destination(null, "pt-BR")).toBe("/pt-br/#faq");
    expect(destination(null, "it-CH")).toBeUndefined();
    expect(destination(null, "zh-CN")).toBe("/zh-hans/#faq");
    expect(destination(null, "zh-Hant-TW")).toBeUndefined();
    expect(destination(null, "zh-TW")).toBeUndefined();
    expect(destination(null, "en-US")).toBeUndefined();
    expect(destination("en", "it-IT")).toBeUndefined();
    expect(destination("it", "en-US")).toBe("/it/#faq");
    expect(destination("it", "it-CH")).toBe("/it/#faq");
    expect(destination("pt-BR", "it-IT")).toBe("/pt-br/#faq");
    expect(destination("xx", "it-IT")).toBeUndefined();
  });

  it("puts the theme script in every page's head, unless the landing leaves it out", () => {
    const pages = ["/", "/it/", "/404.html", "/privacy/", "/it/privacy/", "/compare/"];
    const options = { pages: [{ page: "compare", languages: ["en"] }] };
    for (const path of pages) {
      const scripts = render(path, options).tags.filter(({ tag }) => tag === "script");
      expect(scripts, path).toEqual([
        { tag: "script", children: themeScriptBody, injectTo: "head" },
      ]);
    }
    for (const path of pages) {
      const scripts = render(path, { ...options, themeScript: false }).tags;
      expect(
        scripts.filter(({ tag }) => tag === "script"),
        path,
      ).toEqual([]);
    }
  });

  it("applies the saved theme and its browser bar colour before the first paint", () => {
    expect(themeScript.startsWith("<script>") && themeScript.endsWith("</script>")).toBe(true);
    /** The page after the script ran with `saved` as `localStorage.theme`, under a light and a dark meta. */
    function painted(saved: string | null, metas = ["light", "dark"]) {
      const colors: Record<string, string> = { light: "#fff8e7", dark: "#1f1a14" };
      const page = {
        dataset: {} as Record<string, string>,
        metas: metas.map((scheme) => ({
          name: "theme-color",
          media: scheme ? `(prefers-color-scheme: ${scheme})` : "",
          content: colors[scheme] ?? "#123456",
        })),
      };
      const document = {
        documentElement: { dataset: page.dataset },
        querySelectorAll: (selector: string) =>
          selector === 'meta[name="theme-color"]' ? page.metas : [],
      };
      new Function("localStorage", "document", themeScriptBody)(
        { getItem: (key: string) => (key === "theme" ? saved : null) },
        document,
      );
      return { theme: page.dataset.theme, colors: page.metas.map((meta) => meta.content) };
    }
    // Dark chosen on a light system: the light meta, the one a light system uses, turns dark too.
    expect(painted("dark")).toEqual({ theme: "dark", colors: ["#1f1a14", "#1f1a14"] });
    expect(painted("light")).toEqual({ theme: "light", colors: ["#fff8e7", "#fff8e7"] });
    // No choice, or one the page doesn't know: the system's scheme, each meta its own colour.
    expect(painted(null)).toEqual({ theme: undefined, colors: ["#fff8e7", "#1f1a14"] });
    expect(painted("sepia")).toEqual({ theme: undefined, colors: ["#fff8e7", "#1f1a14"] });
    // A page with one unscoped meta has no colour for the theme: it keeps its own.
    expect(painted("dark", [""])).toEqual({ theme: "dark", colors: ["#123456"] });
    // Storage the browser refuses (a sandboxed frame, cookies off) throws; the page paints in the system's scheme.
    expect(() =>
      new Function("localStorage", "document", themeScriptBody)(
        {
          getItem: () => {
            throw new Error("SecurityError");
          },
        },
        {},
      ),
    ).not.toThrow();
  });

  it("reads the scheme a theme-color meta's media selects, not the words it contains", () => {
    /** The metas' colours after the script ran with `saved` as `localStorage.theme`, under `media` → colour metas. */
    function painted(saved: string, metas: [media: string, color: string][]) {
      const page = metas.map(([media, content]) => ({ name: "theme-color", media, content }));
      new Function("localStorage", "document", themeScriptBody)(
        { getItem: () => saved },
        { documentElement: { dataset: {} }, querySelectorAll: () => page },
      );
      return page.map((meta) => meta.content);
    }
    // A negated media names the other scheme's word: "not dark" is the light meta, found first for neither theme.
    const negated: [string, string][] = [
      ["not (prefers-color-scheme: dark)", "#fff8e7"],
      ["not (prefers-color-scheme: light)", "#1f1a14"],
    ];
    expect(painted("dark", negated)).toEqual(["#1f1a14", "#1f1a14"]);
    expect(painted("light", negated)).toEqual(["#fff8e7", "#fff8e7"]);
    // One negated, one plain.
    const mixed: [string, string][] = [
      ["not (prefers-color-scheme: dark)", "#fff8e7"],
      ["(prefers-color-scheme: dark)", "#1f1a14"],
    ];
    expect(painted("dark", mixed)).toEqual(["#1f1a14", "#1f1a14"]);
    expect(painted("light", mixed)).toEqual(["#fff8e7", "#fff8e7"]);
    // Written without spaces, in capitals, or behind a media type: the same scheme. Each form is on the meta the
    // chosen theme picks (the other one is plain), so a form the script can't read leaves both colours as they were.
    for (const [theme, form] of [
      ["dark", "(prefers-color-scheme:dark)"],
      ["dark", "( prefers-color-scheme : dark )"],
      ["dark", "(PREFERS-COLOR-SCHEME: DARK)"],
      ["dark", "screen and (prefers-color-scheme: dark)"],
      ["dark", "all and (prefers-color-scheme: dark)"],
      ["dark", "only screen and (prefers-color-scheme: dark)"],
      ["dark", "ONLY SCREEN AND (PREFERS-COLOR-SCHEME:DARK)"],
      ["dark", "NOT (prefers-color-scheme: light)"],
      ["light", "Screen And (Prefers-Color-Scheme: Light)"],
      ["light", "not screen and (prefers-color-scheme:dark)"],
    ] as const) {
      const colors = { light: "#fff8e7", dark: "#1f1a14" };
      const other = theme === "dark" ? "light" : "dark";
      expect(
        painted(theme, [
          [`(prefers-color-scheme: ${other})`, colors[other]],
          [form, colors[theme]],
        ]),
        form,
      ).toEqual([colors[theme], colors[theme]]);
    }
    // `only` needs a media type before the feature; without one the media is invalid, so it is skipped.
    expect(
      painted("dark", [
        ["only (prefers-color-scheme: dark)", "#1f1a14"],
        ["(prefers-color-scheme: light)", "#fff8e7"],
      ]),
    ).toEqual(["#1f1a14", "#fff8e7"]);
    // A media that names both words selects neither on its own: it is skipped, not guessed at.
    expect(
      painted("light", [
        ["(prefers-color-scheme: dark), (prefers-color-scheme: light)", "#123456"],
        ["(prefers-color-scheme: light)", "#fff8e7"],
        ["(prefers-color-scheme: dark)", "#1f1a14"],
      ]),
    ).toEqual(["#fff8e7", "#fff8e7", "#fff8e7"]);
    // A page whose metas the script can't read keeps their colours.
    expect(
      painted("dark", [
        ["(prefers-color-scheme: dark) and (prefers-contrast: more)", "#000000"],
        ["(min-width: 0)", "#fff8e7"],
      ]),
    ).toEqual(["#000000", "#fff8e7"]);
  });

  it("gives the legal pages their canonical and alternates", () => {
    const result = render("/it/privacy/");
    expect(result.html).toContain("Niente lascia il tuo Mac.");
    expect(result.tags.filter(({ tag }) => tag === "link").map((tag) => tag.attrs)).toEqual([
      { rel: "canonical", href: "https://fixture.example/it/privacy/" },
      { rel: "alternate", hreflang: "en", href: "https://fixture.example/privacy/" },
      { rel: "alternate", hreflang: "it", href: "https://fixture.example/it/privacy/" },
      { rel: "alternate", hreflang: "x-default", href: "https://fixture.example/privacy/" },
    ]);
  });

  it("gives a page in one language its canonical alone", () => {
    const result = render("/compare/", { pages: [{ page: "compare", languages: ["en"] }] });
    expect(result.html).toContain("Fixture against the rest.");
    expect(result.tags.filter(({ tag }) => tag === "link").map((tag) => tag.attrs)).toEqual([
      { rel: "canonical", href: "https://fixture.example/compare/" },
    ]);
  });

  it("lists a page only in its languages", () => {
    const options = { pages: [{ page: "compare", languages: ["en"] }] };
    const plugin = landing(options).plugins[0] as any;
    const emitted: { fileName: string; source: string }[] = [];
    plugin.generateBundle.call({
      emitFile: (file: { fileName: string; source: string }) => emitted.push(file),
    });
    const sitemap = emitted.find((file) => file.fileName === "sitemap.xml")!.source;
    expect(sitemap).toContain("<url><loc>https://fixture.example/compare/</loc></url>");
    expect(sitemap).not.toContain("/it/compare/");
    expect(Object.keys(landing(options).build.rollupOptions.input)).toEqual([
      "main",
      "it",
      "privacy",
      "it-privacy",
      "compare",
      "notFound",
    ]);
  });

  it("refuses a page in a language the site doesn't have", () => {
    expect(() => landing({ pages: [{ page: "compare", languages: ["fr"] }] })).toThrow(
      "No language fr among the languages, for compare",
    );
  });

  it("names the menu's summary by the code it shows, then the label and the language", () => {
    for (const [path, name, code] of [
      ["/", "EN, Language: English", "EN"],
      ["/it/", "IT, Lingua: Italiano", "IT"],
    ]) {
      const summary = page(path).match(/<summary([^>]*)>(.*?)<\/summary>/)!;
      expect(summary[1]).toContain(` aria-label="${name}"`);
      // WCAG 2.5.3 (axe's label-content-name-mismatch): the name starts with the words on screen, the summary's text
      // between its tags (its icons hold none).
      const visible = [...summary[2].matchAll(/>([^<]*)</g)]
        .map(([, text]) => text)
        .join("")
        .trim();
      expect(visible).toBe(code);
      expect(name.startsWith(visible)).toBe(true);
    }
  });

  it("switches languages in a row when asked", () => {
    expect(page("/it/", { languageSwitcher: "inline" })).toContain(
      '<nav class="languages" aria-label="Lingua"><a href="/" lang="en" hreflang="en" data-lang="en" title="English">EN</a>',
    );
  });

  const moreFrom = {
    apps: [
      { name: "Fixture", url: "https://fixture.example/" },
      {
        name: "Other <app>",
        url: 'https://other.example/?a=1&b="2"',
        tagline: (locale: any) => locale.footer.otherTagline,
      },
      { name: "Third", url: "https://third.example" },
    ],
    label: (locale: any) => locale.footer.moreFrom,
    builtOn: { url: "https://kit.example/", label: (locale: any) => locale.footer.builtOn },
  };

  it("lists the other apps and the kit under More from, in the page's language", () => {
    expect(page("/it/", { moreFrom })).toContain(
      '<footer><div class="more-from"><p class="more-from-label">Altro dall\'autore</p><ul class="more-from-apps">' +
        '<li><a href="https://other.example/?a=1&amp;b=&quot;2&quot;">Other &lt;app&gt;</a> <span class="more-from-tagline">Un\'altra prova</span></li>' +
        '<li><a href="https://third.example">Third</a></li></ul>' +
        '<p class="built-on"><a href="https://kit.example/">Fatto con un kit</a></p></div></footer>',
    );
  });

  it("renders More from as nothing without the option, or with nothing to list", () => {
    expect(page("/")).toContain("<footer></footer>");
    const self = { apps: [moreFrom.apps[0]!], label: moreFrom.label };
    expect(page("/", { moreFrom: self })).toContain("<footer></footer>");
    expect(page("/", { moreFrom: { ...self, builtOn: moreFrom.builtOn } })).toContain(
      '<footer><div class="more-from"><p class="built-on"><a href="https://kit.example/">Built on a kit</a></p></div></footer>',
    );
  });

  it("lists every page in the sitemap", () => {
    const plugin = landing().plugins[0] as any;
    const emitted: { fileName: string; source: string }[] = [];
    plugin.generateBundle.call({
      emitFile: (file: { fileName: string; source: string }) => emitted.push(file),
    });
    const sitemap = emitted.find((file) => file.fileName === "sitemap.xml")!.source;
    for (const url of ["/", "/it/", "/privacy/", "/it/privacy/"]) {
      expect(sitemap).toContain(`<loc>https://fixture.example${url}</loc>`);
    }
  });

  it("builds an input for every page", () => {
    expect(Object.keys(landing().build.rollupOptions.input)).toEqual([
      "main",
      "it",
      "privacy",
      "it-privacy",
      "notFound",
    ]);
  });

  it("keeps max-width and min-width media queries, which Safari before 16.4 reads", async () => {
    const site = mkdtempSync(join(tmpdir(), "laching-landing-css-"));
    try {
      writeFileSync(
        join(site, "index.html"),
        '<!doctype html><link rel="stylesheet" href="./style.css"><p>Hi</p>',
      );
      writeFileSync(
        join(site, "style.css"),
        "p { margin: 2rem }\n" +
          "@media (max-width: 720px) { p { margin: 1rem } }\n" +
          "@media (min-width: 1040px) { p { margin: 3rem } }\n",
      );
      const dist = join(site, "dist");
      await build({
        root: site,
        configFile: false,
        logLevel: "silent",
        build: { outDir: dist, cssTarget: landing().build.cssTarget },
      });
      const css = readdirSync(join(dist, "assets"))
        .filter((file) => file.endsWith(".css"))
        .map((file) => readFileSync(join(dist, "assets", file), "utf8"))
        .join("");
      expect(css).toContain("max-width:720px");
      expect(css).toContain("min-width:1040px");
      expect(css).not.toMatch(/width\s*[<>]=?/);
    } finally {
      rmSync(site, { recursive: true, force: true });
    }
  });

  it("builds no modulepreload polyfill", async () => {
    const site = mkdtempSync(join(tmpdir(), "laching-landing-preload-"));
    try {
      for (const page of ["index", "other"]) {
        writeFileSync(
          join(site, `${page}.html`),
          `<!doctype html><script type="module" src="./${page}.js"></script><p>Hi</p>`,
        );
        writeFileSync(
          join(site, `${page}.js`),
          `import { hi } from "./shared.js";\nhi("${page}");\n`,
        );
      }
      writeFileSync(join(site, "shared.js"), "export const hi = (page) => console.log(page);\n");
      const dist = join(site, "dist");
      const { cssTarget, modulePreload } = landing().build;
      expect(modulePreload).toEqual({ polyfill: false });
      await build({
        root: site,
        configFile: false,
        logLevel: "silent",
        build: {
          outDir: dist,
          cssTarget,
          modulePreload,
          rollupOptions: {
            input: { main: join(site, "index.html"), other: join(site, "other.html") },
          },
        },
      });
      const assets = readdirSync(join(dist, "assets"));
      expect(assets.some((file) => file.endsWith(".js"))).toBe(true);
      expect(assets.filter((file) => file.includes("modulepreload-polyfill"))).toEqual([]);
      const js = assets
        .filter((file) => file.endsWith(".js"))
        .map((file) => readFileSync(join(dist, "assets", file), "utf8"))
        .join("");
      expect(js).not.toContain("modulepreload");
    } finally {
      rmSync(site, { recursive: true, force: true });
    }
  });

  it("leaves the social cards to the app without og", () => {
    const own = { name: "own-social-assets" };
    const names = landing({ og: undefined, extraPlugins: [own as any] }).plugins.map((p) => p.name);
    expect(names).toEqual(["laching-landing-html", "laching-landing-hosting", "own-social-assets"]);
    expect(landing().plugins.map((p) => p.name)).toContain("laching-landing-social-assets");
  });

  it("refuses locales that don't share their keys", () => {
    const broken = { ...locales, it: { ...locales.it, hero: {} } };
    expect(() => landing({ locales: broken })).toThrow("Missing in it.json: hero.title");
  });

  it("hashes each inline script in the CSP and fetches nothing", () => {
    const dir = mkdtempSync(join(tmpdir(), "landing-"));
    writeFileSync(
      join(dir, "index.html"),
      '<script>one()</script><script type="application/ld+json">{}</script><script src="/a.js"></script>',
    );
    writeFileSync(join(dir, "other.html"), "<script>two()</script>");
    const headers = headersFile(dir, { mediaSrc: "'self'" });
    rmSync(dir, { recursive: true });
    expect(headers.match(/'sha256-[^']+'/g)).toHaveLength(2);
    expect(headers).toContain("connect-src 'none'");
    expect(headers).toContain("media-src 'self'");
    expect(headers).toContain("/assets/*\n  ! Cache-Control");
  });

  it("renders the social cards and the icons as PNGs", () => {
    const files = socialAssets({
      ogDir: join(root, "og"),
      iconPath: join(root, "public/favicon.svg"),
      fontFamily: "Fixture",
      iconBackground: "#FFF8E7",
      copy: { en: { title: "Fixture card" }, it: { title: "Scheda di prova" } },
    });
    expect([...files.keys()].sort()).toEqual([
      "apple-touch-icon.png",
      "favicon-32.png",
      "favicon-96.png",
      "favicon.ico",
      "icon-192.png",
      "icon-512.png",
      "og-en.png",
      "og-it.png",
    ]);
    for (const [name, png] of files) {
      if (name.endsWith(".png")) expect(png.subarray(1, 4).toString()).toBe("PNG");
    }
    // favicon.ico: an icon directory of 16, 32 and 48 px PNG entries, each pointing at its PNG.
    const ico = files.get("favicon.ico")!;
    expect([ico.readUInt16LE(0), ico.readUInt16LE(2), ico.readUInt16LE(4)]).toEqual([0, 1, 3]);
    const entries = [0, 1, 2].map((index) => 6 + 16 * index);
    expect(entries.map((entry) => ico.readUInt8(entry))).toEqual([16, 32, 48]);
    for (const entry of entries) {
      const offset = ico.readUInt32LE(entry + 12);
      const png = ico.subarray(offset, offset + ico.readUInt32LE(entry + 8));
      expect(png.subarray(1, 4).toString()).toBe("PNG");
      expect(png.readUInt32BE(16)).toBe(ico.readUInt8(entry)); // the PNG's IHDR width
    }
  });

  it("writes a 256 px .ico entry as 0 and refuses larger ones", () => {
    const png = Buffer.from("\x89PNG");
    expect(icoFromPngs([{ size: 256, png }]).readUInt8(6)).toBe(0);
    expect(() => icoFromPngs([{ size: 512, png }])).toThrow("1 to 256 px");
  });

  it("pads an icon whatever comes before its root tag, in linear time", () => {
    const { renderIcon } = createRenderer({
      ogDir: join(root, "og"),
      fontFamily: "Fixture",
      iconBackground: "#FFF8E7",
    });
    const icon = readFileSync(join(root, "public/favicon.svg"), "utf8");
    const padded = renderIcon(icon, 64, { padded: true });
    expect(
      renderIcon(`<?xml version="1.0" encoding="UTF-8"?>\n${icon}`, 64, { padded: true }),
    ).toEqual(padded);

    const start = performance.now();
    expect(() => renderIcon("<svg".repeat(100_000), 64, { padded: true })).toThrow("no <svg> tag");
    expect(() => renderIcon("<?xml".repeat(100_000), 64, { padded: true })).toThrow("no <svg> tag");
    expect(performance.now() - start).toBeLessThan(1000);
  });

  it("pads an icon on its own grid, with its root's attributes", () => {
    const { renderIcon } = createRenderer({
      ogDir: join(root, "og"),
      fontFamily: "Fixture",
      iconBackground: "#FFF8E7",
    });
    const xmlns = 'xmlns="http://www.w3.org/2000/svg"';
    const pad = (icon: string) => renderIcon(icon, 64, { padded: true });
    // Below this two renders are one picture: an edge pixel is antialiased a little differently through a nested
    // <svg> (14 at most here), and a wrong picture is over 200 apart.
    const same = 16;
    /** What a padded icon must be: `drawing` (already inset: 48 px wide, 8 px in) on the background. */
    const expected = (drawing: string) =>
      renderIcon(
        `<svg ${xmlns} viewBox="0 0 64 64"><rect width="64" height="64" fill="#FFF8E7"/>${drawing}</svg>`,
        64,
      );
    const disc = expected('<circle cx="32" cy="32" r="18" fill="#F5B800"/>');
    expect(apart(pad(readFileSync(join(root, "public/favicon.svg"), "utf8")), disc)).toBeLessThan(
      same,
    );

    // The same disc on other grids: a viewBox of its own, a size without one (in px or bare), a size beside one.
    const big = '<circle cx="256" cy="256" r="192" fill="#F5B800"/>';
    for (const rootTag of [
      `<svg ${xmlns} viewBox="0 0 512 512">`,
      `<svg ${xmlns} width="512" height="512">`,
      `<svg ${xmlns} width='512px' height='512px'>`,
      `<svg ${xmlns} x="3" y="3" width="100" height="100" viewBox="0 0 512 512">`,
    ]) {
      expect(apart(pad(`${rootTag}${big}</svg>`), disc), rootTag).toBeLessThan(same);
    }
    // The root's presentation attributes stay (its stroke-width too, which ends in "width"), and its namespaces.
    expect(
      apart(
        pad(
          `<svg ${xmlns} viewBox="0 0 64 64" fill="none" stroke="#F5B800" stroke-width="4"><circle cx="32" cy="32" r="24"/></svg>`,
        ),
        expected('<circle cx="32" cy="32" r="18" fill="none" stroke="#F5B800" stroke-width="3"/>'),
      ),
    ).toBeLessThan(same);
    expect(
      apart(
        pad(
          `<svg ${xmlns} xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 64 64"><defs><circle id="disc" cx="32" cy="32" r="24" fill="#F5B800"/></defs><use xlink:href="#disc"/></svg>`,
        ),
        disc,
      ),
    ).toBeLessThan(same);
    // An empty icon is the background alone.
    expect(apart(pad(`<svg ${xmlns} viewBox="0 0 512 512"/>`), expected(""))).toBeLessThan(same);

    // Without a viewBox the grid is the size, which must then be in px.
    for (const rootTag of [`<svg ${xmlns}>`, `<svg ${xmlns} width="100%" height="100%">`]) {
      expect(() => pad(`${rootTag}${big}</svg>`), rootTag).toThrow(
        "The icon needs a viewBox, or a width and a height in px",
      );
    }
  });
});

/** The RGBA bytes of an 8-bit RGBA PNG that isn't interlaced (what resvg writes). */
function pixels(png: Buffer) {
  expect([png.readUInt8(24), png.readUInt8(25), png.readUInt8(28)]).toEqual([8, 6, 0]);
  const [width, height] = [png.readUInt32BE(16), png.readUInt32BE(20)];
  const chunks: Buffer[] = [];
  for (let at = 8; at < png.length; at += 12 + png.readUInt32BE(at)) {
    if (png.toString("latin1", at + 4, at + 8) === "IDAT") {
      chunks.push(png.subarray(at + 8, at + 8 + png.readUInt32BE(at)));
    }
  }
  const raw = inflateSync(Buffer.concat(chunks));
  const stride = width * 4;
  const out = Buffer.alloc(stride * height);
  for (let row = 0; row < height; row++) {
    const filter = raw[row * (stride + 1)]!;
    for (let i = 0; i < stride; i++) {
      const left = i < 4 ? 0 : out[row * stride + i - 4]!;
      const up = row ? out[(row - 1) * stride + i]! : 0;
      const corner = row && i >= 4 ? out[(row - 1) * stride + i - 4]! : 0;
      const [toLeft, toUp, toCorner] = [up - corner, left - corner, left + up - 2 * corner].map(
        Math.abs,
      ) as [number, number, number];
      const paeth = toLeft <= toUp && toLeft <= toCorner ? left : toUp <= toCorner ? up : corner;
      const predicted = [0, left, up, (left + up) >> 1, paeth][filter]!;
      out[row * stride + i] = (raw[row * (stride + 1) + 1 + i]! + predicted) & 255;
    }
  }
  return out;
}

/** How far apart two PNGs of one size are: the largest difference in any channel of any pixel. */
function apart(one: Buffer, other: Buffer) {
  const [a, b] = [pixels(one), pixels(other)];
  expect(a.length).toBe(b.length);
  return a.reduce((most, value, i) => Math.max(most, Math.abs(value - b[i]!)), 0);
}

describe("laching-landing check", () => {
  const scratch = mkdtempSync(join(tmpdir(), "landing-check-"));
  const dist = join(scratch, "dist");
  const options: LandingCheckOptions = {
    siteUrl: "https://fixture.example",
    languages,
    defaultLanguageCode: "en",
    legalPages: ["privacy"],
    contactEmail: "hello@fixture.example",
    stores: { apple: null },
    platforms: ["Mac"],
  };

  // The fixture built through its own vite.config.ts, the way a landing builds before the check.
  beforeAll(async () => {
    await build({ root, logLevel: "silent", build: { outDir: dist, emptyOutDir: true } });
  });
  afterAll(() => rmSync(scratch, { recursive: true, force: true }));

  /** A copy of the built fixture with `change` applied to it, checked. */
  function checkChanged(
    change: (copy: string) => void,
    overrides: Partial<LandingCheckOptions> = {},
  ) {
    const copy = mkdtempSync(join(scratch, "copy-"));
    cpSync(dist, copy, { recursive: true });
    change(copy);
    return checkLanding(copy, { ...options, ...overrides });
  }

  function edit(copy: string, file: string, from: string | RegExp, to: string) {
    const path = join(copy, file);
    const html = readFileSync(path, "utf8");
    const changed = html.replace(from, to);
    expect(changed).not.toBe(html);
    writeFileSync(path, changed);
  }

  it("passes the built fixture, from its Vite config", async () => {
    const printed: string[] = [];
    expect(await main(["check", dist], root, (line) => printed.push(line))).toBe(0);
    expect(printed).toEqual([`${dist} passes`]);
    expect(checkLanding(dist, options)).toEqual([]);
  });

  it("builds the theme script into every page, hashed in the CSP", () => {
    const hash = `'sha256-${createHash("sha256").update(themeScriptBody).digest("base64")}'`;
    const csp = readFileSync(join(dist, "_headers"), "utf8").match(
      /Content-Security-Policy: (.*)/,
    )![1]!;
    expect(csp.split("; ").find((directive) => directive.startsWith("script-src "))).toContain(
      ` ${hash}`,
    );
    for (const file of [
      "index.html",
      "it/index.html",
      "404.html",
      "privacy/index.html",
      "it/privacy/index.html",
    ]) {
      const html = readFileSync(join(dist, file), "utf8");
      const head = html.slice(0, html.indexOf("</head>"));
      expect(head.split(themeScript).length - 1, file).toBe(1);
      // After the metas it recolours, which a script before them wouldn't find.
      expect(head.indexOf(themeScript), file).toBeGreaterThan(
        head.lastIndexOf('<meta name="theme-color"'),
      );
    }
    expect(readFileSync(join(dist, "privacy/index.html"), "utf8")).toContain(
      'media="(prefers-color-scheme: dark)"',
    );
  });

  it("carries companionLanding's options for the check", async () => {
    const plugins = landing({ stores: { apple: null }, platforms: ["Mac"] }).plugins;
    expect(await landingCheckOptions([[], plugins])).toMatchObject({
      siteUrl: "https://fixture.example",
      legalPages: ["privacy"],
      contactEmail: "hello@fixture.example",
      stores: { apple: null },
      platforms: ["Mac"],
    });
  });

  it("changes no page with the check's options", () => {
    const checked = { stores: { apple: null, google: null }, platforms: ["Mac"] };
    for (const path of ["/", "/it/", "/it/privacy/"])
      expect(render(path, checked)).toEqual(render(path));
  });

  it("refuses anything but check, and a missing build", async () => {
    const printed: string[] = [];
    expect(await main(["build"], root, (line) => printed.push(line))).toBe(2);
    expect(await main(["check", join(scratch, "none")], root, (line) => printed.push(line))).toBe(
      2,
    );
    expect(await main(["check", "--bogus"], root, (line) => printed.push(line))).toBe(2);
    expect(await main(["check", "--config", "nope.ts"], root, (line) => printed.push(line))).toBe(
      2,
    );
    expect(printed.slice(0, 3)).toEqual([
      "Usage: laching-landing check [dist] [--config vite.config.ts]",
      `No built site at ${join(scratch, "none")}: build it first.`,
      "Usage: laching-landing check [dist] [--config vite.config.ts]",
    ]);
    expect(printed[3]).toMatch(/^Can't load nope\.ts: /);
  });

  it("leaves an out-of-range numeric entity as written", () => {
    expect(
      checkChanged((copy) =>
        edit(copy, "index.html", "<footer>", "<footer><p>&#x110000; &#99999999;</p>"),
      ),
    ).toEqual([]);
  });

  it("reads no link inside a comment, script or style, and ends each where a browser does", () => {
    expect(
      checkChanged((copy) =>
        edit(
          copy,
          "index.html",
          "<footer>",
          "<footer><!-- <a href='/c/'> <!-- --><!--><a href='/after-comment/'>" +
            "<script>'<!--'; '<a href=\"/s/\">'</script\n bar><a href='/after-script/'>" +
            "<STYLE>a::after { content: '<a href=\"/t/\">' }</style ><a href='/after-style/'>" +
            "<scripts><a href='/after-scripts/'></scripts>",
        ),
      ),
    ).toEqual([
      "/: dead link /after-comment/",
      "/: dead link /after-script/",
      "/: dead link /after-style/",
      "/: dead link /after-scripts/",
    ]);
  });

  it("fails on a dead link and a dead anchor", () => {
    expect(
      checkChanged((copy) => {
        edit(copy, "it/index.html", "<footer>", '<footer><a href="/it/terms/">Termini</a>');
        edit(copy, "index.html", 'href="/privacy/#data"', 'href="/privacy/#nowhere"');
        edit(copy, "privacy/index.html", "<body>", '<body><img src="../missing.png" />');
      }),
    ).toEqual([
      '/: dead anchor /privacy/#nowhere (no id "nowhere" on /privacy/)',
      "/it/: dead link /it/terms/",
      "/privacy/: dead link ../missing.png",
    ]);
  });

  it("fails on a one-way hreflang and a canonical that isn't the page", () => {
    expect(
      checkChanged((copy) => {
        edit(copy, "privacy/index.html", /<link rel="alternate" hreflang="it"[^>]*>/, "");
        edit(
          copy,
          "it/index.html",
          'rel="canonical" href="https://fixture.example/it/"',
          'rel="canonical" href="https://fixture.example/"',
        );
      }),
    ).toEqual([
      "/it/: canonical https://fixture.example/ isn't the page itself",
      "/it/privacy/: one-way hreflang en (/privacy/ doesn't link back)",
    ]);
  });

  it("fails on a legal page missing in one language", () => {
    const problems = checkChanged((copy) => rmSync(join(copy, "it/privacy"), { recursive: true }));
    expect(problems).toContain("it: no privacy page at /it/privacy/");
    expect(problems).toContain("/it/: dead link /it/privacy/#data");
  });

  it("fails on a home page with no way to reach support", () => {
    expect(
      checkChanged((copy) =>
        edit(copy, "it/index.html", "mailto:hello@fixture.example", "mailto:other@fixture.example"),
      ),
    ).toEqual(["/it/: no contact link to hello@fixture.example and no support page"]);
    expect(checkChanged(() => {}, { legalPages: ["privacy", "support"] })).toEqual([
      "en: no support page at /support/",
      "it: no support page at /it/support/",
    ]);
  });

  it("fails on a legal page that doesn't name a configured store or platform, unless an alias does", () => {
    expect(
      checkChanged(() => {}, {
        stores: { apple: null, microsoft: null },
        platforms: ["Mac", "Windows"],
      }),
    ).toEqual([
      "/privacy/: never names Microsoft Store, Windows",
      "/it/privacy/: never names Microsoft Store, Windows",
    ]);
    expect(
      checkChanged(() => {}, {
        platforms: ["macOS"],
        nameAliases: { en: { macOS: ["Mac"] }, it: { macOS: ["Mac"] } },
      }),
    ).toEqual([]);
  });
});
