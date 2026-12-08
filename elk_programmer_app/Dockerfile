# 3.24 is a moving tag, so the digest is what the build resolves. The digest is a
# multi-arch index, so this one line serves aarch64 and amd64. Same base as the
# HA SOC probe. The base is named in FROM itself, not through ARG BUILD_FROM:
# with no build.yaml the Supervisor passes no BUILD_FROM and the Dockerfile must
# name its base. A literal FROM is also what Dependabot's docker ecosystem
# parses, so it bumps tag and digest together.
FROM ghcr.io/home-assistant/base:3.24@sha256:5021aac8a4b7f2a1397e23a9749dfe9f736463ffa471df6b200216c68d530fe6

# BUILD_VERSION comes from the Supervisor (the app's config.yaml version). The
# default source installs the programmer wheel that the release of that same
# version published, checked against the release's SHA256SUMS. Its dependencies
# come from that release's constraints.txt (also in SHA256SUMS) and pip runs in
# hash-checking mode, so every installed file is pinned by digest. It is passed
# with -r, not -c: older pip (25.1 tested) does not take hashes from a
# constraints file and rejects the install, and the venv pip is whatever the
# base ships. CI passes ELK_PROGRAMMER_SOURCE=git with a commit ref to scan a
# pull request's image; it installs the same hash-pinned constraints from that
# commit, so the scan sees the dependency set a release would ship.
ARG BUILD_VERSION="0.0.0"
ARG ELK_PROGRAMMER_SOURCE="release"
ARG ELK_PROGRAMMER_REF="main"
ARG ELK_PROGRAMMER_REPO="https://github.com/trooperthorn/ha_int_elkm1"

LABEL \
  org.opencontainers.image.title="Elk Programmer" \
  org.opencontainers.image.description="Installer programming for Elk-M1 Gold panels" \
  org.opencontainers.image.source="https://github.com/trooperthorn/ha_int_elkm1" \
  org.opencontainers.image.licenses="Apache-2.0" \
  io.hass.type="app" \
  io.hass.version="${BUILD_VERSION}"

# apk upgrade pulls Alpine fixes published after the base digest; tempio is a Go
# binary the base ships that this app never runs, and it is what the image scan
# flags, so it is removed.
RUN set -eu; \
  apk upgrade --no-cache; \
  apk add --no-cache python3 py3-pip; \
  rm -f /usr/bin/tempio; \
  python3 -m venv /opt/elk; \
  if [ "$ELK_PROGRAMMER_SOURCE" = "release" ]; then \
    NORMALIZED="$(printf '%s' "$BUILD_VERSION" | sed -E 's/\.0+([0-9])/.\1/g')"; \
    WHEEL="elk_programmer-${NORMALIZED}-py3-none-any.whl"; \
    BASE="${ELK_PROGRAMMER_REPO}/releases/download/v${BUILD_VERSION}"; \
    mkdir -p /tmp/release && cd /tmp/release; \
    curl -fsSLO "${BASE}/${WHEEL}"; \
    curl -fsSLO "${BASE}/constraints.txt"; \
    curl -fsSLO "${BASE}/SHA256SUMS"; \
    grep " ${WHEEL}\$" SHA256SUMS > checked; \
    grep " constraints.txt\$" SHA256SUMS >> checked; \
    sha256sum -c checked; \
    WHEEL_SHA256="$(grep " ${WHEEL}\$" checked | cut -d ' ' -f 1)"; \
    printf 'elk-programmer @ file:///tmp/release/%s --hash=sha256:%s\n' "$WHEEL" "$WHEEL_SHA256" > wheel.txt; \
    /opt/elk/bin/pip install --no-cache-dir --require-hashes -r constraints.txt -r wheel.txt; \
    /opt/elk/bin/pip check; \
    cd / && rm -rf /tmp/release; \
  else \
    apk add --no-cache git; \
    git init --quiet /tmp/src; \
    git -C /tmp/src fetch --quiet --depth 1 "${ELK_PROGRAMMER_REPO}" "${ELK_PROGRAMMER_REF}"; \
    git -C /tmp/src checkout --quiet FETCH_HEAD; \
    /opt/elk/bin/pip install --no-cache-dir --require-hashes -r /tmp/src/constraints.txt; \
    /opt/elk/bin/pip install --no-cache-dir --no-deps /tmp/src; \
    /opt/elk/bin/pip check; \
    rm -rf /tmp/src; \
    apk del git; \
  fi

COPY run.sh /
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
