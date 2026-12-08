#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_template
short_description: Create, change and delete GNS3 templates
version_added: 0.1.0
description:
  - Makes sure a node template exists with the settings given, or does not exist.
  - A missing template is created from O(template_type) and O(properties), or copied from
    another template with O(clone_from).
  - The module changes only the settings given in O(properties).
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
    description: Shows the settings given, before and after.
options:
  name:
    description:
      - Template name. GNS3 template names are unique.
    type: str
    required: true
  state:
    description:
      - V(present) creates the template when it is missing and applies the settings.
      - V(absent) deletes it. GNS3 refuses to delete built-in templates.
    type: str
    choices: [present, absent]
    default: present
  template_type:
    description:
      - Type of a new template, for example V(qemu), V(docker), V(iou), V(dynamips),
        V(vpcs), V(ethernet_switch), V(cloud). Required when the template is created without
        O(clone_from); an existing template keeps its type.
    type: str
  compute_id:
    description: Compute of a new template.
    type: str
    default: local
  clone_from:
    description:
      - Name or id of a template to copy when this one is missing. The copy gets O(name) and
        the settings in O(properties).
    type: str
  properties:
    description:
      - Template settings in GNS3's names, for example C(category), C(symbol), C(ram),
        C(cpus), C(adapters), C(hda_disk_image), C(image) (Docker), C(console_type),
        C(default_name_format).
      - Only the settings that differ from the template's are sent. The module fails when
        GNS3 does not keep a value given.
    type: dict
  prune_images:
    description:
      - With O(state=absent), also delete the disk images that no other template uses.
    type: bool
    default: false
"""

EXAMPLES = r"""
- name: Alpine Docker template
  chistokhinsv.gns3v3.gns3_template:
    name: alpine-tools
    template_type: docker
    properties:
      image: alpine:3.21
      adapters: 2
      category: guest
      console_type: telnet

- name: Bigger copy of an existing QEMU template
  chistokhinsv.gns3v3.gns3_template:
    name: Ubuntu Cloud Guest 8G
    clone_from: Ubuntu Cloud Guest
    properties:
      ram: 8192
      cpus: 4

- name: Remove the template and the images only it used
  chistokhinsv.gns3v3.gns3_template:
    name: alpine-tools
    state: absent
    prune_images: true
"""

RETURN = r"""
template:
  description:
    - The template as GNS3 returns it after the change. Empty when it is absent, or would
      be created in check mode.
  returned: always
  type: dict
  sample:
    template_id: 9c8b7a6d-0000-4000-8000-000000000006
    name: alpine-tools
    template_type: docker
    image: alpine:3.21
    adapters: 2
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    changed_values,
)


def check_applied(module, template, wanted, result):
    unapplied = {
        key: {"requested": value, "actual": template.get(key)}
        for key, value in wanted.items()
        if template.get(key) != value
    }
    if unapplied:
        result.update(template=template, unapplied=unapplied)
        module.fail_json(
            msg="GNS3 did not apply template settings: %s" % ", ".join(sorted(unapplied)),
            **result
        )


def create(module, result):
    params = module.params
    client = module.client
    wanted = dict(params["properties"] or {})
    if params["clone_from"]:
        source = module.find_template(params["clone_from"])
        if source is None:
            module.fail_json(msg="clone_from: GNS3 template %r not found" % params["clone_from"])
    elif not params["template_type"]:
        module.fail_json(
            msg="Template %r does not exist; give template_type or clone_from to create it"
            % params["name"]
        )
    result["changed"] = True
    if module.check_mode:
        return {}
    if params["clone_from"]:
        copy = client.duplicate_template(source["template_id"])
        template = client.update_template(copy["template_id"], dict(wanted, name=params["name"]))
    else:
        template = client.create_template(
            dict(
                wanted,
                name=params["name"],
                template_type=params["template_type"],
                compute_id=params["compute_id"],
            )
        )
    check_applied(module, template, wanted, result)
    return template


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "template": {}}
    template = module.client.find_template(params["name"])
    wanted = dict(params["properties"] or {})
    keys = sorted(wanted)

    if params["state"] == "absent":
        if template is not None:
            result["changed"] = True
            if module._diff:
                result["diff"] = {"before": {"name": template["name"]}, "after": {}}
            if not module.check_mode:
                client.delete_template(template["template_id"], prune_images=params["prune_images"])
        return result

    if template is None:
        template = create(module, result)
        if module._diff:
            result["diff"] = {"before": {}, "after": wanted}
        result["template"] = template
        return result

    if params["template_type"] and params["template_type"] != template.get("template_type"):
        module.warn(
            "Template %r is of type %s; template_type %s is ignored for an existing template"
            % (params["name"], template.get("template_type"), params["template_type"])
        )
    before = {key: template.get(key) for key in keys}
    changes = changed_values(wanted, template)
    if changes:
        result["changed"] = True
        if module.check_mode:
            template = dict(template, **changes)
        else:
            template = client.update_template(template["template_id"], changes)
            check_applied(module, template, wanted, result)
    result["template"] = template
    if module._diff:
        result["diff"] = {"before": before, "after": {key: template.get(key) for key in keys}}
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            name=dict(type="str", required=True),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            template_type=dict(type="str"),
            compute_id=dict(type="str", default="local"),
            clone_from=dict(type="str"),
            properties=dict(type="dict"),
            prune_images=dict(type="bool", default=False),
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
