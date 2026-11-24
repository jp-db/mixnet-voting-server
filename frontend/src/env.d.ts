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
  export interface Evmlr {
    modulus: number;
    voteLen: number;
    /** voterId: a BigInt, a safe-integer Number or a decimal string (64-bit signed). */
    cast(pp: Uint8Array, voterId: number | bigint | string, vote: number | number[]): Uint8Array<ArrayBuffer>;
    /** The ballot's voter id, exact (a BigInt). */
    checkBallot(pp: Uint8Array, ballot: Uint8Array): bigint;
    verify(pp: Uint8Array, ballots: Uint8Array[], transcript: Uint8Array): Uint16Array[];
    /** Checks the first mixes.length records against the board; returns what the last one output. */
    verifyMixes(pp: Uint8Array, ballots: Uint8Array[], mixes: Uint8Array[]): number;
    paramsInfo(pp: Uint8Array): { servers: number; electionId: Uint8Array };
  }
  export function loadEvmlr(moduleArgs?: object): Promise<Evmlr>;
}
