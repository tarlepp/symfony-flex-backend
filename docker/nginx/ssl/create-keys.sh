#!/usr/bin/env bash

#
# Create or renew the HTTPS certificates of the local development environment.
#
# Usage:
#   From the repository root on the Docker host:
#     make generate-ssl-cert
#   Direct invocation from the repository root inside the PHP container:
#     bash docker/nginx/ssl/create-keys.sh
#
# Inputs:
#   Optional target directory, used by the regression tests. Defaults to the
#   Git-ignored docker/nginx/ssl/local directory.
#
# Details:
#   Creates a certificate authority (CA) for this computer and a certificate
#   for localhost signed by it. Valid files are kept, so the CA needs to be
#   trusted only once. The localhost certificate is renewed with the same CA
#   when it expires within 30 days.
#
#   The CA is valid for about 27 years. The localhost certificate is valid for
#   825 days, because Apple devices reject certificates that are valid longer.
#
# Requirements:
#   Bash and OpenSSL 3.
#
# Callers:
#   Makefile:
#     - `generate-ssl-cert` target.
#   Docker:
#     - `compose.yaml` runs it in the `certificates` service before Nginx starts.
#

set -euo pipefail

readonly CA_DAYS=10000
readonly CERTIFICATE_DAYS=825
readonly RENEW_BEFORE_DAYS=30

source_directory=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
config="$source_directory/openssl.cnf"
directory=${1:-"$source_directory/local"}
project_directory=$(cd "$source_directory/../../.." && pwd)

# Check that a certificate has its own key and is valid for given days.
usable() {
    local certificate=$1 key=$2 days=$3

    [[ -f "$certificate" && -f "$key" ]] \
        && openssl x509 -in "$certificate" -noout -checkend "$((days * 86400))" > /dev/null 2>&1 \
        && [[ "$(openssl x509 -in "$certificate" -noout -pubkey 2> /dev/null)" \
            == "$(openssl pkey -in "$key" -pubout 2> /dev/null)" ]]
}

create_key() {
    openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out "$1"
}

umask 077
mkdir -p "$directory"
cd "$directory"

temporary=$(mktemp -d ./.new.XXXXXX)
trap 'rm -rf -- "$temporary"' EXIT

# The CA must outlive every certificate that is signed with it.
if ! usable rootCA.pem rootCA.key "$CERTIFICATE_DAYS"; then
    create_key "$temporary/rootCA.key"
    openssl req -x509 -new -key "$temporary/rootCA.key" -sha256 -days "$CA_DAYS" \
        -config "$config" -extensions ca \
        -subj "/O=Symfony Flex Backend/CN=Symfony Flex Backend local CA" \
        -out "$temporary/rootCA.pem"
    chmod 644 "$temporary/rootCA.pem"
    mv -f "$temporary/rootCA.key" "$temporary/rootCA.pem" .

    echo "Created a new local CA: ${directory#"$project_directory/"}/rootCA.pem"
    echo "Run make trust-ssl-cert once on your computer to get rid of browser warnings."
fi

if ! usable tls.crt tls.key "$RENEW_BEFORE_DAYS" \
    || ! openssl verify -CAfile rootCA.pem tls.crt > /dev/null 2>&1; then
    create_key "$temporary/tls.key"
    openssl req -new -key "$temporary/tls.key" -config "$config" -subj "/CN=localhost" \
        -out "$temporary/tls.csr"
    openssl x509 -req -in "$temporary/tls.csr" -CA rootCA.pem -CAkey rootCA.key \
        -set_serial "0x$(openssl rand -hex 16)" -sha256 -days "$CERTIFICATE_DAYS" \
        -extfile "$config" -extensions server -out "$temporary/tls.crt"
    chmod 644 "$temporary/tls.crt"
    mv -f "$temporary/tls.key" "$temporary/tls.crt" .

    echo "Created a new certificate for localhost, valid for $CERTIFICATE_DAYS days."
fi
