#!/usr/bin/env bash
# Build Eidolon's livekit-agents wheel from the committed tree.
#
#   eidolon/build_wheel.sh            # -> eidolon/dist/livekit_agents-<base>+eidolon.<N>-py3-none-any.whl
#
# The version is stamped only into a staged copy: livekit/agents/version.py in git keeps
# upstream's value, so syncing with upstream never conflicts on it.
#   <base> = upstream's __version__ on this commit (e.g. 1.7.1)
#   <N>    = commits since the tag livekit-agents@<base> (our patch series, docs and tests)
# 1.7.1+eidolon.N satisfies both ">=1.7.1,<1.8" (Channel) and ">=1.7.1"
# (livekit-plugins-openai), so the plugins stay upstream's.
set -euo pipefail

repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
cd "$repo"

if ! git diff --quiet HEAD -- livekit-agents || [ -n "$(git ls-files --others --exclude-standard livekit-agents)" ]; then
  echo "error: livekit-agents/ has uncommitted changes; a wheel is built from a commit" >&2
  exit 1
fi

base=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' livekit-agents/livekit/agents/version.py)
tag="livekit-agents@${base}"
if ! git rev-parse -q --verify "refs/tags/${tag}" >/dev/null; then
  echo "error: tag ${tag} not found (git fetch upstream --tags)" >&2
  exit 1
fi
commit=$(git rev-parse HEAD)
n=$(git rev-list --count "${tag}..HEAD")
version="${base}+eidolon.${n}"

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
git archive HEAD livekit-agents | tar -x -C "$stage"
version_py="$stage/livekit-agents/livekit/agents/version.py"
sed -i.orig "s/^__version__ = \".*\"$/__version__ = \"${version}\"/" "$version_py"
rm -f "${version_py}.orig"
grep -q "^__version__ = \"${version}\"$" "$version_py"

out="$repo/eidolon/dist"
mkdir -p "$out"
uv build --wheel --out-dir "$stage/dist" "$stage/livekit-agents" >&2
wheel=$(ls "$stage"/dist/livekit_agents-*.whl)
name=$(basename "$wheel")
case "$name" in
  "livekit_agents-${version}-py3-none-any.whl") ;;
  *) echo "error: unexpected wheel name ${name}" >&2; exit 1 ;;
esac
mv "$wheel" "$out/$name"

sha=$(shasum -a 256 "$out/$name" | cut -d' ' -f1)
cat >"$out/$name.json" <<EOF
{
  "wheel": "$name",
  "version": "$version",
  "sha256": "$sha",
  "upstream_tag": "$tag",
  "commit": "$commit",
  "branch": "$(git branch --show-current)"
}
EOF
echo "$out/$name"
