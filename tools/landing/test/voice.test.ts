import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  utimesSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve } from "node:path";
import { build } from "vite-plus";
import { afterAll, describe, expect, it } from "vite-plus/test";
import {
  companionLanding,
  createVoices,
  snapshotVoices,
  voicePartBeat,
  type Language,
} from "../src/index.js";

const scratch = mkdtempSync(join(tmpdir(), "laching-landing-voice-"));
afterAll(() => rmSync(scratch, { recursive: true, force: true }));

/** Each voice's recorded clip ids, by language; the first voice listed is the language's default. */
type Recorded = Record<string, Record<string, readonly string[]>>;

/** A clip's bytes in the fixture: its own path, so every clip differs. */
function clipBytes(language: string, voice: string, id: string) {
  return Buffer.from(`${language}/${voice}/${id}`);
}

/** A voice folder as `tools/voice.py` leaves one: the manifest and a file per clip. */
function voiceFolder(recorded: Recorded, name = "voices-") {
  const dir = mkdtempSync(join(scratch, name));
  const manifest = {
    format: 3,
    mouthFPS: 12.5,
    languages: Object.fromEntries(
      Object.entries(recorded).map(([language, voices]) => [
        language,
        {
          default: Object.keys(voices)[0],
          voices: Object.fromEntries(
            Object.entries(voices).map(([voice, ids]) => [
              voice,
              {
                name: voice.toUpperCase(),
                clips: Object.fromEntries(
                  ids.map((id, index) => [
                    id,
                    { duration: index + 1.5, mouth: `012${index}`, textHash: `text-${id}` },
                  ]),
                ),
              },
            ]),
          ),
        },
      ]),
    ),
  };
  for (const [language, voices] of Object.entries(recorded)) {
    for (const [voice, ids] of Object.entries(voices)) {
      mkdirSync(join(dir, language, voice), { recursive: true });
      for (const id of ids)
        writeFileSync(join(dir, language, voice, `${id}.m4a`), clipBytes(language, voice, id));
    }
  }
  writeFileSync(join(dir, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n");
  return dir;
}

/** Every file under `dir`, as sorted paths from it. */
function filesUnder(dir: string): string[] {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => relative(dir, join(entry.parentPath, entry.name)))
    .sort();
}

const ids = ["hello", "bye", "knock.1", "knock.2", "long.1", "long.2", "long.3"];
const recorded: Recorded = {
  en: { warm: ids, bright: ids, airy: ids },
  it: { solo: ["hello", "knock.1", "knock.2"] },
};

describe("createVoices", () => {
  const dir = voiceFolder(recorded);

  it("lists a language's voices, its default first, and none for a language without a voice", () => {
    const voices = createVoices(dir);
    expect(voices.mouthFPS).toBe(12.5);
    expect(voices.voices("en")).toEqual(["warm", "airy", "bright"]);
    expect(voices.voices("it")).toEqual(["solo"]);
    expect(voices.voices("de")).toEqual([]);
    expect(voices.clips("de", "hello")).toBeUndefined();
    expect(voices.parts("de", "hello")).toBeUndefined();
  });

  it("gives every voice's clip for a line, at a content-hashed path", () => {
    const clips = createVoices(dir).clips("en", "hello")!;
    expect(Object.keys(clips)).toEqual(["warm", "airy", "bright"]);
    expect(clips.warm).toEqual({
      audio: expect.stringMatching(/^\/assets\/voice\/en-warm-hello-[0-9a-f]{8}\.m4a$/),
      duration: 1.5,
      mouth: "0120",
    });
    expect(clips.bright.audio).not.toBe(clips.warm.audio.replace("warm", "bright"));
  });

  it("gives a line as one part and a joke as its parts in order, the beat between them", () => {
    const voices = createVoices(dir);
    expect(voices.parts("en", "hello")).toEqual(
      Object.fromEntries(
        Object.entries(voices.clips("en", "hello")!).map(([voice, clip]) => [voice, [clip]]),
      ),
    );
    const joke = voices.parts("it", "knock")!.solo;
    expect(joke).toEqual([
      {
        audio: expect.stringMatching(/^\/assets\/voice\/it-solo-knock\.1-[0-9a-f]{8}\.m4a$/),
        duration: 2.5,
        mouth: "0121",
      },
      {
        audio: expect.stringMatching(/^\/assets\/voice\/it-solo-knock\.2-[0-9a-f]{8}\.m4a$/),
        duration: 3.5,
        mouth: "0122",
      },
    ]);
    // A part is a clip like any other, so asking for it by its own id gives the same one.
    expect(voices.clips("it", "knock.2")!.solo).toEqual(joke[1]);
    expect(voices.parts("en", "long")!.airy.map(({ audio }) => audio.split("-")[2])).toEqual([
      "long.1",
      "long.2",
      "long.3",
    ]);
    expect(voices.partBeat).toBe(voicePartBeat);
  });

  it("keeps the apps' beat", () => {
    const swift = readFileSync(
      resolve(import.meta.dirname, "../../../Sources/LachingCompanion/Phrases/PhraseTiming.swift"),
      "utf8",
    );
    expect(Number(/partBeat: TimeInterval = ([\d.]+)/.exec(swift)?.[1])).toBe(voicePartBeat);
  });

  it("refuses a clip that isn't recorded, a joke's half and voices that disagree", () => {
    const voices = createVoices(dir);
    expect(() => voices.clips("en", "nothing")).toThrow('No en/warm clip for phrase "nothing"');
    // A joke has no clip of its own name: `clips` reads one clip id, `parts` a phrase.
    expect(() => voices.clips("it", "knock")).toThrow('No it/solo clip for phrase "knock"');
    expect(() => voices.parts("it", "bye")).toThrow('No it/solo clip for phrase "bye"');

    const broken = voiceFolder({
      en: { warm: ["half.1", "odd.1", "odd.2", "gone"], bright: ["half.1", "odd", "gone"] },
    });
    rmSync(join(broken, "en/bright/gone.m4a"));
    const partial = createVoices(broken);
    expect(() => partial.parts("en", "half")).toThrow('No en/warm clip for phrase "half.2"');
    expect(() => partial.parts("en", "odd")).toThrow(
      'Phrase "odd" has 2 recorded part(s) in en/warm and 1 in en/bright',
    );
    expect(() => partial.clips("en", "gone")).toThrow('No en/bright clip for phrase "gone"');
  });

  it("refuses a folder without a manifest", () => {
    const empty = mkdtempSync(join(scratch, "empty-"));
    expect(() => createVoices(empty)).toThrow(`No ${join(empty, "manifest.json")}`);
  });

  it("serves the clips the pages asked for, and only those", () => {
    const voices = createVoices(dir);
    const plugin = voices.plugin() as any;
    expect(plugin.name).toBe("laching-landing-voice");
    const [setup, punchline] = voices.parts("it", "knock")!.solo;

    const emitted: { type: string; fileName: string; source: Buffer }[] = [];
    plugin.generateBundle.call({
      emitFile: (file: (typeof emitted)[number]) => emitted.push(file),
    });
    expect(emitted.map(({ type, fileName }) => [type, `/${fileName}`])).toEqual([
      ["asset", setup.audio],
      ["asset", punchline.audio],
    ]);
    expect(emitted[1].source).toEqual(clipBytes("it", "solo", "knock.2"));

    let handler: (req: any, res: any, next: () => void) => void = () => {};
    plugin.configureServer({ middlewares: { use: (added: typeof handler) => (handler = added) } });
    const sent: unknown[] = [];
    const res = {
      setHeader: (name: string, value: string) => sent.push([name, value]),
      end: (body: Buffer) => sent.push(body),
    };
    handler({ url: `${setup.audio}?t=1` }, res, () => sent.push("next"));
    expect(sent).toEqual([["Content-Type", "audio/mp4"], clipBytes("it", "solo", "knock.1")]);
    handler({ url: "/assets/voice/it-solo-hello-00000000.m4a" }, res, () => sent.push("next"));
    expect(sent.at(-1)).toBe("next");
  });

  it("builds the page's clips into the site, with media-src", async () => {
    const root = resolve(import.meta.dirname, "fixture-site");
    const languages: readonly Language[] = [
      { code: "en", path: "/", label: "EN", nativeName: "English", ogLocale: "en_US" },
      { code: "it", path: "/it/", label: "IT", nativeName: "Italiano", ogLocale: "it_IT" },
    ];
    const voices = createVoices(dir);
    const site = companionLanding({
      root,
      siteUrl: "https://fixture.example",
      appStoreUrl: null,
      contactEmail: "hello@fixture.example",
      languages,
      defaultLanguageCode: "en",
      locales: Object.fromEntries(
        languages.map(({ code }) => [
          code,
          JSON.parse(readFileSync(join(root, `src/i18n/${code}.json`), "utf8")),
        ]),
      ),
      legalPages: ["privacy"],
      jsonLd: (language) => ({ name: "Fixture", inLanguage: language.code }),
      // The page's own placeholder: the default voice's joke, as its script would get it.
      placeholders: (key, language) =>
        key === "own"
          ? voices
              .parts(language.code, "knock")!
              [voices.voices(language.code)[0]].map(({ audio }) => audio)
              .join(" ")
          : undefined,
      csp: { mediaSrc: "'self'" },
      extraPlugins: [voices.plugin()],
    });
    const dist = join(mkdtempSync(join(scratch, "site-")), "dist");
    await build({
      root,
      configFile: false,
      logLevel: "silent",
      plugins: site.plugins,
      build: { ...site.build, outDir: dist, emptyOutDir: true },
    });

    // Every voice's parts were asked for (three in English, one in Italian), so all are published; "hello" isn't.
    const built = readdirSync(join(dist, "assets/voice")).sort();
    expect(built.map((file) => file.replace(/-[0-9a-f]{8}\.m4a$/, ""))).toEqual([
      "en-airy-knock.1",
      "en-airy-knock.2",
      "en-bright-knock.1",
      "en-bright-knock.2",
      "en-warm-knock.1",
      "en-warm-knock.2",
      "it-solo-knock.1",
      "it-solo-knock.2",
    ]);
    const italian = readFileSync(join(dist, "it/index.html"), "utf8");
    const [, setup, punchline] = /Ciao (\S+) (\S+)</.exec(italian)!;
    expect(readFileSync(join(dist, setup))).toEqual(clipBytes("it", "solo", "knock.1"));
    expect(readFileSync(join(dist, punchline))).toEqual(clipBytes("it", "solo", "knock.2"));
    expect(readFileSync(join(dist, "_headers"), "utf8")).toContain("media-src 'self'");
  });
});

describe("snapshotVoices", () => {
  const source = voiceFolder(recorded, "source-");
  const sourceFiles = filesUnder(source);
  const sourceManifest = readFileSync(join(source, "manifest.json"), "utf8");

  it("keeps the manifest and the clips of the lines and jokes the page plays", () => {
    const out = join(mkdtempSync(join(scratch, "snapshot-")), "voice");
    snapshotVoices({ source, out, clipIds: ["knock", "hello", "long.2", "nothing"] });

    expect(filesUnder(out)).toEqual(
      [
        "manifest.json",
        ...["airy", "bright", "warm"].flatMap((voice) =>
          ["hello", "knock.1", "knock.2", "long.2"].map((id) => `en/${voice}/${id}.m4a`),
        ),
        ...["hello", "knock.1", "knock.2"].map((id) => `it/solo/${id}.m4a`),
      ].sort(),
    );
    expect(readFileSync(join(out, "en/bright/knock.2.m4a"))).toEqual(
      clipBytes("en", "bright", "knock.2"),
    );
    const manifest = JSON.parse(readFileSync(join(out, "manifest.json"), "utf8"));
    const original = JSON.parse(sourceManifest);
    // The clips in the order asked, each as the source has it; everything else as written.
    expect(Object.keys(manifest.languages.en.voices.warm.clips)).toEqual([
      "knock.1",
      "knock.2",
      "hello",
      "long.2",
    ]);
    expect(manifest.languages.it.voices.solo.clips["knock.2"]).toEqual(
      original.languages.it.voices.solo.clips["knock.2"],
    );
    expect({ ...manifest, languages: null }).toEqual({ ...original, languages: null });
    expect(manifest.languages.en.default).toBe("warm");
    expect(manifest.languages.en.voices.airy.name).toBe("AIRY");

    // The page reads the snapshot as it would the app's folder.
    const [fromSnapshot, fromSource] = [out, source].map((dir) => createVoices(dir));
    expect(fromSnapshot.parts("en", "knock")).toEqual(fromSource.parts("en", "knock"));
    expect(fromSnapshot.clips("it", "hello")).toEqual(fromSource.clips("it", "hello"));
    expect(() => fromSnapshot.parts("en", "bye")).toThrow('No en/warm clip for phrase "bye"');

    // The source is read, never written.
    expect(filesUnder(source)).toEqual(sourceFiles);
    expect(readFileSync(join(source, "manifest.json"), "utf8")).toBe(sourceManifest);
  });

  it("rewrites nothing that hasn't changed and removes what the page stopped playing", () => {
    const out = join(mkdtempSync(join(scratch, "snapshot-")), "voice");
    snapshotVoices({ source, out, clipIds: ["hello", "knock"] });
    const kept = [join(out, "manifest.json"), join(out, "it/solo/hello.m4a")];
    const before = new Date("2020-01-01T00:00:00Z");
    for (const file of kept) utimesSync(file, before, before);

    snapshotVoices({ source, out, clipIds: ["hello", "knock"] });
    for (const file of kept) expect(statSync(file).mtime).toEqual(before);

    writeFileSync(join(out, "it/solo/stray.txt"), "left behind");
    snapshotVoices({ source, out, clipIds: ["hello"] });
    expect(filesUnder(out)).toEqual(
      [
        "manifest.json",
        "en/airy/hello.m4a",
        "en/bright/hello.m4a",
        "en/warm/hello.m4a",
        "it/solo/hello.m4a",
      ].sort(),
    );
    expect(statSync(kept[1]).mtime).toEqual(before);
    expect(statSync(kept[0]).mtime).not.toEqual(before);
  });

  it("refuses a folder that isn't a snapshot, and one it shares with the source", () => {
    const other = mkdtempSync(join(scratch, "other-"));
    writeFileSync(join(other, "notes.txt"), "mine");
    expect(() => snapshotVoices({ source, out: other, clipIds: ["hello"] })).toThrow(
      "not a voice snapshot",
    );
    expect(readdirSync(other)).toEqual(["notes.txt"]);

    for (const out of [source, join(source, "en"), dirname(source)]) {
      expect(() => snapshotVoices({ source, out, clipIds: ["hello"] })).toThrow(
        "can't share a folder with its source",
      );
    }
    expect(filesUnder(source)).toEqual(sourceFiles);
    expect(existsSync(join(dirname(source), "manifest.json"))).toBe(false);
  });
});
