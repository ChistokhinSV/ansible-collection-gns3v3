#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_image
short_description: Upload, create and delete disk images on a GNS3 server
version_added: 0.1.0
description:
  - Makes sure a disk image (QEMU, IOU, IOS) is on the GNS3 server, uploaded from a local
    file or created as an empty QEMU disk; or that it is not there.
  - An image that is already there is compared by checksum with O(src).
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports what would change; uploads, creates and deletes nothing.
  diff_mode:
    support: none
    description: The module returns no diff.
options:
  path:
    description:
      - Name of the image on the GNS3 server, optionally in a folder
        (C(vendor/disk.qcow2)), relative to the GNS3 images directory.
    type: str
    required: true
    aliases: [name]
  state:
    description:
      - V(present) uploads O(src) or creates the disk described by O(create) when the image
        is missing.
      - V(absent) deletes the image. GNS3 refuses while a template uses it.
    type: str
    choices: [present, absent]
    default: present
  src:
    description:
      - Image file on the host that runs the module. GNS3 tells the type from the content.
    type: path
  force:
    description:
      - Replace the image on the server when its checksum differs from O(src). The module
        deletes it and uploads O(src); GNS3 refuses the delete while a template uses the
        image. Without O(force) the module warns and leaves the server's image alone.
    type: bool
    default: false
  create:
    description:
      - An empty QEMU disk to create when the image is missing.
    type: dict
    suboptions:
      format:
        description:
          - Disk format. V(vdmk) is a VMware disk, in GNS3's spelling.
        type: str
        choices: [qcow2, qcow, vpc, vdi, vdmk]
        default: qcow2
      size:
        description: Size in megabytes.
        type: int
        required: true
      options:
        description:
          - Format options, for example C(preallocation), C(cluster_size), C(lazy_refcounts).
        type: dict
  install_appliances:
    description:
      - After an upload, let GNS3 create templates for known appliances whose checksum
        matches the image.
    type: bool
    default: false
notes:
  - GNS3 3.0 cannot send an image back; there is no download.
"""

EXAMPLES = r"""
- name: Upload a router image
  chistokhinsv.gns3v3.gns3_image:
    path: vios-adventerprisek9-m.spa.159-3.m8.qcow2
    src: /srv/images/vios-adventerprisek9-m.spa.159-3.m8.qcow2

- name: Data disk for a lab host
  chistokhinsv.gns3v3.gns3_image:
    path: ops1-data.qcow2
    create:
      size: 20480

- name: Remove an image no template uses
  chistokhinsv.gns3v3.gns3_image:
    path: old-disk.qcow2
    state: absent
"""

RETURN = r"""
image:
  description:
    - The image's details on the server. Empty when it is absent, or would be uploaded or
      created in check mode.
  returned: always
  type: dict
  sample:
    filename: ops1-data.qcow2
    path: ops1-data.qcow2
    image_type: qemu
    image_size: 196928
    checksum: 5c6c4bd6b6bd5c58b1bb6a1a5f2bd8a1
    checksum_algorithm: md5
"""

import os

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    GNS3NotFoundError,
)


def find_image(module, path):
    try:
        return module.client.get_image(path)
    except GNS3NotFoundError:
        return None


def local_checksum(module, path, algorithm):
    try:
        return module.digest_from_file(path, algorithm or "md5")
    except ValueError as err:  # algorithm not available (FIPS)
        module.warn("Cannot compare checksums: %s" % err)
        return None


def upload(module):
    params = module.params
    return module.client.upload_image(
        params["path"], params["src"], install_appliances=params["install_appliances"]
    )


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "image": {}}
    if params["src"] and not os.path.isfile(params["src"]):
        module.fail_json(msg="src: no such file: %s" % params["src"])
    image = find_image(module, params["path"])

    if params["state"] == "absent":
        if image is not None:
            result["changed"] = True
            if not module.check_mode:
                client.delete_image(params["path"])
        return result

    if image is None:
        if not params["src"] and not params["create"]:
            module.fail_json(
                msg="Image %r is not on the GNS3 server; give src or create" % params["path"]
            )
        result["changed"] = True
        if module.check_mode:
            return result
        if params["src"]:
            result["image"] = upload(module)
        else:
            create = params["create"]
            result["image"] = client.create_qemu_image(
                params["path"], create["format"], create["size"], create["options"]
            )
        return result

    result["image"] = image
    if params["src"]:
        checksum = local_checksum(module, params["src"], image.get("checksum_algorithm"))
        if checksum is not None and checksum != image.get("checksum"):
            if not params["force"]:
                module.warn(
                    "Image %r on the GNS3 server differs from %s; force=true replaces it"
                    % (params["path"], params["src"])
                )
            else:
                result["changed"] = True
                if not module.check_mode:
                    # GNS3 refuses an upload over an existing image (500, database error)
                    client.delete_image(params["path"])
                    result["image"] = upload(module)
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            path=dict(type="str", required=True, aliases=["name"]),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            src=dict(type="path"),
            force=dict(type="bool", default=False),
            create=dict(
                type="dict",
                options=dict(
                    format=dict(
                        type="str",
                        default="qcow2",
                        choices=["qcow2", "qcow", "vpc", "vdi", "vdmk"],
                    ),
                    size=dict(type="int", required=True),
                    options=dict(type="dict"),
                ),
            ),
            install_appliances=dict(type="bool", default=False),
        ),
        mutually_exclusive=[("src", "create")],
        supports_check_mode=True,
    )
    try:
        result = run(module)
    except GNS3Error as err:
        module.fail_gns3(err)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
