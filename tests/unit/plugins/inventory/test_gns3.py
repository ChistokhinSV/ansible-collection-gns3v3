# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

import pytest
from ansible.errors import AnsibleError
from ansible.inventory.data import InventoryData
from ansible.template import trust_as_template

from ansible_collections.chistokhinsv.gns3v3.plugins.inventory.gns3 import InventoryModule

OPTIONS = {
    "projects": [],
    "hostname_format": "{node}",
    "strict": False,
    "compose": {},
    "groups": {},
    "keyed_groups": [],
}


@pytest.fixture
def plugin(monkeypatch):
    plugin = InventoryModule()
    plugin.inventory = InventoryData()
    options = dict(OPTIONS)
    monkeypatch.setattr(plugin, "get_option", options.get)
    plugin.options = options
    plugin.warnings = []
    monkeypatch.setattr(plugin.display, "warning", plugin.warnings.append)
    return plugin


def project(name, status="opened", project_id=None):
    return {"name": name, "project_id": project_id or name + "-id", "status": status}


def node(name, node_type="vpcs", status="stopped", ports=("Ethernet0",)):
    return {
        "node_id": name + "-id",
        "name": name,
        "node_type": node_type,
        "status": status,
        "console": 5000,
        "console_type": "telnet",
        "console_host": "192.0.2.10",
        "template_id": "t1",
        "compute_id": "local",
        "ports": [{"name": port} for port in ports],
    }


def test_select_defaults_to_opened_projects(plugin):
    projects = [project("a"), project("b", status="closed")]
    assert plugin._select(projects) == [projects[0]]


def test_select_by_name_or_id_and_warns_on_unknown(plugin):
    projects = [project("a"), project("b", status="closed")]
    plugin.options["projects"] = ["b-id", "a", "missing"]
    assert plugin._select(projects) == [projects[1], projects[0]]
    assert plugin.warnings == ["GNS3 project 'missing' not found"]


def test_select_refuses_ambiguous_name(plugin):
    plugin.options["projects"] = ["a"]
    with pytest.raises(AnsibleError, match="2 GNS3 projects are named 'a'"):
        plugin._select([project("a", project_id="1"), project("a", project_id="2")])


def test_populate_hosts_groups_and_vars(plugin):
    plugin._populate(
        [
            {
                "project": project("ospf-lab"),
                "nodes": [node("R1"), node("sw1", node_type="ethernet_switch", ports=())],
            }
        ]
    )
    inventory = plugin.inventory
    assert set(inventory.hosts) == {"R1", "sw1"}
    assert {h.name for h in inventory.groups["gns3_project_ospf_lab"].get_hosts()} == {"R1", "sw1"}
    assert [h.name for h in inventory.groups["gns3_type_ethernet_switch"].get_hosts()] == ["sw1"]
    hostvars = inventory.get_host("R1").get_vars()
    assert hostvars["gns3_node_id"] == "R1-id"
    assert hostvars["gns3_node_type"] == "vpcs"
    assert hostvars["gns3_console"] == 5000
    assert hostvars["gns3_project"] == "ospf-lab"
    assert hostvars["gns3_project_id"] == "ospf-lab-id"
    assert hostvars["gns3_ports"] == ["Ethernet0"]


def test_populate_duplicate_host_name_keeps_first(plugin):
    plugin._populate(
        [
            {"project": project("a"), "nodes": [node("R1")]},
            {"project": project("b"), "nodes": [node("R1")]},
        ]
    )
    assert plugin.inventory.get_host("R1").get_vars()["gns3_project"] == "a"
    assert len(plugin.warnings) == 1
    assert "already taken by project 'a'" in plugin.warnings[0]


def test_populate_hostname_format_with_project(plugin):
    plugin.options["hostname_format"] = "{project}_{node}"
    plugin._populate(
        [
            {"project": project("a"), "nodes": [node("R1")]},
            {"project": project("b"), "nodes": [node("R1")]},
        ]
    )
    assert set(plugin.inventory.hosts) == {"a_R1", "b_R1"}
    assert plugin.warnings == []


def test_populate_bad_hostname_format(plugin):
    plugin.options["hostname_format"] = "{lab}"
    with pytest.raises(AnsibleError, match="hostname_format"):
        plugin._populate([{"project": project("a"), "nodes": [node("R1")]}])


def test_populate_constructed_options_see_gns3_vars(plugin):
    # Options read from an inventory file are trusted templates; plain strings are not
    plugin.options.update(
        strict=True,
        compose={"ansible_host": trust_as_template("{'R1': '192.0.2.1'}.get(gns3_node_name)")},
        groups={"routers": trust_as_template("gns3_node_name.startswith('R')")},
        keyed_groups=[{"key": trust_as_template("gns3_status"), "prefix": "status"}],
    )
    plugin._populate(
        [{"project": project("a"), "nodes": [node("R1"), node("PC1", status="started")]}]
    )
    inventory = plugin.inventory
    assert inventory.get_host("R1").get_vars()["ansible_host"] == "192.0.2.1"
    assert [h.name for h in inventory.groups["routers"].get_hosts()] == ["R1"]
    assert [h.name for h in inventory.groups["status_started"].get_hosts()] == ["PC1"]
