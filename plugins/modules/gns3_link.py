#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_link
short_description: Connect and disconnect ports of GNS3 nodes, set link filters, suspend links
version_added: 0.1.0
description:
  - Makes sure a link between two ports exists or does not exist in an opened GNS3 project.
  - A port is given by its name (C(Gi0/0), C(eth1), C(Ethernet2)) or by adapter and port
    number. The order of the two ends does not matter.
  - An existing link can also be found by its two node names alone, when only one link
    connects them.
  - Sets the link's filters (delay, packet loss, corruption, BPF, ...) and suspends or resumes
    it.
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description:
      - Checks the ports and the filters and reports what would change; changes nothing.
      - The filters of a link that does not exist yet cannot be checked, because GNS3 lists
        the filters a link can run only for an existing link.
  diff_mode:
    support: full
    description: Shows the link's state, filters and suspension before and after.
notes:
  - GNS3 3.0 never clears a link's filters in place, and a link without filters that GNS3
    resumes keeps dropping every packet (both fixed in GNS3 3.1). On GNS3 3.0 the gns3v3
    library therefore deletes the link and creates it again between the same ports when
    O(filters) removes the last filter, and when O(suspend=false) resumes a link without
    filters. The link then has a new C(link_id), a capture on it ends, and the module
    returns RV(recreated) and RV(previous_link_id).
options:
  project:
    description:
      - Name or id of the project. The project must be opened.
    type: str
    required: true
  endpoints:
    description:
      - The two ends of the link.
      - To create a link, name the port of both ends.
      - An end that gives only its node matches any port of that node. This finds an
        existing link by its node names; the module fails when more than one link fits.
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
  filters:
    description:
      - The whole set of filters the link should run, each filter type mapped to its list of
        values; filters not listed are removed. V({}) removes them all. Not given, the
        filters stay as they are.
      - Common types are C(delay) (latency ms, jitter ms), C(packet_loss) (percent),
        C(corrupt) (percent), C(frequency_drop) (every Nth packet, V(-1) drops all) and
        C(bpf) (an expression; packets that match are dropped). One value may be given
        without a list.
      - The module checks the set against the filters the link offers (GNS3 lists them per
        link) and fails on an unknown type or a value out of range. A filter whose first
        value is V(0) or empty is off and left out.
      - GNS3 runs filters on links with at least one VPCS, Qemu, Docker, IOU, Dynamips,
        VMware, VirtualBox, cloud or NAT end; a link between two switches has none.
      - Ignored with O(state=absent).
    type: dict
  suspend:
    description:
      - V(true) suspends the link (it stays in the topology but carries no traffic), V(false)
        resumes it. Not given, the link stays as it is.
      - Ignored with O(state=absent).
    type: bool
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

- name: A slow, lossy WAN link between R1 and R2 (the only link between them)
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - node: R1
      - node: R2
    filters:
      delay: [80, 10]
      packet_loss: 2
  register: wan

- name: Drop OSPF on the link
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: R1}
      - {node: R2}
    filters:
      bpf: ip proto 89

- name: Remove every filter (GNS3 3.0 creates the link again, with a new link_id)
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: R1}
      - {node: R2}
    filters: {}
  register: cleared

- name: Cut the link without removing it
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: R1, port: Gi0/1}
      - {node: R2, port: Gi0/1}
    suspend: true

- name: Restore it
  chistokhinsv.gns3v3.gns3_link:
    project: ospf-lab
    endpoints:
      - {node: R1, port: Gi0/1}
      - {node: R2, port: Gi0/1}
    suspend: false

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
    - The link as GNS3 returns it, after the changes. Empty when there is none, or it would
      be created in check mode.
  returned: always
  type: dict
  sample:
    link_id: 0d6b5d9a-0000-4000-8000-000000000003
    filters: {delay: [80, 10], packet_loss: [2]}
    suspend: false
    capturing: false
    nodes:
      - {node_id: 5e3f0c1a-0000-4000-8000-000000000002, adapter_number: 0, port_number: 0}
      - {node_id: 7a1c2b3d-0000-4000-8000-000000000004, adapter_number: 0, port_number: 1}
endpoints:
  description:
    - Both ends as resolved from the project, with port names and numbers.
    - An end given by its node alone has only C(node) while no link was found.
  returned: always
  type: list
  elements: dict
  sample:
    - {node: R1, node_id: 5e3f0c1a-0000-4000-8000-000000000002, adapter: 0, port_number: 0, port: Gi0/0}
    - {node: SW1, node_id: 7a1c2b3d-0000-4000-8000-000000000004, adapter: 0, port_number: 1, port: Ethernet1}
recreated:
  description:
    - True when GNS3 3.0 needed the link deleted and created again (see the notes). The new
      link_id is in RV(link).
  returned: always
  type: bool
  sample: false
previous_link_id:
  description: The link_id the link had before it was created again.
  returned: when RV(recreated) is true
  type: str
  sample: 0d6b5d9a-0000-4000-8000-000000000003
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    LINK_ENDPOINT_OPTIONS,
    GNS3Error,
    GNS3Module,
    check_endpoints,
    check_link_filters,
    describe_port,
    find_endpoint_link,
    normalize_link_filters,
)


def link_state(link):
    """What the diff shows of a link"""
    if link is None:
        return {"state": "absent"}
    return {
        "state": "present",
        "filters": normalize_link_filters(link.get("filters") or {}),
        "suspend": bool(link.get("suspend")),
    }


def apply_changes(module, project_id, link, filters, suspend):
    """Set filters and suspension; returns the link (with a new link_id if GNS3 3.0 needed
    it created again)

    Order: removing the last filter of a link being resumed goes after the resume, anything
    else first. On GNS3 3.0 both clearing filters and resuming a link without filters
    create the link again; this order needs it once instead of twice.
    """
    client = module.client
    steps = []
    if filters is not None:
        steps.append("filters")
    if suspend is not None:
        if suspend is False and filters == {}:
            steps.insert(0, "suspend")
        else:
            steps.append("suspend")
    for step in steps:
        link_id = link["link_id"]
        if step == "filters":
            # Checked against the link's available filters already
            link = client.set_link_filters(project_id, link_id, filters, check=False)
        elif suspend:
            link = client.suspend_link(project_id, link_id)
        else:
            link = client.resume_link(project_id, link_id)
    return link


def run(module, result):
    params = module.params
    endpoints = params["endpoints"]
    check_endpoints(module, endpoints)

    project = module.get_opened_project(params["project"])
    project_id = project["project_id"]
    topology = module.client.load_topology(project_id)
    link, ports = find_endpoint_link(module, topology, endpoints)
    result["endpoints"] = [describe_port(port, end) for port, end in zip(ports, endpoints)]
    before = link_state(link)

    if params["state"] == "absent":
        if link is not None:
            result["changed"] = True
            if not module.check_mode:
                module.client.delete_link(project_id, link["link_id"])
        after = link_state(None)
    elif link is None:
        if ports[0] is None or ports[1] is None:
            module.fail_json(
                msg="No link connects %s and %s; to create one, name the port of both ends"
                % (endpoints[0]["node"], endpoints[1]["node"]),
                endpoints=result["endpoints"],
            )
        topology.check_connect(ports[0], ports[1])
        result["changed"] = True
        try:
            wanted_filters = normalize_link_filters(params["filters"] or {})
        except (TypeError, ValueError):  # checked once the link exists
            wanted_filters = params["filters"]
        after = {"state": "present", "filters": wanted_filters, "suspend": bool(params["suspend"])}
        if not module.check_mode:
            spec = {"nodes": [ports[0].api(), ports[1].api()]}
            if params["suspend"]:
                spec["suspend"] = True
            link = module.client.create_link(project_id, spec)
            result["link"] = link
            if params["filters"]:
                filters = check_link_filters(
                    params["filters"],
                    module.client.get_available_link_filters(project_id, link["link_id"]),
                    link["link_id"],
                )
                if filters:
                    result["link"] = apply_changes(module, project_id, link, filters, None)
            after = link_state(result["link"])
    else:
        result["link"] = link
        filters = None
        if params["filters"] is not None:
            filters = check_link_filters(
                params["filters"],
                module.client.get_available_link_filters(project_id, link["link_id"]),
                link["link_id"],
            )
            if filters == before["filters"]:
                filters = None
        suspend = params["suspend"]
        if suspend is not None and suspend == before["suspend"]:
            suspend = None
        after = dict(before)
        if filters is not None:
            after["filters"] = filters
        if suspend is not None:
            after["suspend"] = suspend
        if filters is not None or suspend is not None:
            result["changed"] = True
            if not module.check_mode:
                result["link"] = apply_changes(module, project_id, link, filters, suspend)
                after = link_state(result["link"])
        if result["link"]["link_id"] != link["link_id"]:
            result["recreated"] = True
            result["previous_link_id"] = link["link_id"]
            result["msg"] = (
                "GNS3 3.0 needed the link deleted and created again; its new link_id is %s"
                % result["link"]["link_id"]
            )

    if module._diff:
        result["diff"] = {"before": before, "after": after}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            project=dict(type="str", required=True),
            endpoints=dict(
                type="list",
                elements="dict",
                required=True,
                options=LINK_ENDPOINT_OPTIONS,
            ),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            filters=dict(type="dict"),
            suspend=dict(type="bool"),
        ),
        supports_check_mode=True,
    )
    result = {"changed": False, "link": {}, "endpoints": [], "recreated": False}
    try:
        run(module, result)
    except GNS3Error as err:
        # A link created before a later step failed is still reported
        module.fail_gns3(err, changed=result["changed"], link=result["link"])
    module.exit_json(**result)


if __name__ == "__main__":
    main()
