#!/usr/bin/env bash

#
# Trust the local HTTPS certificate authority (CA) in the user's browsers.
#
# Usage:
#   From the repository root on the Docker host:
#     make trust-ssl-cert
#
# Details:
#   Adds the local CA to the browsers of the current user, and replaces a
#   previous one on Linux. Does not need root permissions.
#
#   Linux uses the Chrome, Chromium and Firefox certificate databases, macOS
#   the login keychain, and Windows (WSL or Git Bash) the trusted root
#   certificates of the user. macOS and Windows ask for a confirmation.
#
#   A virtual machine or a remote computer cannot change what the computer with
#   the browser trusts. There the script also prints commands for Windows.
#
# Requirements:
#   docker/nginx/ssl/local/rootCA.pem, created when the containers start. On
#   Linux certutil from NSS tools; when it is not installed, the one in the
#   development image is used with Docker Compose.
#
# Callers:
#   Makefile:
#     - `trust-ssl-cert` target.
#

set -euo pipefail

readonly NAME="Symfony Flex Backend local CA"

cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
ca="$PWD/docker/nginx/ssl/local/rootCA.pem"

if [[ ! -f "$ca" ]]; then
    echo "The local CA does not exist yet. Run make start first." >&2
    exit 1
fi

in_container() {
    docker compose run --rm --no-deps -T "$@"
}

# Run certutil for a certificate database directory.
nss() {
    local database=$1
    shift

    if command -v certutil > /dev/null 2>&1; then
        certutil -d "sql:$database" "$@"
    else
        in_container -v "$database:/nssdb" --entrypoint certutil php -d sql:/nssdb "$@"
    fi
}

trust_linux() {
    local database databases=()

    if ! command -v certutil > /dev/null 2>&1 \
        && ! in_container --entrypoint sh php -c 'command -v certutil' < /dev/null > /dev/null 2>&1; then
        echo "The development image is too old for this. Run make start-build once and try again." >&2
        exit 1
    fi

    # Chrome uses the first location when it exists, otherwise the second one.
    for database in "$HOME/.pki/nssdb" "${XDG_DATA_HOME:-$HOME/.local/share}/pki/nssdb" \
        "$HOME"/snap/chromium/current/.pki/nssdb; do
        if [[ -f "$database/cert9.db" ]]; then
            databases+=("$database")
        fi
    done

    if (( ${#databases[@]} == 0 )); then
        database="$HOME/.pki/nssdb"
        (umask 077 && mkdir -p "$database")
        nss "$database" -N --empty-password < /dev/null
        databases+=("$database")
    fi

    for database in "$HOME"/.mozilla/firefox/*/ "$HOME"/.config/mozilla/firefox/*/ \
        "$HOME"/snap/firefox/common/.mozilla/firefox/*/; do
        if [[ -f "${database}cert9.db" ]]; then
            databases+=("${database%/}")
        fi
    done

    for database in "${databases[@]}"; do
        # The same name can have more than one certificate.
        while nss "$database" -D -n "$NAME" < /dev/null > /dev/null 2>&1; do :; done
        nss "$database" -A -n "$NAME" -t "C,," -a < "$ca"
        echo "Trusted in $database"
    done
}

# The browser can be on another computer, for example on a VirtualBox host.
browser_can_be_elsewhere() {
    [[ -n "${SSH_CONNECTION:-}" ]] || systemd-detect-virt --quiet --vm 2> /dev/null
}

print_windows_command() {
    local line certificate=""

    while IFS= read -r line; do
        [[ "$line" == -----* ]] || certificate+=$line
    done < "$ca"

    echo
    echo "This is a virtual machine or a remote computer. If your browser is on Windows"
    echo "outside of it, run this once in PowerShell there, and restart the browser:"
    echo
    # The CA certificate is public, only its key is secret.
    # shellcheck disable=SC2016
    printf '$f="$env:TEMP\\symfony-flex-backend-ca.cer"; [IO.File]::WriteAllBytes($f, [Convert]::FromBase64String("%s")); certutil -user -addstore Root $f; Remove-Item $f\n' "$certificate"
    echo
    echo "If you cannot copy that, type this instead. Replace VM with the address that"
    echo "you use for SSH:"
    echo
    echo "scp \"${USER:-user}@VM:$ca\" .; certutil -user -addstore Root rootCA.pem"
    echo
    echo "Forward port 8000 to this computer, and use https://localhost:8000 there. For"
    echo "other systems and port forwarding, see docker/nginx/ssl/README.md."
}

trust_windows() {
    certutil.exe -user -addstore Root "$1"
}

case "$(uname -s)" in
    Darwin)
        security add-trusted-cert -r trustRoot -k "$HOME/Library/Keychains/login.keychain-db" "$ca"
        ;;
    MINGW* | MSYS*)
        # Keep Git Bash from changing the arguments to paths.
        MSYS2_ARG_CONV_EXCL='*' trust_windows "$(cygpath -w "$ca")"
        ;;
    Linux)
        if [[ -n "${WSL_DISTRO_NAME:-}" ]]; then
            trust_windows "$(wslpath -w "$ca")"
        else
            if browser_can_be_elsewhere; then
                # Also needed when the browsers of this computer cannot be changed.
                trap print_windows_command EXIT
            fi
            trust_linux
        fi
        ;;
    *)
        echo "Import $ca to your browser manually, see docker/nginx/ssl/README.md." >&2
        exit 1
        ;;
esac

echo "Done. Restart your browser and open https://localhost:8000"
