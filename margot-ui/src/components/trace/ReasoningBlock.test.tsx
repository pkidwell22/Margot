/* @vitest-environment jsdom */

import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';

import { ReasoningBlock } from './ReasoningBlock';

if (!window.matchMedia) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: () => ({
      matches: false,
      media: '',
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  });
}

describe('ReasoningBlock', () => {
  it('splits dense reasoning text into clean paragraphs', () => {
    const { container } = render(
      <ReasoningBlock
        text={'First I gather the evidence. Then I compare the competing explanations. Finally I summarize the strongest answer.'}
        defaultExpanded={true}
      />,
    );

    const lines = Array.from(container.querySelectorAll('[data-slot="reasoning-line"]'))
      .map(node => node.textContent?.trim())
      .filter(Boolean);

    expect(lines).toEqual([
      'First I gather the evidence.',
      'Then I compare the competing explanations.',
      'Finally I summarize the strongest answer.',
    ]);
  });
});
