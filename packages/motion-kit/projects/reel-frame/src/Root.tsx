import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {Film} from '../../../src/kit/film';
import {makeCardFilm, spec} from './film';
import {cardFrames} from './card-spec';

// Studio preview only. render.mjs bundles the kit Root and renders its 'Film' composition from film.tsx, so there
// TitleCard and EndCard are selected through card.json's `kind`. Both compositions here share card.json's text.
type Kind = 'title' | 'end';
const cards = {
  title: makeCardFilm({...spec, kind: 'title'}),
  end: makeCardFilm({...spec, kind: 'end'}),
};

const CardComp: React.FC<{kind: Kind; blur: boolean}> = ({kind, blur}) => <Film cfg={cards[kind]} blur={blur} />;

const Root: React.FC = () => (
  <>
    <Composition id="TitleCard" component={CardComp} width={spec.width} height={spec.height} fps={spec.fps}
      durationInFrames={cardFrames({...spec, kind: 'title'})} defaultProps={{kind: 'title', blur: false}}/>
    <Composition id="EndCard" component={CardComp} width={spec.width} height={spec.height} fps={spec.fps}
      durationInFrames={cardFrames({...spec, kind: 'end'})} defaultProps={{kind: 'end', blur: false}}/>
  </>
);

registerRoot(Root);
