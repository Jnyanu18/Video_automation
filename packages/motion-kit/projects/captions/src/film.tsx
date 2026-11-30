// Captions and text overlays on a cut video, drawn by Remotion.
//
// composition.py writes this project's src/captions.json per render (in a scratch copy) and render.mjs bundles it:
//   node render.mjs --final --project <copy> --name out.mp4 --json
// Times are seconds on the OUTPUT (cut) timeline. The cut video is copied to public/cut.mp4 by composition.py.
// Overlay kinds drawn: "title" (centred headline + optional subtitle) and "lower-third" (name band, bottom-left).
import React from 'react';
import {OffthreadVideo, staticFile} from 'remotion';
import {Film, type FilmConfig, type Section} from '@kit/film';
import {clamp, eo, seg} from '@kit/core';
import captionProps from './captions.json';

type Word = {word: string; start: number; end: number};
type Caption = {text: string; start: number; end: number; words?: Word[]};
type Overlay = {kind: string; text?: string; start: number; end: number; params?: Record<string, unknown>};
type Style = {
  fontFamily: string;
  fontFile: string | null;
  textColor: string;
  highlightColor: string;
  position: 'top' | 'middle' | 'bottom';
  uppercase: boolean;
};
export type CaptionProps = {
  video: string;
  width: number;
  height: number;
  fps: number;
  duration: number;
  captions: Caption[];
  overlays: Overlay[];
  style: Style;
};

const P = captionProps as CaptionProps;
const ANCHOR_Y = {top: 0.2, middle: 0.5, bottom: 0.78} as const;
const IN_S = 0.4;   // overlay entrance, seconds
const OUT_S = 0.25; // overlay exit, seconds

type Token = {text: string; start?: number; end?: number};

/** Word tokens: the caption's word timings when present, otherwise the words of its text (no timing). */
function tokensOf(c: Caption, uppercase: boolean): Token[] {
  const raw: Token[] = c.words && c.words.length
    ? c.words.filter((w) => String(w.word).trim()).map((w) => ({text: String(w.word).trim(), start: w.start, end: w.end}))
    : String(c.text).split(/\s+/).filter(Boolean).map((text) => ({text}));
  return uppercase ? raw.map((t) => ({...t, text: t.text.toUpperCase()})) : raw;
}

/** Greedy line wrap by estimated width. Returns lines of tokens. */
function wrap(tokens: Token[], maxChars: number): Token[][] {
  const lines: Token[][] = [];
  let cur: Token[] = [];
  let len = 0;
  for (const tk of tokens) {
    const add = tk.text.length + (cur.length ? 1 : 0);
    if (cur.length && len + add > maxChars) {
      lines.push(cur);
      cur = [];
      len = 0;
    }
    len += tk.text.length + (cur.length ? 1 : 0);
    cur.push(tk);
  }
  if (cur.length) lines.push(cur);
  return lines;
}

function captionEl(c: Caption, t: number, W: number, H: number, style: Style, fontSize: number): React.ReactNode {
  const tokens = tokensOf(c, style.uppercase);
  if (!tokens.length) return null;
  const maxChars = Math.max(8, Math.floor((W * 0.84) / (fontSize * 0.56)));
  const lines = wrap(tokens, maxChars);
  const lineH = fontSize * 1.2;
  const blockH = lines.length * lineH;
  const centre = H * ANCHOR_Y[style.position];
  const y0 = centre - blockH / 2 + fontSize * 0.85;
  const timed = tokens.some((tk) => tk.start !== undefined);
  return (
    <text
      key={`cap-${c.start}-${c.text.slice(0, 12)}`}
      x={W / 2}
      y={y0}
      textAnchor="middle"
      fontFamily={style.fontFamily}
      fontWeight={800}
      fontSize={fontSize}
      fill={style.textColor}
      stroke="#000"
      strokeWidth={fontSize * 0.09}
      paintOrder="stroke"
      strokeLinejoin="round"
    >
      {lines.map((line, li) => (
        <tspan key={li} x={W / 2} dy={li === 0 ? 0 : lineH}>
          {line.map((tk, ti) => {
            const active = timed && tk.start !== undefined && tk.end !== undefined && t >= tk.start && t < tk.end;
            const sep = ti < line.length - 1 ? ' ' : '';
            return (
              <tspan key={ti} fill={active ? style.highlightColor : style.textColor}>
                {tk.text + sep}
              </tspan>
            );
          })}
        </tspan>
      ))}
    </text>
  );
}

function titleEl(o: Overlay, t: number, W: number, H: number, style: Style, s: number): React.ReactNode {
  const prm = o.params ?? {};
  const text = String(prm.text ?? o.text ?? '');
  if (!text) return null;
  const sub = String(prm.subtitle ?? '');
  const p = eo(seg(t, o.start, IN_S)) * (1 - eo(seg(t, o.end - OUT_S, OUT_S)));
  const yFrac = typeof prm.y === 'number' ? clamp(prm.y, 0.04, 0.96) : 0.42;
  const size = Math.min(Math.round(W * 0.09), Math.floor((W * 0.84) / (text.length * 0.58)));
  const cy = H * yFrac;
  return (
    <g key={`title-${o.start}`} opacity={p}>
      <rect x={0} y={0} width={W} height={H} fill="#000" opacity={0.35 * p}/>
      <text x={W / 2} y={cy + (1 - p) * 30 * s} textAnchor="middle" fontFamily={style.fontFamily} fontWeight={800}
        fontSize={size} fill={style.textColor} stroke="#000" strokeWidth={size * 0.06} paintOrder="stroke">
        {text}
      </text>
      {sub ? (
        <text x={W / 2} y={cy + size * 0.9 + (1 - p) * 30 * s} textAnchor="middle" fontFamily={style.fontFamily}
          fontWeight={500} fontSize={Math.round(size * 0.42)} fill={style.textColor} opacity={0.9}>
          {sub}
        </text>
      ) : null}
    </g>
  );
}

function lowerThirdEl(o: Overlay, t: number, W: number, H: number, style: Style, s: number): React.ReactNode {
  const prm = o.params ?? {};
  const name = String(prm.name ?? prm.text ?? o.text ?? '');
  if (!name) return null;
  const sub = String(prm.subtitle ?? prm.title ?? '');
  const p = eo(seg(t, o.start, IN_S)) * (1 - eo(seg(t, o.end - OUT_S, OUT_S)));
  const x0 = 110 * s + (1 - p) * -80 * s;
  const yBand = H * 0.70;
  const nameSize = Math.round(H * 0.024);
  const subSize = Math.round(H * 0.017);
  const bandW = Math.min(W * 0.8, Math.max(nameSize * name.length * 0.62, sub ? subSize * sub.length * 0.6 : 0) + 60 * s);
  const bandH = nameSize * 1.4 + (sub ? subSize * 1.6 : 0) + 28 * s;
  return (
    <g key={`lt-${o.start}`} opacity={p}>
      <rect x={x0} y={yBand} width={bandW} height={bandH} fill="rgba(0,0,0,0.62)"/>
      <rect x={x0} y={yBand} width={8 * s} height={bandH} fill={style.highlightColor}/>
      <text x={x0 + 28 * s} y={yBand + 16 * s + nameSize} fontFamily={style.fontFamily} fontWeight={800}
        fontSize={nameSize} fill={style.textColor}>
        {name}
      </text>
      {sub ? (
        <text x={x0 + 28 * s} y={yBand + 16 * s + nameSize * 1.4 + subSize} fontFamily={style.fontFamily} fontWeight={500}
          fontSize={subSize} fill={style.textColor} opacity={0.85}>
          {sub}
        </text>
      ) : null}
    </g>
  );
}

function buildFilm(cfg: CaptionProps): FilmConfig {
  const {width: W, height: H, fps, duration, style} = cfg;
  const s = Math.min(W, H) / 1080;
  const fontSize = Math.round(Math.min(W, H) * 0.064);
  const fonts = style.fontFile
    ? {display: {family: style.fontFamily, file: style.fontFile}, mono: {family: 'GeistMono', file: 'GeistMono-Variable.woff2'}}
    : {display: {family: 'Geist', file: 'Geist-Variable.woff2'}, mono: {family: 'GeistMono', file: 'GeistMono-Variable.woff2'}};
  const useStyle: Style = {...style, fontFamily: fonts.display.family};
  const section: Section = {
    name: 'captions',
    start: 0,
    render: (t: number) => {
      const groups = cfg.captions.filter((c) => t >= c.start && t < c.end);
      const titles = cfg.overlays.filter((o) => o.kind === 'title' && t >= o.start - 1e-6 && t < o.end);
      const thirds = cfg.overlays.filter((o) => o.kind === 'lower-third' && t >= o.start - 1e-6 && t < o.end);
      const el = (
        <g>
          {titles.map((o) => titleEl(o, t, W, H, useStyle, s))}
          {thirds.map((o) => lowerThirdEl(o, t, W, H, useStyle, s))}
          {groups.map((c) => captionEl(c, t, W, H, useStyle, fontSize))}
        </g>
      );
      const media = (
        <OffthreadVideo src={staticFile(cfg.video)} style={{width: '100%', height: '100%', objectFit: 'cover'}}/>
      );
      return {bg: '#000', ink: style.textColor, el, media};
    },
  };
  return {
    width: W,
    height: H,
    fps,
    duration,
    sections: [section],
    hud: null,
    fonts,
    // The footage is drawn once per frame; only the caption/title SVG takes the kit's camera blur (it is static text).
    blurMedia: false,
  };
}

export const film: FilmConfig = buildFilm(P);
