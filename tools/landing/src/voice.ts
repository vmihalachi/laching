import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import type { Plugin } from "vite-plus";

/** The voice manifest as `tools/voice.py` writes it, down to what the page needs. */
interface Manifest {
  mouthFPS: number;
  languages: Record<
    string,
    {
      default: string;
      voices: Record<
        string,
        { name: string; clips: Record<string, { duration: number; mouth: string }> }
      >;
    }
  >;
}

/** One recorded clip in one voice: its URL, its length in seconds, one mouth level (0–3) per 1/mouthFPS s. */
export interface VoiceClip {
  audio: string;
  duration: number;
  mouth: string;
}

/**
 * The silence between the parts of a line told in parts, in seconds: the beat before a punchline. The same number
 * as the apps' `PhraseTiming.partBeat`, so the page tells a joke at the app's pace.
 */
export const voicePartBeat = 1.2;

/** The character's recorded voices for a landing page (`createVoices`). */
export interface Voices {
  /** The mouth track's rate: `VoiceClip.mouth` has one level per 1/mouthFPS s. */
  mouthFPS: number;
  /** `voicePartBeat`, for the page's script: how long to wait after one part's clip ends before the next starts. */
  partBeat: number;
  /** The language's voices, its default first, then the others by id; empty when it has none. */
  voices(language: string): string[];
  /** Every voice's clip for the clip id `<id>`, or undefined when the language has no voice. */
  clips(language: string, id: string): Record<string, VoiceClip> | undefined;
  /**
   * Every voice's clips for a phrase, in the order they're said, or undefined when the language has no voice: the
   * one clip `<id>` for a line, or `<id>.1`, `<id>.2`, … for a joke recorded in parts (a setup and its punchline),
   * which the page plays `partBeat` apart.
   */
  parts(language: string, id: string): Record<string, VoiceClip[]> | undefined;
  /** Serves the clips the rendered pages point to (dev) and writes them into the build; for `extraPlugins`. */
  plugin(): Plugin;
}

/**
 * The clip ids a phrase is recorded under, in the order they're said: `<id>` for a line, else `<id>.1`, `<id>.2`, …
 * for as many parts as were recorded; none when it has no recording.
 */
function recordedIds(clips: Record<string, unknown>, id: string): string[] {
  if (clips[id]) return [id];
  const ids: string[] = [];
  for (let part = 1; clips[`${id}.${part}`]; part++) ids.push(`${id}.${part}`);
  return ids;
}

/**
 * A character's recorded voices for the landing page, read from `voiceDir`: a `manifest.json` as `tools/voice.py`
 * writes it, and the clips at `<language>/<voice>/<clip id>.m4a` beside it (the app's own voice folder, or the cut
 * `snapshotVoices` keeps in the landing's repository). A language the manifest lists gets every one of its voices
 * on the page; the app's testing or shipping status doesn't apply here. `clips` and `parts` give the page's script
 * what it plays (through the app's own `placeholders`), and each clip they return is then published by `plugin()`
 * at a content-hashed path under `/assets/voice/`, so a page fetches a clip only when the character says that
 * line. Pass `csp: { mediaSrc: "'self'" }` to `companionLanding` with it. It never reads outside `voiceDir`, never
 * writes there and never reaches the network; a clip that was asked for and isn't recorded fails the build.
 */
export function createVoices(voiceDir: string): Voices {
  const manifestPath = join(voiceDir, "manifest.json");
  if (!existsSync(manifestPath)) {
    throw new Error(
      `No ${manifestPath}: build once inside the app repository to write it (snapshotVoices)`,
    );
  }
  const manifest: Manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
  /** Published path (no leading slash) → the clip on disk. */
  const files = new Map<string, string>();

  function voices(language: string): string[] {
    const entry = manifest.languages[language];
    if (!entry) return [];
    return [
      entry.default,
      ...Object.keys(entry.voices)
        .filter((voice) => voice !== entry.default)
        .sort(),
    ];
  }

  function missing(language: string, voice: string, id: string): Error {
    return new Error(
      `No ${language}/${voice} clip for phrase "${id}" in ${voiceDir}: record it with the app's voice tool, then build inside the app repository`,
    );
  }

  /** One voice's clip for a clip id, published from now on. */
  function clip(language: string, voice: string, id: string): VoiceClip {
    const recorded = manifest.languages[language]?.voices[voice]?.clips[id];
    const source = join(voiceDir, language, voice, `${id}.m4a`);
    if (!recorded || !existsSync(source)) throw missing(language, voice, id);
    const hash = createHash("sha256").update(readFileSync(source)).digest("hex").slice(0, 8);
    const fileName = `assets/voice/${language.toLowerCase()}-${voice}-${id}-${hash}.m4a`;
    files.set(fileName, source);
    return { audio: `/${fileName}`, duration: recorded.duration, mouth: recorded.mouth };
  }

  function clips(language: string, id: string): Record<string, VoiceClip> | undefined {
    if (!manifest.languages[language]) return undefined;
    return Object.fromEntries(voices(language).map((voice) => [voice, clip(language, voice, id)]));
  }

  function parts(language: string, id: string): Record<string, VoiceClip[]> | undefined {
    const entry = manifest.languages[language];
    if (!entry) return undefined;
    const ids = voices(language).map((voice): [string, string[]] => {
      const recorded = recordedIds(entry.voices[voice]?.clips ?? {}, id);
      if (recorded.length === 0) throw missing(language, voice, id);
      // A joke is a setup and a punchline at least: one numbered part alone is half a recording.
      if (recorded[0] !== id && recorded.length < 2) throw missing(language, voice, `${id}.2`);
      return [voice, recorded];
    });
    // Every voice says the same words, so a phrase has as many parts in one voice as in another.
    const [first, firstIds] = ids[0];
    for (const [voice, recorded] of ids) {
      if (recorded.length !== firstIds.length) {
        throw new Error(
          `Phrase "${id}" has ${firstIds.length} recorded part(s) in ${language}/${first} and ${recorded.length} in ${language}/${voice} (${voiceDir})`,
        );
      }
    }
    return Object.fromEntries(
      ids.map(([voice, recorded]) => [voice, recorded.map((part) => clip(language, voice, part))]),
    );
  }

  function plugin(): Plugin {
    return {
      name: "laching-landing-voice",
      configureServer(server) {
        server.middlewares.use((req, res, next) => {
          const source = files.get(req.url?.split("?")[0]?.replace(/^\//, "") ?? "");
          if (!source) return next();
          res.setHeader("Content-Type", "audio/mp4");
          res.end(readFileSync(source));
        });
      },
      generateBundle() {
        for (const [fileName, source] of files) {
          this.emitFile({ type: "asset", fileName, source: readFileSync(source) });
        }
      },
    };
  }

  return { mouthFPS: manifest.mouthFPS, partBeat: voicePartBeat, voices, clips, parts, plugin };
}

/**
 * Keeps the cut of an app's voice folder that its landing page plays, for a landing that builds on its own (its
 * own repository, with no app around it): the manifest in `source` with each voice's clips down to `clipIds`, and
 * those clips, written to `out` for `createVoices` to read. An id is a clip's own (`<id>`), or a phrase recorded in
 * parts, which brings `<id>.1`, `<id>.2`, …; one with no recording in a voice is left out there, and `createVoices`
 * says so when the page asks for it. Every language and voice stays listed, and everything else in the manifest
 * stays as written. A file is written only when its bytes change, so a rebuild leaves the snapshot alone.
 *
 * `out` is the snapshot's alone: every other file under it is removed (a clip the page stopped playing). So it
 * refuses an `out` that holds files but no `manifest.json` (not a snapshot), and one that is `source`, inside it or
 * around it. It never changes `source`.
 */
export function snapshotVoices(options: {
  /** The app's voice folder: `manifest.json` and `<language>/<voice>/<clip id>.m4a`. */
  source: string;
  /** The snapshot's folder in the landing, committed there. */
  out: string;
  /** The lines and jokes the page plays, by phrase or clip id. */
  clipIds: readonly string[];
}): void {
  const source = resolve(options.source);
  const out = resolve(options.out);
  if (out === source || out.startsWith(source + sep) || source.startsWith(out + sep)) {
    throw new Error(`The voice snapshot ${out} can't share a folder with its source ${source}`);
  }
  const manifestPath = join(out, "manifest.json");
  const existing = filesIn(out);
  if (existing.length > 0 && !existsSync(manifestPath)) {
    throw new Error(
      `${out} has files but no manifest.json: not a voice snapshot, so nothing there is replaced`,
    );
  }
  const manifest = JSON.parse(readFileSync(join(source, "manifest.json"), "utf8"));
  const clips: string[] = [];
  for (const [language, entry] of Object.entries<any>(manifest.languages)) {
    for (const [voice, recorded] of Object.entries<any>(entry.voices)) {
      recorded.clips = Object.fromEntries(
        options.clipIds
          .flatMap((id) => recordedIds(recorded.clips, id))
          .map((id) => [id, recorded.clips[id]]),
      );
      for (const id of Object.keys(recorded.clips)) clips.push(`${language}/${voice}/${id}.m4a`);
    }
  }
  // The manifest first: a snapshot that stopped halfway is still one, and the next build finishes it.
  writeIfChanged(manifestPath, JSON.stringify(manifest, null, 2) + "\n");
  for (const file of clips) writeIfChanged(join(out, file), readFileSync(join(source, file)));
  const wanted = new Set(["manifest.json", ...clips]);
  for (const file of existing) {
    if (!wanted.has(relative(out, file).split(sep).join("/"))) rmSync(file);
  }
}

/** Writes a file only when its bytes change. */
function writeIfChanged(path: string, data: string | Buffer) {
  if (existsSync(path) && readFileSync(path).equals(Buffer.from(data))) return;
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, data);
}

function filesIn(dir: string): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory() ? filesIn(join(dir, entry.name)) : [join(dir, entry.name)],
  );
}
