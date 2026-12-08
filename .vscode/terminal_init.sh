#!/usr/bin/env bash
# Terminal init: load user .bashrc then ensure the HA-UV environment is ready
# Referenced by .vscode/settings.json → terminal.integrated.profiles.linux

# 1. Load your standard aliases and paths
[[ -f "$HOME/.bashrc" ]] && source "$HOME/.bashrc"

# 2. Ensure uv is in the path (standard 2026 installation path)
export PATH="$HOME/.local/bin:$PATH"
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

# 3. Activate the repository-local .venv environment if available
if [[ -d "${PWD}/.venv" ]]; then
    source "${PWD}/.venv/bin/activate"
else
    echo "Warning: no repository venv found at ${PWD}/.venv. Run 'uv sync' to create it."
fi
