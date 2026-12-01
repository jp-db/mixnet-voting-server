/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue';
  const component: DefineComponent<object, object, unknown>;
  export default component;
}

// evmlr-shuffle/wasm/evmlr.mjs (plain JS); only what the booth uses is typed here.
declare module '@evmlr/evmlr.mjs' {
  export class EvmlrError extends Error {
    status: number;
  }
  /** A blank vote (-1). */
  export const BLANK: number;
  export interface Evmlr {
    maxCandidates: number;
    /**
     * voterId: a BigInt, a safe-integer Number or a decimal string (64-bit
     * signed). candidate: 0 to candidates - 1, or BLANK.
     */
    cast(pp: Uint8Array, voterId: number | bigint | string, candidate: number): Uint8Array<ArrayBuffer>;
    /** The ballot's voter id, exact (a BigInt). */
    checkBallot(pp: Uint8Array, ballot: Uint8Array): bigint;
    /** The votes: candidates, or BLANK. */
    verify(pp: Uint8Array, ballots: Uint8Array[], transcript: Uint8Array): number[];
    /** Checks the first mixes.length records against the board; returns what the last one output. */
    verifyMixes(pp: Uint8Array, ballots: Uint8Array[], mixes: Uint8Array[]): number;
    paramsInfo(pp: Uint8Array): { servers: number; candidates: number; electionId: Uint8Array };
  }
  export function loadEvmlr(moduleArgs?: object): Promise<Evmlr>;
}
