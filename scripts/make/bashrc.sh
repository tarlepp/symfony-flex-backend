#!/usr/bin/env bash

#
# Configure interactive Bash shells in the development container.
#
# Usage:
#   Source as the interactive shell's startup file.
#
# Details:
#   Loads the user's Bash configuration first, then installs the repository
#   Make wrapper for commands run from the project root.
#
# Callers:
#   Makefile:
#     - `bash` target starts the PHP container shell with this rcfile.
#

if [ -f "$HOME/.bashrc" ]; then
    # shellcheck source=/dev/null
    source "$HOME/.bashrc"
fi

# shellcheck source=scripts/make/make-shell.sh
source "$(dirname "${BASH_SOURCE[0]}")/make-shell.sh"
