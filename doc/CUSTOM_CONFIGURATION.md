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
```

`REQUEST_LOG_SENSITIVE_PROPERTIES` names are compared case-insensitively against
the end of property names in headers, JSON bodies, form data, and query strings.
For example, `token` also matches `access_token`, `accessToken`, and
`apiKey.token`, but not `tokenType`. JSON and query strings inside string values
are masked too. Masked values are shown as `*** REPLACED ***`, also inside
URL-encoded data.

Malformed JSON is masked on a best-effort basis, so a secret can remain in the
log if its name or quoting is not recognized. XML, plain text, multipart bodies,
and values that are URL-encoded twice are not covered. Changing this value or
the masking does not clean existing log rows.

Doctrine connections default to `utf8mb4` in `config/packages/doctrine.yaml`,
independently of the table charset default. This avoids provisional platform
detection during charset inference when `DATABASE_URL` does not specify a server
version. The tracked database URLs omit `serverVersion`, letting Doctrine detect
the connected server's actual version. If a local or deployment URL sets
`serverVersion`, remove an outdated hint or update it to match that server.

Doctrine ORM uses its schema editor API for schema generation and comparison.

## External links / resources [ᐞ](#table-of-contents)

<a id="external-links-resources"></a>

* [Changes to .env and how to update](https://symfony.com/doc/current/configuration/dot-env-changes.html)
* [New in Symfony 4.2: Define env vars per environment](https://symfony.com/blog/new-in-symfony-4-2-define-env-vars-per-environment)
* [How to Master and Create new Environments](https://symfony.com/doc/current/configuration/environments.html)
* [Configuring Symfony (and Environments)](https://symfony.com/doc/current/configuration.html)
* [Improvements to the Handling of .env Files for all Symfony Versions](https://symfony.com/blog/improvements-to-the-handling-of-env-files-for-all-symfony-versions)

---

[Back to previous](README.md) - [Back to main README.md](../README.md)
