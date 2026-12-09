#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_user
short_description: Create, change and delete GNS3 users
version_added: 0.3.0
description:
  - Makes sure a GNS3 user exists with the settings and group memberships given, or does
    not exist.
  - The module changes only the settings given. GNS3 never returns a password, so
    O(update_password) decides when the module sends one.
  - Deleting a user also deletes the ACL entries on its path (C(/access/users/<id>)), which
    GNS3 3.0 leaves behind. Its own ACL entries go with it.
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
    description: Shows the settings and groups given, before and after. Never the password.
options:
  name:
    description:
      - Username of the user to manage, the name it logs in with. GNS3 usernames are
        unique and have 3 or more letters, digits, V(_) and V(-).
      - Not O(username), which is the user the module logs in as.
    type: str
    required: true
  state:
    description:
      - V(present) creates the user when it is missing and applies the settings.
      - V(absent) deletes it. GNS3 refuses to delete the super admin.
    type: str
    choices: [present, absent]
    default: present
  user_password:
    description:
      - The user's password, 8 or more characters. Required to create the user.
      - See O(update_password) for an existing user.
      - Not O(password), which is the password the module logs in with.
    type: str
  update_password:
    description:
      - V(on_create) sends O(user_password) only when the user is created. A run that changes
        nothing else reports no change.
      - V(always) sends O(user_password) on every run and reports a change each time, because
        GNS3 cannot say whether the password differs.
    type: str
    choices: [always, on_create]
    default: on_create
  email:
    description: E-mail address. GNS3 refuses one that another user has.
    type: str
  full_name:
    description: Full name.
    type: str
  is_active:
    description: V(false) stops the user from logging in.
    type: bool
  groups:
    description:
      - Names or ids of the user groups the user is in.
      - With O(append=false) these become all of the user's groups; V([]) takes the user out
        of every group. Omitted, the groups stay as they are.
      - M(chistokhinsv.gns3v3.gns3_group) with O(chistokhinsv.gns3v3.gns3_group#module:members)
        sets the same memberships from the group's side.
    type: list
    elements: str
  append:
    description:
      - V(true) adds the user to O(groups) and keeps its other groups.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Student account in the students group
  chistokhinsv.gns3v3.gns3_user:
    name: student01
    user_password: "{{ student_password }}"
    full_name: Student 01
    email: student01@example.com
    groups: [students]

- name: Reset a password
  chistokhinsv.gns3v3.gns3_user:
    name: student01
    user_password: "{{ new_password }}"
    update_password: always

- name: Lock the account, keep it
  chistokhinsv.gns3v3.gns3_user:
    name: student01
    is_active: false

- name: Remove the account
  chistokhinsv.gns3v3.gns3_user:
    name: student01
    state: absent
"""

RETURN = r"""
user:
  description:
    - The user as GNS3 returns it after the change, without the password. Empty when it is
      absent, or would be created in check mode.
  returned: always
  type: dict
  sample:
    user_id: 3ee163ad-0000-4000-8000-000000000001
    username: student01
    email: student01@example.com
    full_name: Student 01
    is_active: true
    is_superadmin: false
groups:
  description: Names of the user's groups after the change, sorted.
  returned: always
  type: list
  elements: str
  sample: [students]
password_changed:
  description: Whether the module sent the password (or would, in check mode).
  returned: always
  type: bool
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    changed_values,
    plan_membership,
)

SETTINGS = ("email", "full_name", "is_active")


def view(user, groups):
    """What the diff shows"""
    state = {key: user.get(key) for key in SETTINGS}
    state["groups"] = sorted(groups)
    return state


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "user": {}, "groups": [], "password_changed": False}
    user = client.find_user(params["name"])

    if params["state"] == "absent":
        if user is not None:
            if user.get("is_superadmin"):
                module.fail_json(msg="GNS3 does not delete the super admin %r" % user["username"])
            groups = [g["name"] for g in client.get_user_groups(user["user_id"])]
            result["changed"] = True
            if module._diff:
                result["diff"] = {"before": view(user, groups), "after": {}}
            if not module.check_mode:
                client.delete_user(user["user_id"])
        return result

    wanted = {key: params[key] for key in SETTINGS}
    requested = None
    if params["groups"] is not None:
        requested = module.resolve_all("group", params["groups"])
    names = {g["user_group_id"]: g["name"] for g in requested or []}

    if user is None:
        if not params["user_password"]:
            module.fail_json(
                msg="User %r does not exist; give user_password to create it" % params["name"]
            )
        result.update(changed=True, password_changed=True)
        body = {key: value for key, value in wanted.items() if value is not None}
        body.update(username=params["name"], password=params["user_password"])
        current_groups = []
        if module.check_mode:
            user = {}
        else:
            user = client.create_user(body)
        before = {}
    else:
        current_groups = client.get_user_groups(user["user_id"])
        before = view(user, [g["name"] for g in current_groups])
        changes = changed_values(wanted, user)
        if params["user_password"] and params["update_password"] == "always":
            changes["password"] = params["user_password"]
            result["password_changed"] = True
        if changes:
            result["changed"] = True
            if module.check_mode:
                user = dict(user, **{k: v for k, v in changes.items() if k != "password"})
            else:
                user = client.update_user(user["user_id"], changes)

    names.update((g["user_group_id"], g["name"]) for g in current_groups)
    current_ids = [g["user_group_id"] for g in current_groups]
    group_ids = current_ids
    if requested is not None:
        group_ids, add, remove = plan_membership(
            current_ids, [g["user_group_id"] for g in requested], params["append"]
        )
        if add or remove:
            result["changed"] = True
            if not module.check_mode:
                for group_id in add:
                    client.add_group_member(group_id, user["user_id"])
                for group_id in remove:
                    client.remove_group_member(group_id, user["user_id"])
    if user and not module.check_mode:
        groups = [g["name"] for g in client.get_user_groups(user["user_id"])]
    else:
        groups = [names[i] for i in group_ids]

    result.update(user=user, groups=sorted(groups))
    if module._diff:
        after = view(user or wanted, groups)
        result["diff"] = {"before": before, "after": after}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            user_password=dict(type="str", no_log=True),
            update_password=dict(
                type="str", default="on_create", choices=["always", "on_create"], no_log=False
            ),
            email=dict(type="str"),
            full_name=dict(type="str"),
            is_active=dict(type="bool"),
            groups=dict(type="list", elements="str"),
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
