#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_role
short_description: Create, change and delete GNS3 roles and set their privileges
version_added: 0.3.0
description:
  - Makes sure a role exists with the description and privileges given, or does not exist.
  - A role is a set of privileges such as C(Project.Audit) or C(Node.Console). An ACL entry
    (M(chistokhinsv.gns3v3.gns3_acl)) gives a role to a user or group on a path.
  - Deleting a role also deletes the ACL entries on its path (C(/access/roles/<id>)), which
    GNS3 3.0 leaves behind. ACL entries that give the role go with it.
  - GNS3 refuses to rename, describe or delete its built-in roles (C(Administrator),
    C(User), C(Auditor) and others), but lets their privileges change. That changes what
    every ACL entry with the role allows.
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
    description: Shows the description and privileges, before and after.
options:
  name:
    description: Role name. GNS3 role names are unique.
    type: str
    required: true
  state:
    description:
      - V(present) creates the role when it is missing and applies the settings.
      - V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  description:
    description: Description of the role.
    type: str
  privileges:
    description:
      - Names (V(Project.Audit)) or ids of the role's privileges.
      - With O(append=false) they become all of the role's privileges; V([]) leaves it
        none. Omitted, the privileges stay as they are.
      - M(chistokhinsv.gns3v3.gns3_info) with V(privileges) in
        O(chistokhinsv.gns3v3.gns3_info#module:gather) lists the names.
    type: list
    elements: str
  append:
    description:
      - V(true) adds O(privileges) and keeps the role's others.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Role that may look at projects and use consoles
  chistokhinsv.gns3v3.gns3_role:
    name: lab-operator
    description: Open consoles, start and stop nodes
    privileges:
      - Project.Audit
      - Node.Audit
      - Node.Console
      - Node.PowerMgmt

- name: Also allow packet captures
  chistokhinsv.gns3v3.gns3_role:
    name: lab-operator
    privileges: [Link.Audit, Link.Capture]
    append: true

- name: Remove the role and the ACL entries that give it
  chistokhinsv.gns3v3.gns3_role:
    name: lab-operator
    state: absent
"""

RETURN = r"""
role:
  description:
    - The role as GNS3 returns it after the change, with its C(privileges). Empty when it is
      absent, or would be created in check mode.
  returned: always
  type: dict
  sample:
    role_id: fe44eb06-0000-4000-8000-000000000003
    name: lab-operator
    description: Open consoles, start and stop nodes
    is_builtin: false
    privileges:
      - privilege_id: 7a1c2b3d-0000-4000-8000-000000000004
        name: Node.Console
        description: Access to node consoles
privileges:
  description: Names of the role's privileges after the change, sorted.
  returned: always
  type: list
  elements: str
  sample: [Node.Audit, Node.Console, Node.PowerMgmt, Project.Audit]
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    plan_membership,
    resolve_privileges,
)


def view(description, privileges):
    return {"description": description, "privileges": sorted(privileges)}


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "role": {}, "privileges": []}
    role = client.find_role(params["name"])

    if params["state"] == "absent":
        if role is not None:
            if role.get("is_builtin"):
                module.fail_json(msg="%r is a built-in role; GNS3 does not delete it" % role["name"])
            result["changed"] = True
            if module._diff:
                before = view(role.get("description"), [p["name"] for p in role.get("privileges", [])])
                result["diff"] = {"before": before, "after": {}}
            if not module.check_mode:
                client.delete_role(role["role_id"])
        return result

    known = client.get_privileges()
    names = {p["privilege_id"]: p["name"] for p in known}
    requested = None
    if params["privileges"] is not None:
        requested = resolve_privileges(known, params["privileges"])

    description = params["description"]
    if role is None:
        result["changed"] = True
        current = []
        before = {}
        if not module.check_mode:
            role = client.create_role(params["name"], description)
    else:
        current = [p["privilege_id"] for p in role.get("privileges", [])]
        before = view(role.get("description"), [names.get(i, i) for i in current])
        if description is not None and description != role.get("description"):
            if role.get("is_builtin"):
                module.fail_json(
                    msg="%r is a built-in role; GNS3 does not change its description" % role["name"]
                )
            result["changed"] = True
            if module.check_mode:
                role = dict(role, description=description)
            else:
                role = client.update_role(role["role_id"], {"description": description})

    privilege_ids = current
    if requested is not None:
        privilege_ids, add, remove = plan_membership(current, requested, params["append"])
        if add or remove:
            result["changed"] = True
            if not module.check_mode:
                client.set_role_privileges(role["role_id"], privilege_ids)
    if role is not None and not module.check_mode:
        role = client.get_role(role["role_id"])
        privileges = [p["name"] for p in role.get("privileges", [])]
    else:
        privileges = [names.get(i, i) for i in privilege_ids]

    result.update(role=role or {}, privileges=sorted(privileges))
    if module._diff:
        after_description = role.get("description") if role else description
        result["diff"] = {"before": before, "after": view(after_description, privileges)}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            description=dict(type="str"),
            privileges=dict(type="list", elements="str"),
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
