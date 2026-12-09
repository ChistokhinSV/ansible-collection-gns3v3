#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_acl
short_description: Give a role to a GNS3 user or group on a path, or take it away
version_added: 0.3.0
description:
  - Makes sure one ACL entry (ACE) exists, or none. An entry gives a user or group a role
    on a path.
  - An entry is known by its user or group, role and path. O(allowed) and O(propagate) are
    its settings; the module changes them in place.
  - GNS3 3.0 can store the same entry more than once. With O(state=present) the module
    keeps one and deletes the others; with O(state=absent) it deletes them all.
  - Paths form a tree. An entry applies below its path too, unless O(propagate=false). The
    super admin passes every check.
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
    description: Shows the entry, before and after.
options:
  state:
    description:
      - V(present) creates the entry when it is missing and applies O(allowed) and
        O(propagate).
      - V(absent) deletes it. A user, group, role, project or pool that does not exist has
        no entry, so nothing changes.
    type: str
    choices: [present, absent]
    default: present
  user:
    description: Username or id of the user that gets the role.
    type: str
  group:
    description: Name or id of the user group that gets the role.
    type: str
  role:
    description: Name or id of the role, for example V(User) or V(Auditor).
    type: str
    required: true
  path:
    description:
      - The path the entry is on, for example V(/), V(/projects), V(/projects/<id>),
        V(/templates), V(/pools/<id>) or V(/access/users/<id>).
      - GNS3 refuses a path that fits none of its routes, but GNS3 3.0 takes an id that does
        not exist (C(/projects/<unknown id>)) and stores an entry that matches nothing.
        O(project) and O(pool) look the id up first.
      - C(/users/<id>), C(/groups/<id>) and C(/roles/<id>), as GNS3 lists them, are taken
        as C(/access/users/<id>) and so on.
    type: str
  project:
    description: Name or id of a project; the path is C(/projects/<project id>).
    type: str
  pool:
    description:
      - Name or id of a resource pool; the path is C(/pools/<pool id>). The entry covers
        every project in the pool (see M(chistokhinsv.gns3v3.gns3_pool)).
    type: str
  allowed:
    description: V(false) denies what the role allows instead of granting it.
    type: bool
    default: true
  propagate:
    description: V(false) applies the entry to the path only, not to the paths below it.
    type: bool
    default: true
"""

EXAMPLES = r"""
- name: Students may use one lab
  chistokhinsv.gns3v3.gns3_acl:
    group: students
    role: User
    project: ospf-lab

- name: An auditor may look at everything
  chistokhinsv.gns3v3.gns3_acl:
    user: auditor01
    role: Auditor
    path: /

- name: Deny one user the templates, even when a group allows them
  chistokhinsv.gns3v3.gns3_acl:
    user: student01
    role: Template manager
    path: /templates
    allowed: false

- name: Take the lab away again
  chistokhinsv.gns3v3.gns3_acl:
    group: students
    role: User
    project: ospf-lab
    state: absent
"""

RETURN = r"""
ace:
  description:
    - The entry as GNS3 returns it after the change. Empty when it is absent, or would be
      created in check mode.
  returned: always
  type: dict
  sample:
    ace_id: e4008a5c-0000-4000-8000-000000000007
    ace_type: group
    user_id: null
    group_id: 0d93a0e5-0000-4000-8000-000000000002
    role_id: b8b705e0-0000-4000-8000-000000000008
    path: /projects/1a2b3c4d-0000-4000-8000-000000000006
    allowed: true
    propagate: true
path:
  description: The path the entry is on, as GNS3 stores it.
  returned: when the user or group, the role and the path exist
  type: str
  sample: /projects/1a2b3c4d-0000-4000-8000-000000000006
removed:
  description:
    - Ids of the entries deleted (or that would be, in check mode). With O(state=present),
      copies of the entry that GNS3 stored more than once.
  returned: always
  type: list
  elements: str
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    acl_path,
)

SETTINGS = ("allowed", "propagate")


def find_path(module):
    """(the entry's path, what the options name) - path None when the project or pool named
    does not exist"""
    params = module.params
    if params["path"] is not None:
        return acl_path(params["path"]), params["path"]
    if params["project"] is not None:
        project = module.find_project(params["project"])
        path = "/projects/%s" % project["project_id"] if project else None
        return path, "project %r" % params["project"]
    pool = module.find_pool(params["pool"])
    path = "/pools/%s" % pool["resource_pool_id"] if pool else None
    return path, "pool %r" % params["pool"]


def run(module):
    params = module.params
    client = module.client
    present = params["state"] == "present"
    result = {"changed": False, "ace": {}, "removed": []}

    if params["user"] is not None:
        ace_type, id_key, ref = "user", "user_id", params["user"]
        subject = module.find_user(ref)
        label = subject["username"] if subject else ref
    else:
        ace_type, id_key, ref = "group", "group_id", params["group"]
        subject = module.find_group(ref)
        label = subject["name"] if subject else ref
    role = module.find_role(params["role"])
    path, path_label = find_path(module)

    missing = [
        text
        for text, item in (
            ("%s %r" % (ace_type, ref), subject),
            ("role %r" % params["role"], role),
            (path_label, path),
        )
        if item is None
    ]
    if missing:
        if present:
            module.fail_json(msg="GNS3 %s not found" % " and ".join(missing))
        return result
    result["path"] = path

    subject_id = subject["user_id"] if ace_type == "user" else subject["user_group_id"]
    matches = [
        ace
        for ace in client.find_aces(path=path, role_id=role["role_id"], **{id_key: subject_id})
        if ace.get("ace_type") == ace_type
    ]
    wanted = {key: params[key] for key in SETTINGS}
    view = {ace_type: label, "role": role["name"], "path": path}

    if not present:
        result["removed"] = [ace["ace_id"] for ace in matches]
        if matches:
            result["changed"] = True
            if module._diff:
                before = dict(view, **{key: matches[0].get(key) for key in SETTINGS})
                result["diff"] = {"before": before, "after": {}}
            if not module.check_mode:
                for ace in matches:
                    client.delete_ace(ace["ace_id"])
        return result

    if not matches:
        result["changed"] = True
        before = {}
        ace = {}
        if not module.check_mode:
            new = dict(wanted, ace_type=ace_type, role_id=role["role_id"], path=path)
            new[id_key] = subject_id
            ace = client.create_ace(new)
    else:
        # Keep a copy that already has the settings, so duplicates cost no update
        ace = next(
            (a for a in matches if all(a.get(k) == v for k, v in wanted.items())), matches[0]
        )
        before = dict(view, **{key: ace.get(key) for key in SETTINGS})
        duplicates = [a["ace_id"] for a in matches if a["ace_id"] != ace["ace_id"]]
        changes = {key: value for key, value in wanted.items() if ace.get(key) != value}
        if changes or duplicates:
            result.update(changed=True, removed=duplicates)
        if not module.check_mode:
            for ace_id in duplicates:
                client.delete_ace(ace_id)
            if changes:
                ace = client.update_ace(ace["ace_id"], changes)
        elif changes:
            ace = dict(ace, **changes)

    result["ace"] = ace
    if module._diff:
        result["diff"] = {"before": before, "after": dict(view, **wanted)}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            state=dict(type="str", default="present", choices=["present", "absent"]),
            user=dict(type="str"),
            group=dict(type="str"),
            role=dict(type="str", required=True),
            path=dict(type="str"),
            project=dict(type="str"),
            pool=dict(type="str"),
            allowed=dict(type="bool", default=True),
            propagate=dict(type="bool", default=True),
        ),
        mutually_exclusive=[("user", "group"), ("path", "project", "pool")],
        required_one_of=[("user", "group"), ("path", "project", "pool")],
        supports_check_mode=True,
    )
    try:
        result = run(module)
    except GNS3Error as err:
        module.fail_gns3(err)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
