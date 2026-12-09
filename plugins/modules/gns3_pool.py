#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_pool
short_description: Create and delete GNS3 resource pools and set their projects
version_added: 0.3.0
description:
  - Makes sure a resource pool exists with the projects given, or does not exist.
  - A pool groups projects, so that one ACL entry on its path (C(/pools/<id>), see
    M(chistokhinsv.gns3v3.gns3_acl)) covers all of them. Pools hold projects only.
  - A project can be in several pools. Taking it out of this pool leaves it in the others
    (GNS3 3.0 takes it out of every pool; the module puts it back).
  - A project in a pool is hidden from users whose rights come from an entry on
    C(/projects); give them an entry on the pool instead.
  - Deleting a pool keeps its projects, and they stay in their other pools. It also
    deletes the ACL entries on the pool's path, which GNS3 3.0 leaves behind and GNS3 3.1
    needs gone before the pool.
  - GNS3 3.0 keeps a record of a project after its pool or the project is deleted, which
    hides the project and stops a later project of the same name from joining any pool
    (500). gns3v3 0.9.0 removes these records when this collection deletes a pool or a
    project, and renews them when it renames a project. A record left by other tools can
    be removed with the gns3v3 C(remove_pool_record) method.
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports what would change; creates, changes and deletes nothing.
  diff_mode:
    support: full
    description: Shows the projects, before and after.
options:
  name:
    description:
      - Pool name. GNS3 pool names are unique and have 3 or more letters, digits, V(_) and
        V(-).
    type: str
    required: true
  state:
    description:
      - V(present) creates the pool when it is missing and sets its projects.
      - V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  projects:
    description:
      - Names or ids of the projects in the pool. Opened and closed projects both count.
      - With O(append=false) they become all of the pool's projects; V([]) empties the pool.
        Omitted, the projects stay as they are.
    type: list
    elements: str
  append:
    description:
      - V(true) adds O(projects) and keeps the pool's others.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Pool of the course labs
  chistokhinsv.gns3v3.gns3_pool:
    name: course-labs
    projects: [ospf-lab, bgp-lab]

- name: Students may use every lab in the pool
  chistokhinsv.gns3v3.gns3_acl:
    group: students
    role: User
    pool: course-labs

- name: Remove the pool (the projects stay)
  chistokhinsv.gns3v3.gns3_pool:
    name: course-labs
    state: absent
"""

RETURN = r"""
pool:
  description:
    - The pool as GNS3 returns it. Empty when it is absent, or would be created in check
      mode.
  returned: always
  type: dict
  sample:
    resource_pool_id: 5b6c7d8e-0000-4000-8000-000000000005
    name: course-labs
projects:
  description:
    - The pool's projects after the change, as GNS3 lists them (C(resource_id) is the
      project id). A project deleted since it was added stays listed.
  returned: always
  type: list
  elements: dict
  sample:
    - resource_id: 1a2b3c4d-0000-4000-8000-000000000006
      resource_type: project
      name: ospf-lab
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    plan_membership,
)


def names_of(resources):
    return sorted(r.get("name") or r["resource_id"] for r in resources)


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "pool": {}, "projects": []}
    pool = client.find_pool(params["name"])

    if params["state"] == "absent":
        if pool is not None:
            result["changed"] = True
            if module._diff:
                resources = client.get_pool_resources(pool["resource_pool_id"])
                result["diff"] = {"before": {"projects": names_of(resources)}, "after": {}}
            if not module.check_mode:
                client.delete_pool(pool["resource_pool_id"])
        return result

    requested = None
    if params["projects"] is not None:
        requested = module.resolve_all("project", params["projects"])
    resources = {
        p["project_id"]: {"resource_id": p["project_id"], "resource_type": "project", "name": p["name"]}
        for p in requested or []
    }

    if pool is None:
        result["changed"] = True
        current = []
        before = {}
        if not module.check_mode:
            pool = client.create_pool(params["name"])
    else:
        current = client.get_pool_resources(pool["resource_pool_id"])
        before = {"projects": names_of(current)}
    resources.update((r["resource_id"], r) for r in current)

    project_ids = [r["resource_id"] for r in current]
    if requested is not None:
        project_ids, add, remove = plan_membership(
            project_ids, [p["project_id"] for p in requested], params["append"]
        )
        if add or remove:
            result["changed"] = True
            if not module.check_mode:
                client.set_pool_resources(pool["resource_pool_id"], project_ids)
    if pool is not None and not module.check_mode:
        projects = client.get_pool_resources(pool["resource_pool_id"])
    else:
        projects = [resources[i] for i in project_ids]

    result.update(pool=pool or {}, projects=projects)
    if module._diff:
        result["diff"] = {"before": before, "after": {"projects": names_of(projects)}}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            projects=dict(type="list", elements="str"),
            append=dict(type="bool", default=False),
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
