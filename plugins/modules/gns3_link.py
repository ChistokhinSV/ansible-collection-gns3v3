#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_link
short_description: Connect and disconnect ports of GNS3 nodes
version_added: 0.1.0
description:
  - Makes sure a link between two ports exists or does not exist in an opened GNS3 project.
  - A port is given by its name (C(Gi0/0), C(eth1), C(Ethernet2)) or by adapter and port
    number. The order of the two ends does not matter.
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Checks the ports and reports what would change; connects nothing.
  diff_mode:
    support: none
    description: The module returns no diff.
options:
  project:
    description:
      - Name or id of the project. The project must be opened.
    type: str
    required: true
  endpoints:
    description:
      - The two ends of the link.
    type: list
    elements: dict
    required: true
    suboptions:
      node:
        description: Node name.
        type: str
        required: true
      port:
        description:
          - Port name as GNS3 shows it (case-sensitive). Mutually exclusive with O(endpoints[].adapter).
        type: str
      adapter:
        description:
          - Adapter number. Switches and hubs have all their ports on adapter V(0).
        type: int
      port_number:
        description:
          - Port number on O(endpoints[].adapter).
        type: int
        default: 0
  state:
    description:
      - V(present) connects the two ports unless they are linked to each other already. It
        fails when either port is linked to something else.
      - V(absent) removes the link between the two ports when there is one.
    type: str
    choices: [present, absent]
    default: present
"""

EXAMPLES = r"""
- name: R1 Gi0/0 to switch port 1
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - node: R1
        port: GigabitEthernet0/0
      - node: SW1
        port: Ethernet1

- name: Link by adapter and port numbers
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: R1, adapter: 1}
      - {node: R2, adapter: 1}

- name: All links of a topology
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: "{{ item.0 }}", port: "{{ item.1 }}"}
      - {node: "{{ item.2 }}", port: "{{ item.3 }}"}
  loop:
    - [R1, Gi0/1, R2, Gi0/1]
    - [R2, Gi0/2, R3, Gi0/2]

- name: Disconnect
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: R1, port: Gi0/0}
      - {node: SW1, port: Ethernet1}
    state: absent
"""

RETURN = r"""
link:
  description:
    - The link as GNS3 returns it. Empty when there is none, or it would be created in
      check mode.
  returned: always
  type: dict
  sample:
    link_id: 0d6b5d9a-0000-4000-8000-000000000003
    nodes:
      - {node_id: 5e3f0c1a-0000-4000-8000-000000000002, adapter_number: 0, port_number: 0}
      - {node_id: 7a1c2b3d-0000-4000-8000-000000000004, adapter_number: 0, port_number: 1}
endpoints:
  description: Both ends as resolved from the project, with port names and numbers.
  returned: always
  type: list
  elements: dict
  sample:
    - {node: R1, node_id: 5e3f0c1a-0000-4000-8000-000000000002, adapter: 0, port_number: 0, port: Gi0/0}
    - {node: SW1, node_id: 7a1c2b3d-0000-4000-8000-000000000004, adapter: 0, port_number: 1, port: Ethernet1}
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
)


def resolve(topology, end):
    if end["port"] is not None:
        return topology.port_by_spec(end["node"], end["port"])
    return topology.port_by_spec(end["node"], (end["adapter"], end["port_number"]))


def describe(port):
    return {
        "node": port.node_name,
        "node_id": port.node_id,
        "adapter": port.adapter,
        "port_number": port.port,
        "port": port.name,
    }


def run(module):
    params = module.params
    result = {"changed": False, "link": {}}
    if len(params["endpoints"]) != 2:
        module.fail_json(msg="endpoints must name exactly two ports")
    for end in params["endpoints"]:
        if (end["port"] is None) == (end["adapter"] is None):
            module.fail_json(msg="endpoint %r: give either port or adapter" % end["node"])

    project = module.get_opened_project(params["project"])
    topology = module.client.load_topology(project["project_id"])
    a, b = (resolve(topology, end) for end in params["endpoints"])
    result["endpoints"] = [describe(a), describe(b)]
    link = topology.find_link(a, b)

    if params["state"] == "absent":
        if link is not None:
            result["changed"] = True
            if not module.check_mode:
                module.client.delete_link(project["project_id"], link["link_id"])
        return result

    if link is not None:
        result["link"] = link
        return result
    topology.check_connect(a, b)
    result["changed"] = True
    if not module.check_mode:
        result["link"] = module.client.create_link(
            project["project_id"], {"nodes": [a.api(), b.api()]}
        )
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            project=dict(type="str", required=True),
            endpoints=dict(
                type="list",
                elements="dict",
                required=True,
                options=dict(
                    node=dict(type="str", required=True),
                    port=dict(type="str"),
                    adapter=dict(type="int"),
                    port_number=dict(type="int", default=0),
                ),
            ),
            state=dict(type="str", default="present", choices=["present", "absent"]),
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
