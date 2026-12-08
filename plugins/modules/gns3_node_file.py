#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_node_file
short_description: Write and fetch files of a GNS3 node
version_added: 0.1.0
description:
  - Writes a file of a node, from text or a local file, when its content differs; or saves
    a copy of a node file locally.
  - For Docker nodes O(path) is inside the container, relative to its root, for example
    C(etc/network/interfaces).
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
  - chistokhinsv.gns3v3.gns3.files
options:
  project:
    description: Name or id of the project. The project must be opened.
    type: str
    required: true
  node:
    description: Name or id of the node.
    type: str
    required: true
"""

EXAMPLES = r"""
- name: Static address of a Docker host
  chistokhinsv.gns3v3.gns3_node_file:
    project: ospf-lab
    node: pc1
    path: etc/network/interfaces
    content: |
      auto eth0
      iface eth0 inet static
          address 10.0.1.10
          netmask 255.255.255.0
          gateway 10.0.1.1

- name: Copy the file back
  chistokhinsv.gns3v3.gns3_node_file:
    project: ospf-lab
    node: pc1
    path: etc/network/interfaces
    dest: /tmp/pc1-interfaces
"""

RETURN = r"""
path:
  description: The file of the node.
  returned: always
  type: str
  sample: etc/network/interfaces
size:
  description: Size of the file written or fetched, in bytes.
  returned: always
  type: int
  sample: 120
dest:
  description: The local copy.
  returned: when O(dest) is set
  type: str
  sample: /tmp/pc1-interfaces
checksum:
  description: SHA-1 of the file fetched.
  returned: when O(dest) is set
  type: str
  sample: 2aae6c35c94fcfb415dbe95f408b9ce91ee846ed
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    FILE_ARGUMENT_SPEC,
    FILE_MODES,
    GNS3Error,
    GNS3Module,
    sync_file,
)


def run(module):
    client = module.client
    project = module.get_opened_project(module.params["project"])
    project_id = project["project_id"]
    node_id = module.get_node(project, module.params["node"])["node_id"]
    path = module.params["path"]
    return sync_file(
        module,
        lambda local: client.download_node_file(project_id, node_id, path, local),
        lambda data: client.write_node_file(project_id, node_id, path, data),
    )


def main():
    module = GNS3Module(
        argument_spec=dict(
            FILE_ARGUMENT_SPEC,
            project=dict(type="str", required=True),
            node=dict(type="str", required=True),
        ),
        supports_check_mode=True,
        **FILE_MODES
    )
    try:
        result = run(module)
    except GNS3Error as err:
        module.fail_gns3(err)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
