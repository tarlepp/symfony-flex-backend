# What is this?

<a id="what-is-this"></a>

This folder contains the tooling for the HTTPS certificates that are used in the
local development environment.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Local HTTPS certificates](#local-https-certificates)
    * [When certificates are created](#when-certificates-are-created)
    * [Trusting the certificates](#trusting-the-certificates)
    * [Browser on another computer](#browser-on-another-computer)
      * [WSL](#wsl)
      * [VirtualBox and remote computers](#virtualbox-and-remote-computers)
    * [Starting over](#starting-over)

## Local HTTPS certificates [ᐞ](#table-of-contents)

<a id="local-https-certificates"></a>

Each computer has its own certificates in the Git-ignored
`docker/nginx/ssl/local/` directory:

| File | Purpose | Valid |
| --- | --- | --- |
| `rootCA.pem` | Certificate authority (CA), trusted once | About 27 years |
| `rootCA.key` | Private key of the CA, needed for renewals | |
| `tls.crt` | Certificate for the addresses below | 825 days |
| `tls.key` | Private key of that certificate | |

The certificate covers `localhost`, `app.localhost`, `127.0.0.1` and `::1`. It
is renewed on start when it expires within 30 days. The CA stays the same, so
you don't need to trust anything again. The shorter time is used because Apple
devices reject certificates that are valid longer than 825 days.

The CA can only be used for the addresses of your own computer, so it cannot be
misused for other sites. Still, never commit or share the `.key` files, and do
not use these certificates in _production_.

Earlier versions of this repository contained a shared CA and its private key.
If you trusted that CA, remove it from your browser or system. Its private key
is public in the Git history.

## When certificates are created [ᐞ](#table-of-contents)

<a id="when-certificates-are-created"></a>

The `certificates` service of `compose.yaml` runs `create-keys.sh` and exits.
Nginx waits for it.

| Command | Certificates |
| --- | --- |
| `make start`, `make daemon` | Created or renewed when needed |
| `make start-build`, `make daemon-build` | Created or renewed when needed |
| Opening the Dev Container | Created or renewed when needed |
| `make generate-ssl-cert` | Same, in the running PHP container |
| `make start-prod`, `make daemon-prod` | Not used, Nginx serves plain HTTP |

None of these commands replaces a valid CA. Rebuilding the containers keeps it
too, because the files are on your computer and not in a Docker image.

A new CA is created only when `rootCA.pem` or `rootCA.key` is missing, they
don't belong together, or the CA is about to expire. The command output tells
when that happens, and you need to trust the new CA. Nginx reads the certificate
only when it starts, so restart the containers after `make generate-ssl-cert`.

## Trusting the certificates [ᐞ](#table-of-contents)

<a id="trusting-the-certificates"></a>

Run this once from the repository root on the Docker host, after the containers
have been started:

```bash
make trust-ssl-cert
```

Restart your browser and open `https://localhost:8000`. There should be no
security warning anymore. The command doesn't need root permissions, and you
need to run it again only if a new CA is created.

| System | What the command does |
| --- | --- |
| Linux | Adds the CA to Chrome, Chromium and Firefox |
| macOS | Adds the CA to your login keychain, macOS asks to confirm |
| Windows (WSL, Git Bash) | Adds the CA for your user, Windows asks to confirm |

If your development image was built before this command existed, run
`make start-build` once first.

You can also import `docker/nginx/ssl/local/rootCA.pem` in the certificate
settings of your browser, or accept the warning each time the browser shows it.

## Browser on another computer [ᐞ](#table-of-contents)

<a id="browser-on-another-computer"></a>

### WSL [ᐞ](#table-of-contents)

<a id="wsl"></a>

Run `make trust-ssl-cert` inside WSL. It adds the CA to Windows, so Windows
browsers trust it. A Linux browser inside WSL needs a manual import.

### VirtualBox and remote computers [ᐞ](#table-of-contents)

<a id="virtualbox-and-remote-computers"></a>

A virtual machine cannot change what its host trusts, so do these once:

1. Forward port `8000` to the same port of the virtual machine. In VirtualBox
   with a NAT network, use _Settings_ → _Network_ → _Port Forwarding_, set the
   host IP to `127.0.0.1` and leave the guest IP empty. For a remote computer,
   or any machine with SSH, use `ssh -L 8000:localhost:8000 user@machine`.
2. Run `make trust-ssl-cert` in the virtual machine. It also prints a command
   that contains the CA. Paste it to PowerShell on Windows and confirm. If the
   clipboard doesn't work, type the shorter `scp` command that is printed after
   it. It needs SSH access to the virtual machine; add `-P <port>` after `scp`
   if SSH uses another port than 22.
3. Restart the browser and open `https://localhost:8000` on the host.

Use `localhost` and not the IP address of the virtual machine, because the
certificate is not valid for that address.

If the host is macOS or Linux, copy `docker/nginx/ssl/local/rootCA.pem` there
and import it in the keychain or in the certificate settings of the browser.
Never copy `rootCA.key`.

## Starting over [ᐞ](#table-of-contents)

<a id="starting-over"></a>

To get a new CA and certificate, for example if a key has leaked, run from the
repository root on the Docker host:

```bash
make stop
rm -r docker/nginx/ssl/local
make daemon
make trust-ssl-cert
```

On Linux the last command replaces the previous CA. On macOS and Windows, remove
the previous one yourself.

---

[Back to previous](../../README.md) - [Back to main README.md](../../../README.md)
