#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_info
short_description: Read the GNS3 server version, computes, projects, templates and images, and one project's contents
version_added: 0.1.0
description:
  - Returns what O(gather) asks for, and for O(project) its nodes, links, drawings and
    snapshots.
  - Changes nothing.
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: The module changes nothing; it runs the same in check mode.
  diff_mode:
    support: none
    description: The module returns no diff.
options:
  gather:
    description:
      - What to read from the server.
    type: list
    elements: str
    choices: [version, computes, projects, templates, images]
    default: [version, projects]
  project:
    description:
      - Name or id of a project whose details, nodes, links, drawings and snapshots to read.
      - Read them from an opened project. GNS3 may list nothing for a closed one.
    type: str
"""

EXAMPLES = r"""
- name: Server version and projects
  chistokhinsv.gns3v3.gns3_info:
  register: gns3

- name: Show the projects
  ansible.builtin.debug:
    msg: "{{ gns3.projects | map(attribute='name') | list }}"

- name: Everything about one lab
  chistokhinsv.gns3v3.gns3_info:
    gather: [templates]
    project: ospf-lab
  register: lab

- name: Consoles of running nodes
  ansible.builtin.debug:
    msg: "{{ item.name }}: telnet {{ item.console_host }} {{ item.console }}"
  loop: "{{ lab.nodes | selectattr('status', 'equalto', 'started') }}"
"""

RETURN = r"""
version:
  description: The server version and settings GNS3 reports.
  returned: when V(version) is in O(gather)
  type: dict
  sample: {version: 3.0.6, controller_host: 127.0.0.1, local: false}
computes:
  description: Computes of the controller.
  returned: when V(computes) is in O(gather)
  type: list
  elements: dict
projects:
  description: All projects, opened and closed.
  returned: when V(projects) is in O(gather)
  type: list
  elements: dict
templates:
  description: All templates.
  returned: when V(templates) is in O(gather)
  type: list
  elements: dict
images:
  description: Disk images on the server.
  returned: when V(images) is in O(gather)
  type: list
  elements: dict
project:
  description: The project O(project) names.
  returned: when O(project) is set
  type: dict
nodes:
  description: Nodes of O(project).
  returned: when O(project) is set
  type: list
  elements: dict
links:
  description: Links of O(project).
  returned: when O(project) is set
  type: list
  elements: dict
drawings:
  description:
    - Drawings of O(project). Each has a C(name) key, from its SVG (see
      M(chistokhinsv.gns3v3.gns3_drawing)), or null.
  returned: when O(project) is set
  type: list
  elements: dict
snapshots:
  description: Snapshots of O(project).
  returned: when O(project) is set
  type: list
  elements: dict
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    drawing_name,
)


def run(module):
    client = module.client
    params = module.params
    result = {"changed": False}
    readers = {
        "version": client.get_version,
        "computes": client.get_computes,
        "projects": client.get_projects,
        "templates": client.get_templates,
        "images": client.get_images,
    }
    for key in params["gather"]:
        result[key] = readers[key]()

    if params["project"]:
        project = module.get_project(params["project"])
        project_id = project["project_id"]
        result["project"] = project
        result["nodes"] = client.get_nodes(project_id)
        result["links"] = client.get_links(project_id)
        result["drawings"] = [
            dict(drawing, name=drawing_name(str(drawing.get("svg", ""))))
            for drawing in client.get_drawings(project_id)
        ]
        result["snapshots"] = client.get_snapshots(project_id)
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            gather=dict(
                type="list",
                elements="str",
                default=["version", "projects"],
                choices=["version", "computes", "projects", "templates", "images"],
            ),
            project=dict(type="str"),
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
