#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_project
short_description: Create, delete, open, close and export GNS3 projects
version_added: 0.1.0
description:
  - Makes sure a GNS3 project exists (empty, imported from a portable archive, or copied
    from another project) or does not exist.
  - Opens or closes the project, changes its settings, and exports it to a portable archive.
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports what would change; creates, changes and writes nothing.
  diff_mode:
    support: full
    description: Shows the project settings before and after.
options:
  name:
    description:
      - Name of the project. GNS3 project names are unique.
    type: str
    required: true
  state:
    description:
      - V(present) creates the project when it is missing and applies the settings. An existing
        project stays opened or closed as it is.
      - V(opened) and V(closed) do what V(present) does, then open or close the project.
      - V(absent) deletes the project and its files.
      - V(exported) saves an existing project to O(dest) as a portable archive
        (C(.gns3project)). It does not create the project.
    type: str
    choices: [present, absent, opened, closed, exported]
    default: present
  path:
    description:
      - Folder on the GNS3 server for a new, empty project. GNS3 picks one when not set.
      - Used only when the project is created.
    type: str
  import_from:
    description:
      - Portable project archive (C(.gns3project)) on the host that runs the module.
      - A missing project is created by importing this file. An imported project is closed.
    type: path
  clone_from:
    description:
      - Name or id of a project to copy. A missing project is created as a copy of it.
    type: str
  project_id:
    description:
      - Project id (UUID) for a project created by O(import_from). GNS3 picks one when not set.
    type: str
  auto_start:
    description: Start all nodes when the project opens.
    type: bool
  auto_open:
    description: Open the project when the GNS3 server starts.
    type: bool
  auto_close:
    description: Close the project when the last client disconnects.
    type: bool
  scene_width:
    description: Width of the drawing area.
    type: int
  scene_height:
    description: Height of the drawing area.
    type: int
  grid_size:
    description: Grid size for nodes.
    type: int
  drawing_grid_size:
    description: Grid size for drawings.
    type: int
  show_grid:
    description: Show the grid.
    type: bool
  snap_to_grid:
    description: Snap items to the grid.
    type: bool
  show_interface_labels:
    description: Show interface labels on links.
    type: bool
  show_layers:
    description: Show the layer (z) of items.
    type: bool
  zoom:
    description: Zoom level, in percent.
    type: int
  variables:
    description:
      - Project variables. Replaces the whole list when set; V([]) removes all variables.
    type: list
    elements: dict
    suboptions:
      name:
        description: Variable name.
        type: str
        required: true
      value:
        description: Variable value.
        type: str
  dest:
    description:
      - Archive file to write, with O(state=exported).
    type: path
  force:
    description:
      - With O(state=exported), overwrite O(dest) when it exists. Without it an existing
        O(dest) is left alone and nothing changes.
    type: bool
    default: false
  include_images:
    description: Put the disk images the nodes use into the archive.
    type: bool
    default: false
  include_snapshots:
    description: Put the project's snapshots into the archive.
    type: bool
    default: false
  reset_mac_addresses:
    description:
      - Give the nodes new MAC addresses in the archive (O(state=exported)) or in the copy
        (O(clone_from)).
    type: bool
    default: false
  keep_compute_ids:
    description: Keep the compute ids of the nodes in the archive.
    type: bool
    default: false
  compression:
    description:
      - Compression of the archive. GNS3 uses V(zstd) when not set.
    type: str
    choices: [none, zip, bzip2, lzma, zstd]
  compression_level:
    description: Compression level, for the compressions that have one.
    type: int
notes:
  - O(import_from), O(clone_from) and O(path) only matter when the project is created.
    They never change an existing project.
"""

EXAMPLES = r"""
- name: Lab project exists and is open
  chistokhinsv.gns3v3.gns3_project:
    name: ospf-lab
    state: opened
    auto_close: false

- name: Import the lab from an archive if it is missing
  chistokhinsv.gns3v3.gns3_project:
    name: bgp-lab
    import_from: /srv/labs/bgp-lab.gns3project

- name: Copy a golden project for a student
  chistokhinsv.gns3v3.gns3_project:
    name: student-01
    clone_from: golden-lab
    reset_mac_addresses: true

- name: Save the lab with its images
  chistokhinsv.gns3v3.gns3_project:
    name: ospf-lab
    state: exported
    dest: /srv/backup/ospf-lab.gns3project
    include_images: true
    force: true

- name: Remove the lab
  chistokhinsv.gns3v3.gns3_project:
    name: ospf-lab
    state: absent
"""

RETURN = r"""
project:
  description:
    - The project as GNS3 returns it after the change.
    - Empty when the project is absent, or would be created in check mode.
  returned: always
  type: dict
  sample:
    project_id: 1b2c3d4e-0000-4000-8000-000000000001
    name: ospf-lab
    status: opened
    path: /opt/gns3/projects/1b2c3d4e-0000-4000-8000-000000000001
    auto_close: false
dest:
  description: The archive written.
  returned: when O(state=exported)
  type: str
  sample: /srv/backup/ospf-lab.gns3project
size:
  description: Size of the archive written, in bytes.
  returned: when O(state=exported) and the archive was written
  type: int
  sample: 1048576
"""

import os

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    changed_values,
)

SETTINGS = (
    "auto_start",
    "auto_open",
    "auto_close",
    "scene_width",
    "scene_height",
    "grid_size",
    "drawing_grid_size",
    "show_grid",
    "snap_to_grid",
    "show_interface_labels",
    "show_layers",
    "zoom",
    "variables",
)


def wanted_settings(params):
    wanted = {key: params[key] for key in SETTINGS}
    if wanted["variables"] is not None:
        wanted["variables"] = [
            {key: value for key, value in variable.items() if value is not None}
            for variable in wanted["variables"]
        ]
    return wanted


def settings_of(project):
    return {key: project.get(key) for key in SETTINGS}


def create(module):
    params = module.params
    client = module.client
    if params["import_from"]:
        if not os.path.isfile(params["import_from"]):
            module.fail_json(msg="import_from: no such file: %s" % params["import_from"])
        return client.import_project(
            params["import_from"], name=params["name"], project_id=params["project_id"]
        )
    if params["clone_from"]:
        source = module.get_project(params["clone_from"])
        return client.duplicate_project(
            source["project_id"],
            params["name"],
            reset_mac_addresses=params["reset_mac_addresses"],
        )
    return client.create_project(params["name"], path=params["path"])


def export(module, project, result):
    params = module.params
    dest = params["dest"]
    result["dest"] = dest
    if os.path.exists(dest) and not params["force"]:
        return
    parent = os.path.dirname(os.path.abspath(dest))
    if not os.path.isdir(parent):
        module.fail_json(msg="dest: folder %s does not exist" % parent)
    result["changed"] = True
    if module.check_mode:
        return
    result["size"] = module.client.export_project(
        project["project_id"],
        dest,
        include_snapshots=params["include_snapshots"],
        include_images=params["include_images"],
        reset_mac_addresses=params["reset_mac_addresses"],
        keep_compute_ids=params["keep_compute_ids"],
        compression=params["compression"],
        compression_level=params["compression_level"],
    )


def run(module):
    params = module.params
    client = module.client
    state = params["state"]
    result = {"changed": False, "project": {}}

    project = module.find_project(params["name"])

    if state == "absent":
        if project is not None:
            result["changed"] = True
            if module._diff:
                result["diff"] = {"before": settings_of(project), "after": {}}
            if not module.check_mode:
                client.delete_project(project["project_id"])
        return result

    if state == "exported":
        if project is None:
            module.fail_json(msg="GNS3 project %r not found; nothing to export" % params["name"])
        result["project"] = project
        export(module, project, result)
        return result

    before = settings_of(project) if project is not None else {}
    if project is None:
        result["changed"] = True
        if module.check_mode:
            if module._diff:
                result["diff"] = {"before": {}, "after": wanted_settings(params)}
            return result
        project = create(module)

    changes = changed_values(wanted_settings(params), project)
    if changes:
        result["changed"] = True
        if module.check_mode:
            project = dict(project, **changes)
        else:
            project = client.update_project(project["project_id"], changes)

    if state == "opened" and project.get("status") != "opened":
        result["changed"] = True
        if module.check_mode:
            project = dict(project, status="opened")
        else:
            client.open_project(project["project_id"])
            project = client.get_project(project["project_id"])
    elif state == "closed" and project.get("status") != "closed":
        result["changed"] = True
        if module.check_mode:
            project = dict(project, status="closed")
        else:
            client.close_project(project["project_id"])  # GNS3 answers 204, no body
            project = client.get_project(project["project_id"])

    result["project"] = project
    if module._diff:
        result["diff"] = {"before": before, "after": settings_of(project)}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            name=dict(type="str", required=True),
            state=dict(
                type="str",
                default="present",
                choices=["present", "absent", "opened", "closed", "exported"],
            ),
            path=dict(type="str"),
            import_from=dict(type="path"),
            clone_from=dict(type="str"),
            project_id=dict(type="str"),
            auto_start=dict(type="bool"),
            auto_open=dict(type="bool"),
            auto_close=dict(type="bool"),
            scene_width=dict(type="int"),
            scene_height=dict(type="int"),
            grid_size=dict(type="int"),
            drawing_grid_size=dict(type="int"),
            show_grid=dict(type="bool"),
            snap_to_grid=dict(type="bool"),
            show_interface_labels=dict(type="bool"),
            show_layers=dict(type="bool"),
            zoom=dict(type="int"),
            variables=dict(
                type="list",
                elements="dict",
                options=dict(
                    name=dict(type="str", required=True),
                    value=dict(type="str"),
                ),
            ),
            dest=dict(type="path"),
            force=dict(type="bool", default=False),
            include_images=dict(type="bool", default=False),
            include_snapshots=dict(type="bool", default=False),
            reset_mac_addresses=dict(type="bool", default=False),
            keep_compute_ids=dict(type="bool", default=False),
            compression=dict(type="str", choices=["none", "zip", "bzip2", "lzma", "zstd"]),
            compression_level=dict(type="int"),
        ),
        mutually_exclusive=[("import_from", "clone_from", "path")],
        required_if=[("state", "exported", ("dest",))],
        supports_check_mode=True,
    )
    try:
        result = run(module)
    except GNS3Error as err:
        module.fail_gns3(err)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
