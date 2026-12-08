# mixnet-voting-server

A Helios-like internet voting system built on
[evmlr-shuffle](evmlr-shuffle/), a lattice-based verifiable mixnet. Voters
encrypt and prove their ballots in the browser (WebAssembly). The ballot box
handles authentication, elections, voter registration, casting and the
bulletin board. Independent mixnet nodes decrypt, shuffle and prove in turn,
and anyone can verify the count from public data.

> **Status:** scaffold. evmlr-shuffle is a research prototype that nobody has
> reviewed externally, and the protocol has no security proof of its own.
> Known open issues:
>
> - A malicious voter can, with small probability per ballot (estimated at
>   1 in 1,700 at three servers), cast a valid ballot that a mix server
>   cannot prove it decrypted, which stops the count.
> - The shuffle's commitment is only backed by its binding argument up to
>   about 195, 130 and 97 ballots per question at two, three and four
>   servers.
> - evmlr-shuffle before format version 6 lets a malicious mix server destroy
>   votes in a count that still verifies. Use version 6 or later.
>
> Do not run real elections on it.

## Layout

```
evmlr-shuffle/          submodule: the protocol in C, native and WebAssembly builds
packages/
  evmlr-py/             Python bindings (cffi, API mode) over evmlr_api.h
  common/               voting_common: code shared by both servers (blob store, ...)
  ballot-box/           main server: FastAPI app + Celery worker
  mixnet-node/          one mixing server: FastAPI app holding one secret key
frontend/               Vue 3 + TypeScript + Vite: booth, board, verifier, admin
scripts/                e2e.sh (make e2e), smoke_test.py, browser_test.mjs
.github/workflows/      CI: lint and tests (SQLite, Postgres), frontend, WASM + end to end
deploy/                 Dockerfile and a development compose stack
```

## Development setup

Requirements: an x86-64 CPU with AVX2 and AES-NI, GCC, FLINT >= 3.2, GMP and
MPFR (e.g. `pacman -S flint` or `apt install libflint-dev libmpfr-dev` on
Ubuntu 26.04), CMake and unzip (to build LaZer and HEXL, evmlr's
dependencies for the voters' proofs), [uv](https://docs.astral.sh/uv/),
Node.js, and [emsdk](https://emscripten.org/) for the WebAssembly build. The
booth's module is wasm64 with WebAssembly SIMD: Chrome 133, Firefox 134 or
later. Casting takes a few seconds and about 1 GB of memory in the browser
at two mix servers (2.6 GB at three).

```sh
git submodule update --init --recursive   # evmlr-shuffle, and its LaZer
make sync            # builds evmlr-shuffle/libevmlr.so, then `uv sync`
make test            # every Python test suite
make migrate         # the ballot box's database (BALLOT_BOX_DATABASE_URL)
make dev-ballot-box  # http://localhost:8000/docs
make wasm            # once, for the frontend: WASM deps + module
make frontend        # http://localhost:5173
```

For the frontend in development, run the ballot box with
`BALLOT_BOX_PUBLIC_URL=http://localhost:5173`: the browser talks to Vite,
which proxies `/api` and `/auth` to the ballot box, and the ballot box checks
that requests come from its public URL. The booth and the verifier need the
WebAssembly module (`make wasm`).

A mixnet node refuses to start without its secrets. For development:

```sh
export MIXNET_NODE_API_TOKEN=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
export MIXNET_NODE_KEY_ENCRYPTION_KEY=$(python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())")
make dev-mixnet-node  # http://localhost:8100/docs
```

The Python environment is a [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/):
one `.venv` at the root, with every package installed in editable mode.
`evmlr-py`'s extension links `libevmlr.so` from the submodule, so after
changing the C code run `make lib` and reinstall the bindings with
`uv sync --reinstall-package evmlr`.

The ballot box reads its default mix chain from `BALLOT_BOX_MIXNET_NODES`
(JSON: name, url and token of each node, in order). Ballot box tests use
SQLite; set `BALLOT_BOX_TEST_DATABASE_URL` to a scratch Postgres database to
run them there (it is wiped after each test).

## Logins and roles

People log in with a username and password (`password`) or through one of
the CAS services, as enabled in `BALLOT_BOX_AUTH_PROVIDERS` (in display
order). Each CAS service has a name, which is the provider of its users'
identities (`ufsc:jdoe`):

```sh
BALLOT_BOX_AUTH_PROVIDERS='["ufsc", "password"]'
BALLOT_BOX_CAS_SERVERS='[{"name": "ufsc", "label": "UFSC (idUFSC)", "url": "https://sso.example.br/cas/"}]'
```

(`BALLOT_BOX_CAS_SERVER_URL` alone is a shorthand for one service named
`cas`.) Register `<public_url>/auth/cas/<name>/callback` as the service URL
at each CAS server. There is no self sign-up: an administrator creates
password logins. Voting needs no role: the voter roll
of each election lists who may vote, by provider and username.

Administrators may do everything; managers may create elections and manage
those they are a manager of. Someone named a manager of an election (by
identity, or from a CSV file) manages it without the right to create
elections, even if they have not logged in yet. The first administrator comes from
`BALLOT_BOX_ADMIN_IDENTITIES` (e.g. `["cas:jdoe"]`, made admin on login) or
the command line:

```sh
uv run python -m ballot_box.accounts set-password admin --admin
uv run python -m ballot_box.accounts grant cas:jdoe manager
```

`BALLOT_BOX_ADMIN_TOKEN`, if set, is a bearer token with administrator
rights for scripts.

## Elections

An election has one or more questions, and each question is a separate
election for evmlr: its own election id (a hash of the election, the
question's position and its spec), its own key on every mix server, its own
mix chain and tally. The manager picks the mix servers and their order (2 to
4: evmlr's ballot proofs exist for no other number); the default nodes are
suggested. A question has one answer to choose, or a blank vote where it
allows one: each evmlr ballot proves that it encrypts one of the question's
answers or a blank vote, and questions with more choices wait for evmlr to
prove such votes. Answers are encoded into evmlr votes by versioned encodings
(`candidate/v1`: the answer's index, or blank) and counted by versioned
methods; a decrypted vote that does not decode (a blank vote where a choice is
required, the one the proof allows) is left out of the result and listed with
the reason. The booth's TypeScript encoder and the
Python one are both checked against `test-vectors/encodings.json`
(regenerate with `python -m ballot_box.questions.vectors` when adding cases).

A new election is a draft with only a title: questions (each answer entered
separately), mix servers, the voter roll and the voting period are set on its
page, and it cannot be frozen without questions and voters. Voters can be
pasted or uploaded as CSV (`identity,email,display_name`, header optional),
and the election can also be open to whole login methods (password logins,
or a given CAS service): anyone who logs in with one may vote, joining the
roll themselves when they first vote, also after the freeze (the public
parameters do not depend on the roll). Elections can be cloned
(questions, mix chain, roll and managers; not the schedule or anything
cast). "Try the booth" rehearses voting: before freezing it checks and
shows the encoding; afterwards it also encrypts with evmlr in the browser,
checks the ballots there and on the ballot box, and keeps nothing.

With an opening and closing time, the scheduler (`celery -A ballot_box.worker
beat`, run exactly one; every `BALLOT_BOX_SCHEDULE_SECONDS`) opens and closes
the election; ballots are refused from the closing time on, even before it
runs. Once frozen, the opening can only be brought forward and the closing
moved to any future time (extend or shorten); "open now" and "close now"
still work.

Counting sends each mixnet node its input batch with the board's ballots and
the earlier mix records. The node checks that chain (`evmlr.verify_mixes`;
server 0 also checks its batch is the board's) before it mixes, and the
ballot box checks each record as it arrives, so a bad proof stops the count
at that server. Every node checks all the ballots' proofs itself; the ballot
box does so once per count, when it makes the first batch. A question with no ballots, or one, is counted too.

Voters use `/api/elections/{id}`: the public election, each question's
parameters and bulletin board, ballot trackers, `me` and casting (one
multipart request with a part per question, stored all or nothing). Results,
transcripts and mix records become public when the manager publishes them.

## End-to-end tests

`make e2e` starts a throwaway stack on this machine (two mixnet nodes, the
ballot box, a Celery worker and the scheduler, Redis in Docker, the Vite dev server) and runs
one election through it: `scripts/smoke_test.py` over HTTP, then, when the
WebAssembly module is built and Chromium is installed,
`scripts/browser_test.mjs` through the real pages in headless Chromium
(voting, the admin page, verification in the browser). It stops only what
it started. CI runs the same script.

If gmplib.org is unreachable for `make wasm`, put
`gmp-6.3.0.tar.xz` from a GNU mirror (`https://ftpmirror.gnu.org/gmp/`) in
`evmlr-shuffle/wasm/deps64/src/` first; CI does this and checks its SHA-256.

## Docker

`cp deploy/.env.example deploy/.env` and fill in the values, build the
frontend (`make wasm frontend-build`), then
`docker compose -f deploy/compose.yaml up --build` and open
http://localhost:8080 (nginx: the built frontend, with `/api` and `/auth`
proxied to the ballot box). Create the first administrator with
`docker compose -f deploy/compose.yaml exec ballot-box python -m ballot_box.accounts set-password admin --admin`.
