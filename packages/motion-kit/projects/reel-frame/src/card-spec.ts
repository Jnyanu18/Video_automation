/** Pure card spec helpers. No Remotion imports, so node:test can load this file directly.
 *  combine.py writes src/card.json per render (kind, text, size, fps, seconds, tokens) and render.mjs bundles it. */

export type CardKind = 'title' | 'end';

/** Brand tokens arrive from the caller as JSON. Defaults in card.json are PLACEHOLDERS, not brand values. */
export type Tokens = {
  brandName: string;
  colors: {bg: string; ink: string; accent: string; muted: string};
  fonts: {display: {family: string; file: string}; mono: {family: string; file: string}};
  /** File name inside the project public/ folder (combine.py copies it there). null = no logo. */
  logo: string | null;
};

export type CardSpec = {
  kind: CardKind;
  /** Title card: the headline. End card: the call to action. */
  text: string;
  /** Optional mono line under the headline. */
  sub?: string;
  width: number;
  height: number;
  fps: number;
  seconds: number;
  tokens: Tokens;
};

const HEX = /^#[0-9a-fA-F]{6}$/;

/** Throws on anything that would produce a frame FFmpeg or the kit cannot use. Returns the spec unchanged. */
export function validateCardSpec(s: CardSpec): CardSpec {
  if (s.kind !== 'title' && s.kind !== 'end') throw new Error(`card kind must be title or end, got "${s.kind}"`);
  for (const [k, v] of [['width', s.width], ['height', s.height]] as const) {
    if (!Number.isInteger(v) || v <= 0 || v % 2 !== 0) throw new Error(`${k} must be a positive even integer, got ${v}`);
  }
  if (!(s.fps > 0) || !Number.isInteger(s.fps)) throw new Error(`fps must be a positive integer, got ${s.fps}`);
  if (!(s.seconds > 0) || s.seconds > 30) throw new Error(`seconds must be in (0, 30], got ${s.seconds}`);
  if (typeof s.text !== 'string' || s.text.trim() === '') throw new Error('text must be a non-empty string');
  const t = s.tokens;
  if (!t || typeof t.brandName !== 'string') throw new Error('tokens.brandName is required');
  for (const [k, v] of Object.entries(t.colors ?? {})) {
    if (!HEX.test(v)) throw new Error(`tokens.colors.${k} must be #rrggbb, got "${v}"`);
  }
  for (const k of ['bg', 'ink', 'accent', 'muted'] as const) {
    if (!t.colors?.[k]) throw new Error(`tokens.colors.${k} is required`);
  }
  if (!t.fonts?.display?.file || !t.fonts?.mono?.file) throw new Error('tokens.fonts.display.file and tokens.fonts.mono.file are required');
  return s;
}

/** Number of frames the card lasts (Remotion durationInFrames). */
export function cardFrames(s: CardSpec): number {
  return Math.round(s.seconds * s.fps);
}
