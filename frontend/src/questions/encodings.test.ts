// node --test: checks the booth's encoder and the verifier's decoder and count
// against the ballot box's test vectors.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { BLANK, decode, encode, InvalidAnswer, Malformed } from './encodings.ts';
import type { QuestionSpec } from './spec.ts';
import { tally } from './tally.ts';

interface Case {
  spec: QuestionSpec;
  encode: { answer: number[]; vote?: number; error?: boolean }[];
  decode: { vote: number; answer?: number[]; malformed?: string }[];
  tally: { votes: number[]; result: unknown; discarded: unknown };
}

const vectors: { blank: number; encodings: Record<string, Case[]> } = JSON.parse(
  readFileSync(new URL('../../../test-vectors/encodings.json', import.meta.url), 'utf8'),
);

test('BLANK is the ballot box\'s', () => assert.equal(BLANK, vectors.blank));

for (const [name, cases] of Object.entries(vectors.encodings)) {
  test(`${name} encodes as the ballot box expects`, () => {
    for (const { spec, encode: expected } of cases) {
      for (const v of expected) {
        const what = `${spec.title}: ${JSON.stringify(v.answer)}`;
        if (v.error) assert.throws(() => encode(spec, v.answer), InvalidAnswer, what);
        else assert.equal(encode(spec, v.answer), v.vote, what);
      }
    }
  });

  test(`${name} decodes as the ballot box does`, () => {
    for (const { spec, decode: expected } of cases) {
      for (const v of expected) {
        const what = `${spec.title}: ${v.vote}`;
        const run = () => decode(spec, v.vote);
        if (v.malformed) assert.throws(run, (e) => e instanceof Malformed && e.reason === v.malformed, what);
        else assert.deepEqual(run(), v.answer, what);
      }
    }
  });

  test(`${name} counts as the ballot box does`, () => {
    for (const { spec, tally: expected } of cases) {
      const { result, discarded } = tally(spec, expected.votes);
      assert.deepEqual(result, expected.result, spec.title);
      assert.deepEqual(discarded, expected.discarded, spec.title);
    }
  });
}
