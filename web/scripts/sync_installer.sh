#!/usr/bin/env bash
#
# sync_installer.sh — stage the hosted `install.sh` for GitHub Pages.
#
# The site hosts ONE convenience file, install.sh, which is a byte-for-byte mirror of
# cargo-dist's `yf-installer.sh` published on GitHub Releases. GitHub Releases stays
# canonical for every binary and for self-update; this script only mirrors the installer
# script so `curl … https://dixson3.github.io/yoshiko-flow/install.sh | sh` works as a friendly first-install.
#
# Behavior:
#   1. Resolve the latest cargo-dist release's `dist-manifest.json` and read its pinned
#      `announcement_tag`.
#   2. Fetch `yf-installer.sh` for THAT PINNED TAG over HTTPS (not "latest", so the
#      staged bytes are reproducible).
#   3. If the manifest publishes a sha256 for the installer script, verify it. cargo-dist
#      emits `.sha256` sidecars for the release *tarballs*; the installer script itself may
#      have none — in that case the integrity floor is the pinned-tag HTTPS fetch. The
#      installer in turn fetches sha256-checksummed tarballs from GitHub Releases.
#   4. Abort if release inputs are unavailable.
# Output: web/content/extra/install.sh (gitignored — a generated artifact). Pelican copies
# it into the Pages artifact as install.sh.
#
# Env overrides (for testing): REPO (owner/repo), OUT (output path).

set -euo pipefail

REPO="${REPO:-dixson3/yoshiko-flow}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT="${OUT:-${WEB_DIR}/content/extra/install.sh}"

MANIFEST_LATEST="https://github.com/${REPO}/releases/latest/download/dist-manifest.json"

TMPDIR="$(mktemp -d)"
trap 'rm -rf "${TMPDIR}"' EXIT

log() { printf '  %s\n' "$*" >&2; }

fail() {
  log "Cannot stage installer: $1"
  exit 1
}

# --- 1. Resolve the manifest -------------------------------------------------------------
log "resolving dist-manifest.json for ${REPO} (latest release)"
if ! curl --proto '=https' --tlsv1.2 -fsSL "${MANIFEST_LATEST}" -o "${TMPDIR}/dist-manifest.json" 2>/dev/null; then
  fail "dist-manifest.json not found at latest release"
fi

if ! command -v jq >/dev/null 2>&1; then
  log "jq not found; cannot parse manifest"
  fail "jq unavailable"
fi

TAG="$(jq -r '.announcement_tag // empty' "${TMPDIR}/dist-manifest.json" 2>/dev/null || true)"
if [[ ! "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  fail "manifest has no announcement_tag"
fi
log "pinned release tag: ${TAG}"

# --- 2. Fetch the installer for the PINNED tag -------------------------------------------
INSTALLER_URL="https://github.com/${REPO}/releases/download/${TAG}/yf-installer.sh"
log "fetching yf-installer.sh for ${TAG}"
if ! curl --proto '=https' --tlsv1.2 -fsSL "${INSTALLER_URL}" -o "${TMPDIR}/install.sh" 2>/dev/null; then
  fail "no yf-installer.sh artifact at ${TAG}"
fi

# --- 3. Verify sha256 IF the manifest publishes one for the installer script -------------
manifest="$TMPDIR/dist-manifest.json"
inline=$(jq -er '
  .artifacts["yf-installer.sh"] | select(.kind == "installer") |
  if has("checksums") then
    .checksums | if type != "object" then error("invalid checksums")
    elif has("sha256") then .sha256 | select(test("^[a-fA-F0-9]{64}$"))
    else "" end
  else "" end' "$manifest") || fail "invalid installer entry or sha256"
sidecar=$(jq -er '
  .artifacts as $a | $a["yf-installer.sh"] |
  if has("checksum") then .checksum | select(. == "yf-installer.sh.sha256")
  elif ($a | has("yf-installer.sh.sha256")) then "yf-installer.sh.sha256"
  else "" end' "$manifest") || fail "invalid installer checksum reference"

verify_sha256() {
  local actual
  if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "$TMPDIR/install.sh" | awk '{print $1}')
  else
    actual=$(shasum -a 256 "$TMPDIR/install.sh" | awk '{print $1}')
  fi
  [[ "$actual" == "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" ]] || fail "installer sha256 mismatch"
}

if [[ -n "$inline" ]]; then
  verify_sha256 "$inline"
fi
if [[ -n "$sidecar" ]]; then
  curl --proto '=https' --tlsv1.2 -fsSL "https://github.com/$REPO/releases/download/$TAG/$sidecar" -o "$TMPDIR/installer.sha256" || fail "advertised checksum unavailable"
  verify_sha256 "$(awk '{print $1}' "$TMPDIR/installer.sha256")"
fi

if ! grep -Eq '^#!.*(ba)?sh([[:space:]]|$)' < <(head -1 "$TMPDIR/install.sh") ||
   grep -Eqi 'placeholder|no release (is )?available' < <(head -10 "$TMPDIR/install.sh"); then
  fail "invalid installer"
fi

# --- 4. Stage ----------------------------------------------------------------------------
mkdir -p "$(dirname "${OUT}")"
cp -f "${TMPDIR}/install.sh" "${OUT}"
chmod +x "${OUT}"
log "staged yf-installer.sh (${TAG}) -> ${OUT}"
