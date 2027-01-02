<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Usage

Zerla test 1 is run by Corsinvest for the packages of Maola. These are the rules of the names and of what is
published. It is a starting text from Zerla: the registry edits it in `policies/usage.md`.

## Names

- A name belongs to who proves it: a name under the host is of its account, a name under a domain is of who holds the
  domain (`.well-known/maola`, the TXT record, or the owners the registry trusts).
- The first one who proves a name and publishes takes it. A name is not sold, and not kept without code.
- A name that has had no version for 6 months after its registration may be freed.
- When a domain changes hands, the new holder proves it again, and the names under it pass to them; the versions
  already published stay as they are.

## Not allowed

- Malicious code, or code that hides what it does.
- A name chosen to be mistaken for another package, an organization or a person.
- Taking names in bulk, or to sell them.
- Using the registry as storage for files that are not a package.
- Content that breaks the law, or the rights of others.

## A version stays

A published version never changes and is not deleted: a project that has it in `maola.lock` must still find it. The
author marks it `yanked` to keep new projects away from it. The registry removes a version only for malicious code,
or when the law requires it.

A secret published by mistake (a token, a password) is not fixed by removing the version: it is already copied.
Revoke the secret, then publish a new version.

## Removing a package

When the registry removes a package (malicious code, the law, the rules above), its name goes to `reserved.toml` of
the registry, with the reason and the date: nobody else ever registers it, nor a name that starts with it. The
maintainers may free the name only on request of the same owner.

## Disputes

For a name, a transfer or a removal, open an issue on [franklupo/zerlatest1](https://github.com/franklupo/zerlatest1), or write to the issues of [franklupo/zerlatest1](https://github.com/franklupo/zerlatest1/issues). The registry decides,
and may refuse or remove what breaks these rules.
