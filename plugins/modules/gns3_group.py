#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_group
short_description: Create and delete GNS3 user groups and set their members
version_added: 0.3.0
description:
  - Makes sure a user group exists with the members given, or does not exist.
  - Deleting a group also deletes the ACL entries on its path (C(/access/groups/<id>)),
    which GNS3 3.0 leaves behind. The group's own ACL entries go with it.
  - The built-in groups C(Administrators) and C(Users) cannot be deleted, but their members
    can be set.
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
    description: Shows the members, before and after.
options:
  name:
    description:
      - Group name. GNS3 group names are unique and have 3 or more letters, digits, V(_) and
        V(-).
    type: str
    required: true
  state:
    description:
      - V(present) creates the group when it is missing and sets the members.
      - V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  members:
    description:
      - Usernames or user ids of the members.
      - With O(append=false) they become all the members; V([]) empties the group. Omitted,
        the members stay as they are.
    type: list
    elements: str
  append:
    description:
      - V(true) adds O(members) and keeps the other members.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Students group with exactly these members
  chistokhinsv.gns3v3.gns3_group:
    name: students
    members: [student01, student02]

- name: Add one more, keep the others
  chistokhinsv.gns3v3.gns3_group:
    name: students
    members: [student03]
    append: true

- name: Remove the group
  chistokhinsv.gns3v3.gns3_group:
    name: students
    state: absent
"""

RETURN = r"""
group:
  description:
    - The group as GNS3 returns it. Empty when it is absent, or would be created in check
      mode.
  returned: always
  type: dict
  sample:
    user_group_id: 0d93a0e5-0000-4000-8000-000000000002
    name: students
    is_builtin: false
members:
  description: Usernames of the members after the change, sorted.
  returned: always
  type: list
  elements: str
  sample: [student01, student02]
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    plan_membership,
)


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "group": {}, "members": []}
    group = client.find_group(params["name"])

    if params["state"] == "absent":
        if group is not None:
            if group.get("is_builtin"):
                module.fail_json(msg="%r is a built-in group; GNS3 does not delete it" % group["name"])
            result["changed"] = True
            if module._diff:
                members = client.get_group_members(group["user_group_id"])
                result["diff"] = {
                    "before": {"members": sorted(u["username"] for u in members)},
                    "after": {},
                }
            if not module.check_mode:
                client.delete_group(group["user_group_id"])
        return result

    requested = None
    if params["members"] is not None:
        requested = module.resolve_all("user", params["members"])
    names = {u["user_id"]: u["username"] for u in requested or []}

    if group is None:
        result["changed"] = True
        current = []
        before = {}
        if not module.check_mode:
            group = client.create_group(params["name"])
    else:
        current = client.get_group_members(group["user_group_id"])
        before = {"members": sorted(u["username"] for u in current)}
    names.update((u["user_id"], u["username"]) for u in current)

    member_ids = [u["user_id"] for u in current]
    if requested is not None:
        member_ids, add, remove = plan_membership(
            member_ids, [u["user_id"] for u in requested], params["append"]
        )
        if add or remove:
            result["changed"] = True
            if not module.check_mode:
                client.set_group_members(group["user_group_id"], member_ids)
    if group is not None and not module.check_mode:
        members = [u["username"] for u in client.get_group_members(group["user_group_id"])]
    else:
        members = [names[i] for i in member_ids]

    result.update(group=group or {}, members=sorted(members))
    if module._diff:
        result["diff"] = {"before": before, "after": {"members": result["members"]}}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            members=dict(type="list", elements="str"),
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
