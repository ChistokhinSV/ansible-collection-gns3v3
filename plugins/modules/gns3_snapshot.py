#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_snapshot
short_description: Create, delete and restore snapshots of a GNS3 project
version_added: 0.1.0
description:
  - Makes sure a project snapshot with a given name exists or does not exist, or restores
    the project to it.
  - Snapshots are found by name. GNS3 gives every snapshot a new id each time it loads the
    project (restore, close and open), so ids are not kept between tasks.
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports what would change; creates, deletes and restores nothing.
  diff_mode:
    support: none
    description: The module returns no diff.
options:
  project:
    description: Name or id of the project.
    type: str
    required: true
  name:
    description:
      - Snapshot name. GNS3 allows several snapshots with one name; the module then fails
        instead of guessing.
    type: str
    required: true
  state:
    description:
      - V(present) creates the snapshot when there is none with this name. An existing
        snapshot is not refreshed; delete it first to take a new one.
      - V(absent) deletes it.
      - V(restored) brings the project back to the snapshot. It always reports a change.
        GNS3 stops the nodes and reloads the project, which is opened afterwards.
    type: str
    choices: [present, absent, restored]
    default: present
"""

EXAMPLES = r"""
- name: Baseline before the change
  chistokhinsv.gns3v3.gns3_snapshot:
    project: ospf-lab
    name: baseline

- name: Back to the baseline
  chistokhinsv.gns3v3.gns3_snapshot:
    project: ospf-lab
    name: baseline
    state: restored

- name: Take a fresh baseline
  block:
    - chistokhinsv.gns3v3.gns3_snapshot:
        project: ospf-lab
        name: baseline
        state: absent
    - chistokhinsv.gns3v3.gns3_snapshot:
        project: ospf-lab
        name: baseline
"""

RETURN = r"""
snapshot:
  description:
    - The snapshot. Empty when it is absent, or would be created in check mode.
  returned: always
  type: dict
  sample:
    snapshot_id: 3f2e1d0c-0000-4000-8000-000000000005
    name: baseline
    created_at: 1765187634
project:
  description: The project after the restore.
  returned: when O(state=restored) and not in check mode
  type: dict
  sample:
    project_id: 1b2c3d4e-0000-4000-8000-000000000001
    name: ospf-lab
    status: opened
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
)


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "snapshot": {}}
    project = module.get_project(params["project"])
    project_id = project["project_id"]
    snapshot = client.find_snapshot(project_id, params["name"])

    if params["state"] == "absent":
        if snapshot is not None:
            result["changed"] = True
            if not module.check_mode:
                client.delete_snapshot(project_id, snapshot["snapshot_id"])
        return result

    if params["state"] == "restored":
        if snapshot is None:
            module.fail_json(
                msg="Snapshot %r not found in GNS3 project %r" % (params["name"], project["name"])
            )
        result["changed"] = True
        result["snapshot"] = snapshot
        if not module.check_mode:
            result["project"] = client.restore_snapshot(project_id, snapshot["snapshot_id"])
            # The reload gave the snapshot a new id
            result["snapshot"] = client.find_snapshot(project_id, params["name"]) or snapshot
        return result

    if snapshot is None:
        result["changed"] = True
        if not module.check_mode:
            snapshot = client.create_snapshot(project_id, params["name"])
    result["snapshot"] = snapshot or {}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            project=dict(type="str", required=True),
            name=dict(type="str", required=True),
            state=dict(
                type="str", default="present", choices=["present", "absent", "restored"]
            ),
        ),
        supports_check_mode=True,
    )
    try:
        result = run(module)
    except GNS3Error as err:
        module.fail_gns3(err)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
