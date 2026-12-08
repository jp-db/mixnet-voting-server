# One image per Python service: build with --build-arg PACKAGE=ballot-box or
# PACKAGE=mixnet-node, from the repository root as context:
#   docker build -f deploy/python.Dockerfile --build-arg PACKAGE=ballot-box .
#
# Ubuntu 26.04 for FLINT >= 3.2, as in evmlr-shuffle's CI (24.04 ships 3.0.1).
FROM ubuntu:26.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential libflint-dev libgmp-dev libmpfr-dev cmake unzip git python3 python3-dev ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /src

# The C library first: it changes less often than the Python code. The
# evmlr-shuffle checkout must include its LaZer submodule
# (git submodule update --init --recursive).
#
# Portable builds, so the image runs on any x86-64 host with AVX2 and AES-NI
# (x86-64-v3), which evmlr needs anyway, not only on CPUs like the build
# machine's: LaZer with explicit flags instead of its -march=native default
# (its Falcon flags kept; x86-64-v3 has no AES, which LaZer's AES-256-CTR
# uses), then evmlr with ARCH= (no -march=native). HEXL's CMake clones
# Google's cpu_features while it configures, hence git.
COPY evmlr-shuffle evmlr-shuffle
RUN make -C evmlr-shuffle/third_party/lazer -j"$(nproc)" \
      CFLAGS="-Wall -O3 -march=x86-64-v3 -maes -fomit-frame-pointer -DFALCON_FPNATIVE -DFALCON_AVX2 -DFALCON_FMA" \
      liblazer.a src/lazer_shared.o src/hexl_shared.o \
      $(for f in codec common falcon fft fpr keygen rng shake sign vrfy; do \
          printf ' third_party/Falcon-impl-20211101/%s_shared.o' "$f"; done) \
 && make -C evmlr-shuffle shared ARCH= -j"$(nproc)"

ARG PACKAGE
COPY pyproject.toml uv.lock ./
COPY packages packages
RUN test -n "$PACKAGE" && uv sync --frozen --no-dev --package "$PACKAGE"

ENV PATH=/src/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1
# Volumes mount on these; Docker copies their ownership into a new named volume.
RUN useradd --system --home /data voting \
 && mkdir -p /data/blobs /data/node && chown -R voting /data
USER voting
WORKDIR /data
