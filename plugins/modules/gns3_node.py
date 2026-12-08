#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_node
short_description: Create, change, start, stop and delete nodes of a GNS3 project
version_added: 0.1.0
description:
  - Makes sure a node exists in an opened GNS3 project, created from a template, with the
    position and settings given; or that it does not exist.
  - Starts, stops, suspends or restarts the node.
  - The module changes only the settings given in O(properties), O(x), O(y) and O(z).
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports what would change; creates, changes, starts and stops nothing.
  diff_mode:
    support: full
    description: Shows the settings given, before and after, and the node status.
options:
  project:
    description:
      - Name or id of the project. The project must be opened.
    type: str
    required: true
  name:
    description:
      - Name of the node. Node names are unique within a project.
    type: str
    required: true
  state:
    description:
      - V(present) creates the node when it is missing and applies the settings. The node
        stays running or stopped as it is.
      - V(started), V(stopped) and V(suspended) do what V(present) does and then put the
        node in that state. With V(stopped) the node stops before the settings change, since
        most settings of QEMU, IOU and Docker nodes change only on a stopped node.
      - V(restarted) does what V(present) does, then reloads a running node or starts a
        stopped one. It always reports a change.
      - V(absent) deletes the node and its links, locked or not.
    type: str
    choices: [present, absent, started, stopped, suspended, restarted]
    default: present
  template:
    description:
      - Name or id of the template to create the node from. Required when the node is
        created; ignored for an existing node.
    type: str
  compute_id:
    description:
      - Compute that runs a new node.
    type: str
    default: local
  x:
    description: Horizontal position on the canvas. A new node gets V(0) when not set.
    type: int
  y:
    description: Vertical position on the canvas. A new node gets V(0) when not set.
    type: int
  z:
    description: Layer of the node on the canvas.
    type: int
  properties:
    description:
      - Node settings in GNS3's names, for example C(console_type), C(ram), C(cpus),
        C(adapters), C(adapter_type), C(hda_disk_image), C(cdrom_image), C(options),
        C(mac_address), C(ports_mapping). Each goes where GNS3 expects it (top level or under
        the node type's properties); IOU C(adapters) means C(ethernet_adapters).
      - Only the settings that differ from the node's are sent.
      - The module fails when GNS3 does not apply a setting, for example a name the node
        type does not have.
    type: dict
  wait:
    description:
      - Wait until GNS3 reports the node in the requested state (V(started), V(stopped),
        V(suspended), V(restarted)). V(started) means the emulator runs; the device OS may
        need longer before its console or SSH answers.
    type: bool
    default: true
  wait_timeout:
    description: Seconds to wait with O(wait=true).
    type: int
    default: 120
notes:
  - The first use of a template with large disk images can keep GNS3 busy for minutes. The
    module waits up to 180 seconds for the create, then looks for the late node.
"""

EXAMPLES = r"""
- name: Router from a template, running
  chistokhinsv.gns3v3.gns3_node:
    project: ospf-lab
    name: R1
    template: Cisco IOSv
    x: -200
    y: 0
    state: started

- name: Linux host with more memory and a second disk (applied while stopped)
  chistokhinsv.gns3v3.gns3_node:
    project: ospf-lab
    name: ops1
    template: Ubuntu Cloud Guest
    state: stopped
    properties:
      ram: 4096
      cpus: 2
      adapters: 2
      hdb_disk_image: ops1-data.qcow2

- name: Remove a node
  chistokhinsv.gns3v3.gns3_node:
    project: ospf-lab
    name: R9
    state: absent
"""

RETURN = r"""
node:
  description:
    - The node as GNS3 returns it after the change. Empty when the node is absent, or would
      be created in check mode.
  returned: always
  type: dict
  sample:
    node_id: 5e3f0c1a-0000-4000-8000-000000000002
    name: R1
    node_type: qemu
    status: started
    console: 5001
    console_type: telnet
    x: -200
    y: 0
    properties:
      ram: 512
"""

import math

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    changed_properties,
    node_property,
)

WAIT_INTERVAL = 2.0


def wanted_settings(params):
    wanted = dict(params["properties"] or {})
    for key in ("x", "y", "z"):
        if params[key] is not None:
            wanted[key] = params[key]
    return wanted


def settings_of(node, keys):
    return {key: node_property(node, key) for key in keys}


def fail_unapplied(module, node, unapplied, result):
    result.update(node=node, unapplied=unapplied)
    module.fail_json(
        msg="GNS3 did not apply node settings: %s" % ", ".join(sorted(unapplied)), **result
    )


def wait_for(module, project_id, node, status):
    if not module.params["wait"]:
        return node
    attempts = max(1, math.ceil(module.params["wait_timeout"] / WAIT_INTERVAL))
    if not module.client.wait_for_node_status(
        project_id, node["node_id"], status, attempts=attempts, interval=WAIT_INTERVAL
    ):
        module.fail_json(
            msg="Node %r did not become %s within %s seconds"
            % (node["name"], status, module.params["wait_timeout"]),
            changed=True,
        )
    return module.client.get_node(project_id, node["node_id"])


def create(module, project, result):
    params = module.params
    if not params["template"]:
        module.fail_json(msg="Node %r does not exist; give template to create it" % params["name"])
    template = module.find_template(params["template"])
    if template is None:
        module.fail_json(msg="GNS3 template %r not found" % params["template"])
    result["changed"] = True
    if module.check_mode:
        return {}
    properties = dict(params["properties"] or {})
    if params["z"] is not None:
        properties["z"] = params["z"]
    created = module.client.add_node(
        project["project_id"],
        template["template_id"],
        x=params["x"] or 0,
        y=params["y"] or 0,
        name=params["name"],
        compute_id=params["compute_id"],
        properties=properties or None,
    )
    if created.unapplied:
        fail_unapplied(module, created.node, created.unapplied, result)
    return created.node


def apply_settings(module, project, node, result):
    wanted = wanted_settings(module.params)
    changes = changed_properties(node, wanted)
    if not changes:
        return node
    result["changed"] = True
    if module.check_mode:
        return node
    update = module.client.update_node_properties(
        project["project_id"], node["node_id"], changes, node_type=node.get("node_type")
    )
    if update.unapplied:
        fail_unapplied(module, update.node, update.unapplied, result)
    return update.node


def set_status(module, project, node, result):
    state = module.params["state"]
    client = module.client
    project_id = project["project_id"]
    status = node.get("status")
    if state == "restarted":
        result["changed"] = True
        if module.check_mode:
            return dict(node, status="started")
        if status == "started":
            client.reload_node(project_id, node["node_id"])
        else:
            client.start_node(project_id, node["node_id"])
        return wait_for(module, project_id, node, "started")
    target = {"started": "started", "stopped": "stopped", "suspended": "suspended"}.get(state)
    if target is None or status == target:
        return node
    result["changed"] = True
    if module.check_mode:
        return dict(node, status=target)
    action = {
        "started": client.start_node,
        "stopped": client.stop_node,
        "suspended": client.suspend_node,
    }[state]
    action(project_id, node["node_id"])
    return wait_for(module, project_id, node, target)


def run(module):
    params = module.params
    result = {"changed": False, "node": {}}
    project = module.get_opened_project(params["project"])
    node = module.find_node(project["project_id"], params["name"])
    keys = sorted(wanted_settings(params))

    if params["state"] == "absent":
        if node is not None:
            result["changed"] = True
            if module._diff:
                result["diff"] = {"before": {"name": node["name"]}, "after": {}}
            if not module.check_mode:
                if node.get("locked"):  # GNS3 refuses to delete a locked node
                    module.client.update_node(project["project_id"], node["node_id"], {"locked": False})
                module.client.delete_node(project["project_id"], node["node_id"])
        return result

    if node is None:
        before = {}
        node = create(module, project, result)
        if not node:  # check mode
            if module._diff:
                result["diff"] = {"before": {}, "after": wanted_settings(params)}
            return result
    else:
        before = dict(settings_of(node, keys), status=node.get("status"))
        if params["state"] == "stopped":
            node = set_status(module, project, node, result)
        node = apply_settings(module, project, node, result)

    node = set_status(module, project, node, result)
    result["node"] = node
    if module._diff:
        result["diff"] = {
            "before": before,
            "after": dict(
                wanted_settings(params) if module.check_mode else settings_of(node, keys),
                status=node.get("status"),
            ),
        }
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            project=dict(type="str", required=True),
            name=dict(type="str", required=True),
            state=dict(
                type="str",
                default="present",
                choices=["present", "absent", "started", "stopped", "suspended", "restarted"],
            ),
            template=dict(type="str"),
            compute_id=dict(type="str", default="local"),
            x=dict(type="int"),
            y=dict(type="int"),
            z=dict(type="int"),
            properties=dict(type="dict"),
            wait=dict(type="bool", default=True),
            wait_timeout=dict(type="int", default=120),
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
