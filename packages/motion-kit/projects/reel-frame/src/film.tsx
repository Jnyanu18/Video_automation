import React from 'react';
import {staticFile} from 'remotion';
import {Film, type FilmConfig, type Section} from '@kit/film';
import {S, T, clamp, eo, fit, seg, lerp} from '@kit/core';
import {type CardSpec, validateCardSpec} from './card-spec';
// card.json is replaced per render by combine.py (in a temp copy of this project). Placeholders by default.
import cardJson from './card.json';

const FADE_OUT = 0.25; // seconds, the card dissolves into the bg colour so the join to the cut is not a hard pop

/** One card as a kit film. The kit's Film component does font loading, stage setup and optional camera blur. */
export function makeCardFilm(spec: CardSpec): FilmConfig {
  validateCardSpec(spec);
  const {tokens: tk} = spec;
  const section: Section = {
    name: spec.kind === 'title' ? 'title card' : 'end card',
    start: 0,
    render: (t: number) => {
      const W = S.W, H = S.H;
      // Motion, all in seconds: accent bar grows, headline rises and fades in, sub line and logo follow.
      const bar = eo(seg(t, 0.10, 0.50));
      const head = eo(seg(t, 0.25, 0.65));
      const sub = eo(seg(t, 0.60, 0.40));
      const logo = eo(seg(t, 0.00, 0.40));
      const out = 1 - eo(seg(t, spec.seconds - FADE_OUT, FADE_OUT));
      const maxW = W * 0.84;
      const size = fit(spec.text, 800, maxW, H * 0.09, -0.03);
      const barW = lerp(0, W * 0.18, bar);
      const logoEl = tk.logo
        ? <image key="logo" href={staticFile(tk.logo)} x={W / 2 - W * 0.1} y={H * 0.12} width={W * 0.2} height={H * 0.1}
            preserveAspectRatio="xMidYMid meet" opacity={logo * out}/>
        : null;
      const el = (
        <g key="card" opacity={out}>
          {logoEl}
          <rect x={W / 2 - barW / 2} y={H * 0.5 - size * 1.1} width={barW} height={6} fill={tk.colors.accent}/>
          <g opacity={head} transform={`translate(0 ${lerp(40, 0, head).toFixed(2)})`}>
            {T(spec.text, W / 2, H * 0.5, size, 800, tk.colors.ink, {anchor: 'middle'})}
          </g>
          {spec.sub ? T(spec.sub, W / 2, H * 0.5 + size * 0.9, W * 0.035, 500, tk.colors.muted, {anchor: 'middle', mono: true, op: sub * out, ls: 2}) : null}
          {T(tk.brandName, W / 2, H * 0.94, W * 0.03, 500, tk.colors.muted, {anchor: 'middle', mono: true, op: clamp(logo) * out, ls: 3})}
        </g>
      );
      return {bg: tk.colors.bg, ink: tk.colors.ink, el};
    },
  };
  return {
    width: spec.width,
    height: spec.height,
    fps: spec.fps,
    duration: spec.seconds,
    sections: [section],
    hud: null,
    fonts: tk.fonts,
  };
}

/** The active card: render.mjs reads `film` through the '@film' alias. */
export const spec = validateCardSpec(cardJson as CardSpec);
export const film: FilmConfig = makeCardFilm(spec);
