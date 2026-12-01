// A question as the ballot box sends it: mirrors ballot_box.questions.QuestionSpec.

/**
 * A question with one answer to choose, or none if min_choices is 0. It keeps
 * the n-out-of-m shape, but max_choices is always 1: each evmlr ballot proves
 * that it encrypts one candidate or a blank vote, and nothing more yet.
 */
export interface NOfMQuestion {
  kind: 'n_of_m';
  title: string;
  description: string;
  answers: string[];
  /** 0 allows a blank vote. */
  min_choices: 0 | 1;
  max_choices: 1;
  encoding: 'candidate/v1';
  method: 'choice_count/v1';
}

export type QuestionSpec = NOfMQuestion;

/** The chosen answer indices: one, or none for a blank vote. */
export type Answer = number[];
