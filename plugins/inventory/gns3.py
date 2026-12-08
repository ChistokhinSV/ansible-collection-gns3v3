# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
name: gns3
short_description: Nodes of GNS3 projects as inventory hosts
version_added: 0.1.0
description:
  - Reads the nodes of GNS3 projects through the GNS3 v3 API and adds one host per node.
  - Each host gets C(gns3_*) variables (node id and type, status, console) and joins the
    groups C(gns3_project_<project>) and C(gns3_type_<node_type>).
  - GNS3 does not know the addresses of lab devices. Set C(ansible_host) with O(compose),
    for example from a variable that maps node names to management addresses.
  - The configuration file name must end with C(gns3.yml) or C(gns3.yaml).
author:
  - Sergei Chistokhin (@ChistokhinSV)
requirements:
  - gns3v3 >= 0.4.0 (Python library, on the controller)
extends_documentation_fragment:
  - constructed
  - inventory_cache
options:
  plugin:
    description: The name of this plugin.
    type: str
    required: true
    choices: [chistokhinsv.gns3v3.gns3]
  host:
    description: Address of the GNS3 v3 server (controller).
    type: str
    default: localhost
    env:
      - name: GNS3_HOST
  port:
    description: TCP port of the GNS3 server API.
    type: int
    default: 80
    env:
      - name: GNS3_PORT
  username:
    description: GNS3 user to log in as.
    type: str
    default: admin
    env:
      - name: GNS3_USER
  password:
    description: Password of O(username).
    type: str
    env:
      - name: GNS3_PASSWORD
  use_https:
    description: Connect over HTTPS instead of HTTP.
    type: bool
    default: false
    env:
      - name: GNS3_USE_HTTPS
  validate_certs:
    description: Check the server's TLS certificate when O(use_https=true).
    type: bool
    default: true
    env:
      - name: GNS3_VERIFY_SSL
  timeout:
    description: Seconds to wait for an API request.
    type: float
    default: 30
  projects:
    description:
      - Names or ids of the projects to read. All opened projects when empty.
      - GNS3 may list no nodes for a closed project; open it first.
    type: list
    elements: str
    default: []
  hostname_format:
    description:
      - Inventory host name of a node. C({node}) is the node name, C({project}) the project
        name. With several projects that reuse node names, use C({project}_{node}); a host
        name met twice keeps the first node and warns.
    type: str
    default: '{node}'
"""

EXAMPLES = r"""
# lab.gns3.yml: all nodes of one lab, with their management addresses
plugin: chistokhinsv.gns3v3.gns3
host: gns3.lab.example
projects:
  - ospf-lab
compose:
  ansible_host: "{'R1': '10.0.0.1', 'R2': '10.0.0.2'}.get(inventory_hostname)"
keyed_groups:
  - key: gns3_status
    prefix: status
groups:
  routers: gns3_node_type == 'qemu' and inventory_hostname.startswith('R')

# all.gns3.yml: every opened project, host names prefixed with the project
plugin: chistokhinsv.gns3v3.gns3
hostname_format: '{project}_{node}'
cache: true
cache_plugin: ansible.builtin.jsonfile
cache_connection: /tmp/gns3-inventory
"""

from ansible.errors import AnsibleError
from ansible.module_utils.common.text.converters import to_native
from ansible.plugins.inventory import BaseInventoryPlugin, Cacheable, Constructable

try:
    from gns3v3 import GNS3Client, GNS3Error
except ImportError:
    HAS_GNS3V3 = False
else:
    HAS_GNS3V3 = True

NODE_VARS = {
    "gns3_node_id": "node_id",
    "gns3_node_name": "name",
    "gns3_node_type": "node_type",
    "gns3_status": "status",
    "gns3_console": "console",
    "gns3_console_type": "console_type",
    "gns3_console_host": "console_host",
    "gns3_template_id": "template_id",
    "gns3_compute_id": "compute_id",
}


class InventoryModule(BaseInventoryPlugin, Constructable, Cacheable):
    NAME = "chistokhinsv.gns3v3.gns3"

    def verify_file(self, path):
        return super().verify_file(path) and path.endswith(("gns3.yml", "gns3.yaml"))

    def parse(self, inventory, loader, path, cache=True):
        super().parse(inventory, loader, path, cache)
        self._read_config_data(path)
        cache_key = self.get_cache_key(path)
        use_cache = self.get_option("cache") and cache
        update_cache = self.get_option("cache") and not cache

        data = None
        if use_cache:
            try:
                data = self._cache[cache_key]
            except KeyError:
                update_cache = True
        if data is None:
            data = self._read_projects()
        if update_cache:
            self._cache[cache_key] = data
        self._populate(data)

    def _read_projects(self):
        if not HAS_GNS3V3:
            raise AnsibleError(
                "The chistokhinsv.gns3v3.gns3 inventory needs the gns3v3 Python library "
                "on the controller (pip install gns3v3)"
            )
        try:
            with GNS3Client(
                host=self.get_option("host"),
                port=self.get_option("port"),
                username=self.get_option("username"),
                password=self.get_option("password") or "",
                use_https=self.get_option("use_https"),
                verify_ssl=self.get_option("validate_certs"),
                timeout=self.get_option("timeout"),
            ) as client:
                projects = self._select(client.get_projects())
                return [
                    {"project": project, "nodes": client.get_nodes(project["project_id"])}
                    for project in projects
                ]
        except GNS3Error as err:
            raise AnsibleError("GNS3: %s" % to_native(err)) from err

    def _select(self, projects):
        wanted = self.get_option("projects")
        if not wanted:
            return [p for p in projects if p.get("status") == "opened"]
        selected = []
        for ref in wanted:
            matches = [p for p in projects if ref in (p.get("name"), p.get("project_id"))]
            if not matches:
                self.display.warning("GNS3 project %r not found" % ref)
            elif len(matches) > 1:
                raise AnsibleError(
                    "%d GNS3 projects are named %r; give the id" % (len(matches), ref)
                )
            else:
                selected.append(matches[0])
        return selected

    def _populate(self, data):
        hostname_format = self.get_option("hostname_format")
        strict = self.get_option("strict")
        seen = {}
        for entry in data:
            project = entry["project"]
            project_group = self.inventory.add_group(
                self._sanitize_group_name("gns3_project_%s" % project["name"])
            )
            for node in entry["nodes"]:
                try:
                    host = hostname_format.format(node=node["name"], project=project["name"])
                except (KeyError, IndexError, ValueError) as err:
                    raise AnsibleError("hostname_format %r: %s" % (hostname_format, err)) from err
                if host in seen:
                    self.display.warning(
                        "Inventory host %r of project %r is already taken by project %r; "
                        "use hostname_format '{project}_{node}'"
                        % (host, project["name"], seen[host])
                    )
                    continue
                seen[host] = project["name"]
                self.inventory.add_host(host, group=project_group)
                type_group = self.inventory.add_group(
                    self._sanitize_group_name("gns3_type_%s" % node.get("node_type"))
                )
                self.inventory.add_child(type_group, host)

                hostvars = {key: node.get(field) for key, field in NODE_VARS.items()}
                hostvars.update(
                    gns3_project=project["name"],
                    gns3_project_id=project["project_id"],
                    gns3_ports=[port.get("name") for port in node.get("ports") or []],
                )
                for key, value in hostvars.items():
                    self.inventory.set_variable(host, key, value)

                # compose, groups and keyed_groups see every variable of the host
                host_vars = self.inventory.get_host(host).get_vars()
                self._set_composite_vars(
                    self.get_option("compose"), host_vars, host, strict=strict
                )
                self._add_host_to_composed_groups(
                    self.get_option("groups"), host_vars, host, strict=strict
                )
                self._add_host_to_keyed_groups(
                    self.get_option("keyed_groups"), host_vars, host, strict=strict
                )
