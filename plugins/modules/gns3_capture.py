#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_capture
short_description: Start and stop packet captures on GNS3 links and save them as pcap files
version_added: 0.2.0
description:
  - Starts or stops the packet capture of a link in an opened GNS3 project.
  - With O(dest), saves what the capture has recorded to a pcap file on the host that runs
    the module (usually the Ansible controller). GNS3 streams a running capture from its
    first packet and keeps sending new ones; O(duration), O(idle) and O(max_bytes) end the
    file. Only whole packets are written, so Wireshark and tcpdump open it without a
    warning.
  - The link is given by O(link_id) or by O(endpoints), like in M(chistokhinsv.gns3v3.gns3_link).
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports whether the capture would start or stop; saves no file.
  diff_mode:
    support: full
    description: Shows whether the link captures, and to which file, before and after.
notes:
  - GNS3 captures only while a node on the link runs; starting a capture on a link between
    stopped nodes fails. A capture ends when a node of the link stops or reloads.
  - GNS3 writes the capture file from the first packet on; a capture that has seen no
    packet yet saves an empty file.
  - GNS3 streams a capture only while it runs. To save it, give O(dest) in the task that
    stops it (the module saves first, then stops), or with O(state=started).
  - On GNS3 3.0, removing all filters of a link or resuming a link without filters with
    M(chistokhinsv.gns3v3.gns3_link) creates the link again, which ends its capture.
options:
  project:
    description:
      - Name or id of the project. The project must be opened.
    type: str
    required: true
  link_id:
    description:
      - The link's id. Mutually exclusive with O(endpoints).
    type: str
  endpoints:
    description:
      - The two ends of the link. Mutually exclusive with O(link_id).
      - An end that gives only its node matches any port of that node; the module fails
        when more than one link fits.
    type: list
    elements: dict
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
      - V(started) starts a capture unless one runs. A running capture to another file than
        O(file_name) is stopped and started again.
      - V(stopped) stops the capture if one runs, after saving it to O(dest) when given.
    type: str
    choices: [started, stopped]
    default: started
  file_name:
    description:
      - Name of the capture file on the GNS3 server. GNS3 names it after the two ends when
        not given.
      - Only used with O(state=started).
    type: str
  data_link_type:
    description:
      - Link layer of the captured packets. V(DLT_EN10MB) is Ethernet; serial links use
        V(DLT_PPP_SERIAL), V(DLT_C_HDLC) or V(DLT_FRELAY), ATM links V(DLT_ATM_RFC1483).
      - Only used when a capture starts.
    type: str
    choices: [DLT_EN10MB, DLT_PPP_SERIAL, DLT_C_HDLC, DLT_FRELAY, DLT_ATM_RFC1483]
    default: DLT_EN10MB
  dest:
    description:
      - Local path to save the capture to, a pcap file. Its folder must exist.
      - Needs at least one of O(duration), O(idle) and O(max_bytes); without a limit GNS3
        would stream until the capture stops.
      - The file is replaced only when the capture differs from it.
      - Nothing is saved when no capture runs.
    type: path
  duration:
    description:
      - Seconds to save the capture for, at most.
    type: float
  idle:
    description:
      - End the file when no new packet came for this many seconds. GNS3 first sends
        everything captured so far, so a short value saves what the capture has recorded.
    type: float
  max_bytes:
    description:
      - Largest file size in bytes; the packet that would exceed it is left out.
    type: int
"""

EXAMPLES = r"""
- name: Capture between R1 and R2 (their only link)
  chistokhinsv.gns3v3.gns3_capture:
    project: ospf-lab
    endpoints:
      - {node: R1}
      - {node: R2}

- name: Some traffic to capture
  ansible.builtin.pause:
    seconds: 30

- name: Save the capture and stop it
  chistokhinsv.gns3v3.gns3_capture:
    project: ospf-lab
    endpoints:
      - {node: R1}
      - {node: R2}
    state: stopped
    dest: /tmp/r1-r2.pcap
    idle: 3
  register: capture

- name: Report
  ansible.builtin.debug:
    msg: "{{ capture.saved.packets }} packets in {{ capture.saved.dest }}"

- name: A one-minute capture of one port, saved while it keeps running
  chistokhinsv.gns3v3.gns3_capture:
    project: ospf-lab
    endpoints:
      - {node: R1, port: GigabitEthernet0/1}
      - {node: SW1, port: Ethernet3}
    file_name: r1-uplink.pcap
    dest: captures/r1-uplink.pcap
    duration: 60
"""

RETURN = r"""
link:
  description: The link as GNS3 returns it, after the change.
  returned: always
  type: dict
  sample:
    link_id: 0d6b5d9a-0000-4000-8000-000000000003
    capturing: true
    capture_file_name: r1-uplink.pcap
    capture_file_path: /opt/gns3/projects/1f4c0000-0000-4000-8000-000000000001/project-files/captures/r1-uplink.pcap
capturing:
  description: Whether the link captures after the task (in check mode, would capture).
  returned: always
  type: bool
  sample: true
capture_file_name:
  description: Name of the capture file on the GNS3 server; empty when no capture runs.
  returned: always
  type: str
  sample: r1-uplink.pcap
endpoints:
  description: Both ends of the link, with port names and numbers.
  returned: when the link was given by O(endpoints)
  type: list
  elements: dict
  sample:
    - {node: R1, node_id: 5e3f0c1a-0000-4000-8000-000000000002, adapter: 0, port_number: 1, port: Gi0/1}
    - {node: SW1, node_id: 7a1c2b3d-0000-4000-8000-000000000004, adapter: 0, port_number: 3, port: Ethernet3}
saved:
  description:
    - The pcap file written to O(dest). Empty when nothing was saved (no O(dest), no capture
      running, or check mode).
    - C(ended) says why the file ends - V(duration), V(idle), V(max_bytes) or
      V(capture_stopped) (the capture ended while it was saved).
    - C(packets) is null when GNS3 sent something else than pcap; it is saved unchanged.
    - C(changed) is false when the file already held the same capture.
  returned: always
  type: dict
  sample:
    dest: /tmp/r1-r2.pcap
    bytes: 18342
    packets: 154
    ended: idle
    changed: true
    checksum: 2b7e1516a1b2c3d4e5f60718293a4b5c6d7e8f90
"""

import filecmp
import os

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    LINK_ENDPOINT_OPTIONS,
    GNS3ConflictError,
    GNS3Error,
    GNS3Module,
    GNS3NotFoundError,
    check_endpoints,
    describe_port,
    find_endpoint_link,
)


def capture_state(link):
    """What the diff shows of a link's capture"""
    capturing = bool(link.get("capturing"))
    return {
        "capturing": capturing,
        "capture_file_name": (link.get("capture_file_name") or "") if capturing else "",
    }


def get_link(module, project_id):
    """The link of link_id or endpoints; fails the module when there is none"""
    params = module.params
    if params["link_id"] is not None:
        try:
            return module.client.get_link(project_id, params["link_id"]), None
        except GNS3NotFoundError:
            module.fail_json(msg="Link %s not found in the project" % params["link_id"])
    endpoints = params["endpoints"]
    check_endpoints(module, endpoints)
    topology = module.client.load_topology(project_id)
    link, ports = find_endpoint_link(module, topology, endpoints)
    described = [describe_port(port, end) for port, end in zip(ports, endpoints)]
    if link is None:
        module.fail_json(
            msg="No link connects %s and %s" % (endpoints[0]["node"], endpoints[1]["node"]),
            endpoints=described,
        )
    return link, described


def save(module, project_id, link_id):
    """Save the running capture to dest; returns the `saved` result"""
    params = module.params
    dest = os.path.abspath(params["dest"])
    parent = os.path.dirname(dest)
    if not os.path.isdir(parent):
        module.fail_json(msg="dest: folder %s does not exist" % parent)
    part = os.path.join(module.tmpdir, "capture.pcap")
    saved = module.client.download_capture(
        project_id,
        link_id,
        part,
        duration=params["duration"],
        idle=params["idle"],
        max_bytes=params["max_bytes"],
    )
    changed = not (os.path.isfile(dest) and filecmp.cmp(part, dest, shallow=False))
    checksum = module.sha1(part)
    if changed:
        module.atomic_move(part, dest)
    return {
        "dest": dest,
        "bytes": saved.bytes,
        "packets": saved.packets,
        "ended": saved.ended,
        "changed": changed,
        "checksum": checksum,
    }


def start(module, project_id, link_id):
    params = module.params
    try:
        return module.client.start_capture(
            project_id, link_id, params["file_name"], params["data_link_type"]
        )
    except GNS3ConflictError as err:
        module.fail_gns3(
            err, msg="GNS3 cannot capture on this link; a node on it must be running"
        )


def run(module, result):
    params = module.params
    if params["dest"] is not None and all(
        params[key] is None for key in ("duration", "idle", "max_bytes")
    ):
        module.fail_json(
            msg="dest needs duration, idle or max_bytes: GNS3 streams a capture until it stops"
        )

    project = module.get_opened_project(params["project"])
    project_id = project["project_id"]
    link, endpoints = get_link(module, project_id)
    if endpoints is not None:
        result["endpoints"] = endpoints
    result["link"] = link
    link_id = link["link_id"]
    before = capture_state(link)
    after = dict(before)

    if params["state"] == "started":
        file_name = params["file_name"]
        restart = (
            before["capturing"] and file_name is not None and file_name != before["capture_file_name"]
        )
        if not before["capturing"] or restart:
            result["changed"] = True
            after = {"capturing": True, "capture_file_name": file_name or ""}
            if not module.check_mode:
                if restart:
                    module.client.stop_capture(project_id, link_id)
                result["link"] = start(module, project_id, link_id)
                after = capture_state(result["link"])
        if params["dest"] is not None:
            if module.check_mode:
                result["changed"] = True
            else:
                result["saved"] = save(module, project_id, link_id)
                result["changed"] = result["changed"] or result["saved"]["changed"]
    elif before["capturing"]:
        result["changed"] = True
        after = {"capturing": False, "capture_file_name": ""}
        if not module.check_mode:
            if params["dest"] is not None:
                result["saved"] = save(module, project_id, link_id)
            module.client.stop_capture(project_id, link_id)
            result["link"] = module.client.get_link(project_id, link_id)
            after = capture_state(result["link"])

    result["capturing"] = after["capturing"]
    result["capture_file_name"] = after["capture_file_name"]
    if module._diff:
        result["diff"] = {"before": before, "after": after}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            project=dict(type="str", required=True),
            link_id=dict(type="str"),
            endpoints=dict(type="list", elements="dict", options=LINK_ENDPOINT_OPTIONS),
            state=dict(type="str", default="started", choices=["started", "stopped"]),
            file_name=dict(type="str"),
            data_link_type=dict(
                type="str",
                default="DLT_EN10MB",
                choices=["DLT_EN10MB", "DLT_PPP_SERIAL", "DLT_C_HDLC", "DLT_FRELAY", "DLT_ATM_RFC1483"],
            ),
            dest=dict(type="path"),
            duration=dict(type="float"),
            idle=dict(type="float"),
            max_bytes=dict(type="int"),
        ),
        mutually_exclusive=[("link_id", "endpoints")],
        required_one_of=[("link_id", "endpoints")],
        supports_check_mode=True,
    )
    result = {"changed": False, "link": {}, "saved": {}}
    try:
        run(module, result)
    except GNS3Error as err:
        module.fail_gns3(err, changed=result["changed"])
    module.exit_json(**result)


if __name__ == "__main__":
    main()
