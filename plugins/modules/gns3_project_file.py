#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_project_file
short_description: Write and fetch files in a GNS3 project folder
version_added: 0.1.0
description:
  - Writes a file into the folder of a GNS3 project, from text or a local file, when its
    content differs; or saves a copy of a project file locally.
  - O(path) is relative to the project folder, for example C(README.txt) or
    C(project-files/qemu/<node_id>/hda_disk.qcow2).
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
  - chistokhinsv.gns3v3.gns3.files
options:
  project:
    description: Name or id of the project.
    type: str
    required: true
"""

EXAMPLES = r"""
- name: Lab notes in the project
  chistokhinsv.gns3v3.gns3_project_file:
    project: ospf-lab
    path: README.txt
    content: |
      Management: 10.0.0.0/24, R1 .1, R2 .2

- name: Keep a copy of the topology file
  chistokhinsv.gns3v3.gns3_project_file:
    project: ospf-lab
    path: ospf-lab.gns3
    dest: /srv/backup/ospf-lab.gns3
"""

RETURN = r"""
path:
  description: The file on the GNS3 server.
  returned: always
  type: str
  sample: README.txt
size:
  description: Size of the file written or fetched, in bytes.
  returned: always
  type: int
  sample: 42
dest:
  description: The local copy.
  returned: when O(dest) is set
  type: str
  sample: /srv/backup/ospf-lab.gns3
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
    project_id = module.get_project(module.params["project"])["project_id"]
    path = module.params["path"]
    return sync_file(
        module,
        lambda local: client.download_project_file(project_id, path, local),
        lambda data: client.write_project_file(project_id, path, data),
    )


def main():
    module = GNS3Module(
        argument_spec=dict(FILE_ARGUMENT_SPEC, project=dict(type="str", required=True)),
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
