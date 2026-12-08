#!/usr/bin/env bash
# Install crapper, dryer and mutator, the tools the ub-mode skill names, as uv tools in
# ~/.local/bin. Needs uv on PATH. setup.sh runs this, and so does CI (test.yml) before
# the ub-mode gate, so the commits are pinned here and nowhere else. Safe to re-run.
set -euo pipefail

PYTHON_VERSION=3.11
# github.com/unclebob/<name>. They are installed from GitHub, not PyPI: crapper is not
# published there, and PyPI's dryer and mutator are other projects.
CRAPPER_COMMIT=fdd0c01387e4211c74b23c2cdd11c06d90883838 # 2026-11-26
DRYER_COMMIT=ad371d460854b937039410d2c3889a4da94a753a   # 2026-11-25
MUTATOR_COMMIT=264dc965fa79b60942018143e7e323b517635a69 # 2026-11-26
# All three ask for tree-sitter-language-pack>=0.7 but call `download` and `get_parser`,
# which 2.0.0 (2026-12-06) removed. Drop this once upstream follows 2.x.
TREE_SITTER_PACK='tree-sitter-language-pack<2'

spec() { echo "$1 @ git+https://github.com/unclebob/$1@$2"; }
install() { uv tool install --quiet --python "$PYTHON_VERSION" --with "$TREE_SITTER_PACK" "$@"; }

install "$(spec crapper "$CRAPPER_COMMIT")"
install "$(spec dryer "$DRYER_COMMIT")"
# mutator imports crapper, so crapper goes into its environment too
install --with "$(spec crapper "$CRAPPER_COMMIT")" "$(spec mutator "$MUTATOR_COMMIT")"
