#!/usr/bin/env bash
# Role lab on the throwaway project ansible-it-lab: check mode, build, idempotency, prune,
# bad topologies and teardown with a backup
set -eux

config=(-i "${INVENTORY_PATH}" -e @../../integration_config.yml)
backup="${OUTPUT_DIR:-/tmp}/ansible-it-lab.gns3project"

lab() { ansible-playbook "${config[@]}" lab.yml "$@"; }
check() { ansible-playbook "${config[@]}" checks.yml -e "step=$1" "${@:2}"; }

# lab <changes> args: run the role and require exactly that many changed tasks
lab_changes() {
    local want=$1 out
    shift
    out=$(lab "$@")
    echo "$out"
    echo "$out" | grep -Eq "localhost +: ok=[0-9]+ +changed=${want} +unreachable=0 +failed=0"
}

trap 'lab -e lab_state=absent || true' EXIT

lab -e lab_state=absent
lab_changes 1 --check            # reports the project it would create, nothing more
check missing
lab
check built
lab_changes 0                    # a second run changes nothing
lab_changes 0 --check
check drift
lab_changes 0                    # without lab_prune what it does not list stays
check drifted
lab_changes 2 -e lab_prune=true --check   # the link task and the node task; recaps count tasks
check drifted
lab -e lab_prune=true
check built
lab_changes 0 -e lab_prune=true
check invalid
lab -e lab_state=absent -e "lab_backup_dest=${backup}"
check missing -e "backup=${backup}"
lab_changes 0 -e lab_state=absent -e "lab_backup_dest=${backup}"
