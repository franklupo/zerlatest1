# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Corsinvest Srl
#
# The image of the runner on Forgejo and Gitea: what the workflows of zerla run with, and nothing else. They have only
# `run` steps (no action in JavaScript, so no Node): bash, git, python3 for the bot, the certificates for HTTPS.
FROM alpine:3.21
RUN apk add --no-cache bash git python3 ca-certificates
