#!/bin/sh
# Entry point of the dev image. The collection is mounted read-only at /src;
# ansible-test needs it under ansible_collections/<namespace>/<name>, so it is
# copied there first.
#
#   sanity [args]       ansible-test sanity
#   units [args]        ansible-test units
#   integration [args]  ansible-test integration (needs GNS3_HOST, GNS3_PASSWORD, ...)
#   changelog [args]    antsibull-changelog, run in /src (mount it read-write)
#   build               collection tarball into /src (mount it read-write)
#   shell               a shell in the copied collection
#
# A gns3v3 source tree mounted at /gns3v3 is installed over the released one.
set -eu

dest=/root/ansible_collections/chistokhinsv/gns3v3
python_version=$(python -c 'import sys; print("%d.%d" % sys.version_info[:2])')

if [ -d /gns3v3 ]; then
    rm -rf /tmp/gns3v3-src
    cp -r /gns3v3 /tmp/gns3v3-src
    pip install --quiet --no-deps --root-user-action=ignore /tmp/gns3v3-src
fi

copy_collection() {
    mkdir -p "$dest"
    rsync -a --delete --exclude tests/output --exclude '*.tar.gz' /src/ "$dest/"
    # Files from a Windows bind mount all look executable; ansible-test refuses that.
    find "$dest" -path "$dest/.git" -prune -o -type f -exec chmod 0644 {} +
    find "$dest" -path "$dest/.git" -prune -o -type d -exec chmod 0755 {} +
    # ...except the scripts of script targets, which ansible-test runs
    find "$dest/tests/integration/targets" -name runme.sh -exec chmod 0755 {} +
    git config --global --add safe.directory "$dest"
    if [ -d "$dest/.git" ]; then
        git -C "$dest" config core.fileMode false
    fi
}

# docker --env-file keeps the quotes of dotenv values; drop them
eval "$(python /usr/local/lib/gns3_env.py exports)"

write_integration_config() {
    python /usr/local/lib/gns3_env.py config "$dest/tests/integration/integration_config.yml"
}

command=${1:-sanity}
[ $# -gt 0 ] && shift

case "$command" in
    sanity)
        copy_collection
        cd "$dest"
        exec ansible-test sanity --local --requirements --python "$python_version" "$@"
        ;;
    units)
        copy_collection
        cd "$dest"
        exec ansible-test units --local --requirements --python "$python_version" "$@"
        ;;
    integration)
        copy_collection
        write_integration_config
        cd "$dest"
        exec ansible-test integration --local --allow-unsupported --python "$python_version" "$@"
        ;;
    changelog)
        cd /src
        exec antsibull-changelog "$@"
        ;;
    build)
        # From the copy: its file modes are normalised, the Windows mount's are not
        copy_collection
        cd "$dest"
        exec ansible-galaxy collection build --force --output-path /src
        ;;
    shell)
        copy_collection
        cd "$dest"
        exec bash
        ;;
    *)
        exec "$command" "$@"
        ;;
esac
