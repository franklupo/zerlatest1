<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 Corsinvest Srl -->

# Security

Zerla test 1 is run by Corsinvest. This page says how to report a security problem and what the registry does with it.
It is a starting text from Zerla: the registry edits it in `policies/security.md`.

## Report a problem

Write to a maintainer, privately. This registry has no address for it yet: open an issue of [franklupo/zerlatest1](https://github.com/franklupo/zerlatest1/issues) titled `security`, with no details, and ask for a private channel. Do not write the details in a public issue: a report stays private until it is fixed.

Write:

- the name and the version of the package, or the part of the registry (the bot, the index, the site);
- what happens, and how to see it happen;
- whether it is already public, and how to reach you.

| The problem | Who to tell first |
|---|---|
| a bug with a security effect in a package | its author, by the security policy of its repository; the registry when the author does not answer |
| a package that is malicious: it steals, destroys, hides what it does | the registry, at once |
| a package that takes the name of another to deceive | the registry |
| the registry itself: the bot, its token, the index, the archives, this site | the registry |

## What the registry does

1. It answers within 3 working days, and says what it will do.
2. **A malicious version** leaves the index, and its zip leaves the archive: `maola deps add` no longer finds it, and
   a project that has it in `maola.lock` fails to download it, on purpose. The name stays reserved, so nobody takes it
   again to reach the same projects.
3. **A vulnerable version** is marked `yanked` by its author, or by the registry when the author does not answer: a
   project that has it in `maola.lock` still builds, a new one does not pick it.
4. **A problem of the registry** is fixed first, then told, in an issue of [franklupo/zerlatest1](https://github.com/franklupo/zerlatest1) labelled `security`.

The registry does not check the code of a package for vulnerabilities. It checks where each version comes from (the
tag of the repository of its owner) and that the zip downloaded is the one published (`archive.sha256` and `hash` of
the index).
