# What is this?

<a id="what-is-this"></a>

This document contains necessary information how you can use _your_ own custom
configuration for this application.

For AI-assisted changes to settings or Symfony service wiring, follow the
[application configuration skill](../.github/skills/update-application-configuration/SKILL.md).

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Prologue](#prologue)
    * [Creating custom files](#creating-custom-files)
    * [Detailed configuration](#detailed-configuration)
      * [Trusted proxies in production](#trusted-proxies-in-production)
    * [External links / resources](#external-links-resources)

## Prologue [ᐞ](#table-of-contents)

<a id="prologue"></a>

This application is using [Dotenv](https://symfony.com/doc/current/components/dotenv.html)
component parses `.env` files to make environment variables stored in them
accessible via `$_ENV` or `$_SERVER`.

To get basic knowledge how this works you should see [External links / resources](#external-links-resources)
section of this document.

Within this application we define _all_ environment specified settings to
separate `application.json` file that we can easily use with Symfony
configuration part.

## Creating custom files [ᐞ](#table-of-contents)

<a id="creating-custom-files"></a>

Starting to use custom configuration is quite easy, all you need to do is
following:

```bash
cp /app/.env /app/.env.local
cp /app/secrets/application.json /app/secrets/application.local.json
sed -i "s/application\.json/application\.local\.json/g" .env.local
```

OR

```bash
make local-configuration
```

With these commands you created _your own_ configuration that application will
use on next start up. So all that you need to do is to make necessary changes to
those newly created files.

Making necessary changes to those files should be quite self explanatory - just
take a look what those files contains. And most likely you only need to make
changes to that `secrets/application.local.json` file.

## Detailed configuration [ᐞ](#table-of-contents)

<a id="detailed-configuration"></a>

Below you can see all the current configuration values that are defined in
`application.json` and those are used on Symfony configuration files.

```bash
DATABASE_NAME                     = Self explanatory
DATABASE_URL                      = Self explanatory
JWT_SECRET_KEY                    = Where private JWT key is stored
JWT_PUBLIC_KEY                    = Where public JWT key is stored
JWT_PASSPHRASE                    = Used passphrase for that private key
CORS_ALLOW_ORIGIN                 = Which IP addresses are allowed to make CORS
                                    requests
REQUEST_LOG_SENSITIVE_PROPERTIES  = Which request parameters are "sensitive"
                                    ones, this prevent writing those to request
                                    log
TRUSTED_PROXIES                   = Comma separated IP addresses or subnets of
                                    the proxies whose `X-Forwarded-*` headers
                                    are trusted, see below for production
```

Doctrine connections default to `utf8mb4` in `config/packages/doctrine.yaml`,
independently of the table charset default. This avoids provisional platform
detection during charset inference when `DATABASE_URL` does not specify a server
version. The tracked database URLs omit `serverVersion`, letting Doctrine detect
the connected server's actual version. If a local or deployment URL sets
`serverVersion`, remove an outdated hint or update it to match that server.

Doctrine ORM uses its schema editor API for schema generation and comparison.

### Trusted proxies in production [ᐞ](#table-of-contents)

<a id="trusted-proxies-in-production"></a>

The default value `127.0.0.1,REMOTE_ADDR` is meant for local development.
`REMOTE_ADDR` stands for the address that the request comes from, so the
application trusts the `X-Forwarded-*` headers of every request. In production,
set `TRUSTED_PROXIES` to match your environment. Otherwise, clients that can
reach the application directly can choose the IP address, host and scheme that
it sees. The client IP address is used in the logs and in the check that binds a
JWT to the client.

Choose the value by what is in front of the bundled Nginx:

* **No proxy or load balancer:** `127.0.0.1`
* **Proxies with known addresses:** those addresses or subnets, for example
  `10.0.1.5,10.0.2.0/24`. Use the addresses that the bundled Nginx sees: a proxy
  on the Docker host usually has the gateway address of the Docker network, not
  `127.0.0.1`.
* **Proxy with a changing address:** `REMOTE_ADDR`, but only if nothing else can
  reach the application

Also note the following:

* The bundled Nginx passes the address of its own client to PHP, so it does not
  need to be listed.
* List every proxy that the request goes through. If one is missing, its address
  is used as the client address for all the users behind it.
* Configure every proxy to add the address of its own client to the end of the
  `X-Forwarded-For` header. Otherwise, clients can forge their IP address, or
  all users appear to share the address of the proxy.
* Configure the outermost proxy to overwrite or remove the `X-Forwarded-Host`,
  `X-Forwarded-Proto`, `X-Forwarded-Port` and `X-Forwarded-Prefix` headers that
  clients send, because the application uses those as they are.
* Changing the value can change the client IP addresses that the application
  sees. Users whose address changes need to log in again.

Set the value in the JSON file that `APPLICATION_CONFIG` points to, or with a
`TRUSTED_PROXIES` environment variable of the PHP container, which takes
precedence. See also
[How to Configure Symfony to Work behind a Load Balancer or a Reverse Proxy](https://symfony.com/doc/current/deployment/proxies.html).

## External links / resources [ᐞ](#table-of-contents)

<a id="external-links-resources"></a>

* [Changes to .env and how to update](https://symfony.com/doc/current/configuration/dot-env-changes.html)
* [New in Symfony 4.2: Define env vars per environment](https://symfony.com/blog/new-in-symfony-4-2-define-env-vars-per-environment)
* [How to Master and Create new Environments](https://symfony.com/doc/current/configuration/environments.html)
* [Configuring Symfony (and Environments)](https://symfony.com/doc/current/configuration.html)
* [Improvements to the Handling of .env Files for all Symfony Versions](https://symfony.com/blog/improvements-to-the-handling-of-env-files-for-all-symfony-versions)

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
