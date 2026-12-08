# Development tasks; each runs dev/run.sh, which runs the dev image (dev/Dockerfile).
# ansible-test needs a POSIX controller and the ansible_collections/<namespace>/<name>
# layout, so every test runs in that image. See dev/run.sh for the environment it reads.

set shell := ["bash", "-cu"]
# Git for Windows bash: System32 bash.exe is WSL
set windows-shell := ["C:/Program Files/Git/bin/bash.exe", "-cu"]
set positional-arguments

# List recipes
default:
    @just --list

# ansible-test sanity (extra args go to ansible-test)
sanity *args:
    bash dev/run.sh sanity "$@"

# ansible-test units
units *args:
    bash dev/run.sh units "$@"

# ansible-test integration against a real GNS3 server (creates and removes ansible-it-* objects)
integration *args:
    bash dev/run.sh integration "$@"

# antsibull-changelog (e.g. just changelog lint, just changelog release)
changelog *args:
    bash dev/run.sh changelog "$@"

# Shell in the dev image, collection copied in place
shell:
    bash dev/run.sh shell

# Build the collection tarball (chistokhinsv-gns3v3-<version>.tar.gz in this folder)
build:
    bash dev/run.sh build
