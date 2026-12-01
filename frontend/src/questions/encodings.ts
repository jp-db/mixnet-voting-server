// Answers to evmlr votes and back, as in ballot_box.questions.encodings.
//
// The booth encodes with this; the verifier decodes the counted votes to
// recompute the result. The ballot box does the same in Python, so the two
// must agree exactly. Both are checked against test-vectors/encodings.json
// (see encodings.test.ts).
import type { Answer, QuestionSpec } from './spec.ts';

export class InvalidAnswer extends Error {}

/** A decrypted vote that no voter using the booth could have produced. */
export class Malformed extends Error {
  readonly reason: string;
  constructor(reason: string) {
    super(reason);
    this.reason = reason;
  }
}

/** evmlr's blank vote. */
export const BLANK = -1;

interface Encoding {
  encode(spec: QuestionSpec, answer: Answer): number;
  decode(spec: QuestionSpec, vote: number): Answer;
}

/**
 * The vote is the chosen answer's index, or BLANK for none: what an evmlr
 * ballot proves, a candidate of the election (its answers) or a blank vote.
 * A blank vote where a choice is required is the one malformed vote a ballot
 * can still carry.
 */
const candidateV1: Encoding = {
  encode(spec, answer) {
    if (new Set(answer).size !== answer.length) throw new InvalidAnswer('an answer is chosen twice');
    for (const i of answer) {
      if (!Number.isInteger(i) || i < 0 || i >= spec.answers.length) throw new InvalidAnswer('no such answer');
    }
    if (answer.length < spec.min_choices || answer.length > spec.max_choices) {
      throw new InvalidAnswer(`choose between ${spec.min_choices} and ${spec.max_choices} answers`);
    }
    return answer.length ? answer[0] : BLANK;
  },

  decode(spec, vote) {
    if (vote === BLANK) {
      if (spec.min_choices > 0) throw new Malformed('too_few_choices');
      return [];
    }
    if (!Number.isInteger(vote) || vote < 0 || vote >= spec.answers.length) throw new Malformed('no_such_answer');
    return [vote];
  },
};

const ENCODINGS: Record<string, Encoding> = { 'candidate/v1': candidateV1 };

function encodingOf(spec: QuestionSpec): Encoding {
  const encoding = ENCODINGS[spec.encoding];
  if (!encoding) throw new Error(`unknown encoding ${spec.encoding}`);
  return encoding;
}

/** The vote to pass to evmlr's cast. Throws InvalidAnswer for an answer the question does not allow. */
export function encode(spec: QuestionSpec, answer: Answer): number {
  return encodingOf(spec).encode(spec, answer);
}

/** Throws Malformed if the vote is not an encoded answer to the question. */
export function decode(spec: QuestionSpec, vote: number): Answer {
  return encodingOf(spec).decode(spec, vote);
}
