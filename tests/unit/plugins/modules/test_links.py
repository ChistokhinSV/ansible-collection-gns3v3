# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

"""gns3_link (filters, suspend), gns3_capture and the link lookup they share

run() gets a stand-in for GNS3Module whose client records calls; the topology is gns3v3's
own Topology built from node and link dicts.
"""

from __future__ import annotations

import hashlib
import os

import httpx
import pytest
from gns3v3 import SavedCapture
from gns3v3.errors import api_error
from gns3v3.links import Topology

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import find_endpoint_link
from ansible_collections.chistokhinsv.gns3v3.plugins.modules import gns3_capture, gns3_link

PROJECT = {"project_id": "p1", "name": "lab", "status": "opened"}

AVAILABLE_FILTERS = [
    {"type": "delay", "parameters": [
        {"name": "Latency", "type": "int", "minimum": 0, "maximum": 32767, "unit": "ms"},
        {"name": "Jitter", "type": "int", "minimum": 0, "maximum": 32767, "unit": "ms"},
    ]},
    {"type": "packet_loss", "parameters": [
        {"name": "Chance", "type": "int", "minimum": 0, "maximum": 100, "unit": "%"},
    ]},
    {"type": "bpf", "parameters": [{"name": "Filters", "type": "text"}]},
]


def node(name, node_id, ports=2):
    return {
        "name": name,
        "node_id": node_id,
        "ports": [
            {"name": "eth%d" % n, "adapter_number": n, "port_number": 0} for n in range(ports)
        ],
    }


def link(link_id, a, b, **fields):
    data = {
        "link_id": link_id,
        "nodes": [
            {"node_id": a[0], "adapter_number": a[1], "port_number": 0},
            {"node_id": b[0], "adapter_number": b[1], "port_number": 0},
        ],
        "filters": {},
        "suspend": False,
        "capturing": False,
    }
    data.update(fields)
    return data


NODES = [node("r1", "n1"), node("r2", "n2"), node("r3", "n3")]


class Failed(Exception):
    def __init__(self, msg, **kwargs):
        super().__init__(msg)
        self.kwargs = kwargs


class FakeClient:
    """Records calls; mimics GNS3 3.0, where clearing filters and resuming a link without
    filters create the link again"""

    def __init__(self, links, start_error=None, capture=b""):
        self.links = {item["link_id"]: item for item in links}
        self.calls = []
        self.start_error = start_error
        self.capture = capture
        self.new_ids = 0

    def _recreate(self, old, **fields):
        self.new_ids += 1
        new = dict(old, link_id="new-%d" % self.new_ids, filters={}, capturing=False)
        new.update(fields)
        del self.links[old["link_id"]]
        self.links[new["link_id"]] = new
        return new

    def load_topology(self, project_id):
        return Topology(NODES, list(self.links.values()))

    def get_link(self, project_id, link_id):
        return self.links[link_id]

    def get_available_link_filters(self, project_id, link_id):
        return AVAILABLE_FILTERS

    def create_link(self, project_id, spec):
        self.calls.append(("create", spec))
        created = {"link_id": "created", "nodes": spec["nodes"], "filters": {}, "suspend": bool(spec.get("suspend"))}
        self.links["created"] = created
        return created

    def delete_link(self, project_id, link_id):
        self.calls.append(("delete", link_id))

    def set_link_filters(self, project_id, link_id, filters, check=True):
        self.calls.append(("filters", link_id, filters))
        current = self.links[link_id]
        if not filters and current["filters"]:
            return self._recreate(current, suspend=current["suspend"])
        current["filters"] = filters
        return current

    def suspend_link(self, project_id, link_id):
        self.calls.append(("suspend", link_id))
        self.links[link_id]["suspend"] = True
        return self.links[link_id]

    def resume_link(self, project_id, link_id):
        self.calls.append(("resume", link_id))
        current = self.links[link_id]
        if not current["filters"] and current["suspend"]:
            return self._recreate(current, suspend=False)
        current["suspend"] = False
        return current

    def start_capture(self, project_id, link_id, file_name=None, data_link_type="DLT_EN10MB"):
        self.calls.append(("start", link_id, file_name))
        if self.start_error is not None:
            raise self.start_error
        self.links[link_id].update(capturing=True, capture_file_name=file_name or "r1_eth0_to_r2_eth0.pcap")
        return self.links[link_id]

    def stop_capture(self, project_id, link_id):
        self.calls.append(("stop", link_id))
        self.links[link_id].update(capturing=False)

    def download_capture(self, project_id, link_id, dest, duration=None, idle=None, max_bytes=None):
        self.calls.append(("download", link_id))
        with open(dest, "wb") as handle:
            handle.write(self.capture)
        return SavedCapture(path=dest, bytes=len(self.capture), packets=3, ended="idle")


class FakeModule:
    """The parts of GNS3Module that run() uses"""

    def __init__(self, client, defaults, tmpdir=".", check_mode=False, **params):
        self.client = client
        self.params = dict(defaults)
        self.params.update(params)
        self.check_mode = check_mode
        self._diff = True
        self.tmpdir = str(tmpdir)

    def get_opened_project(self, ref):
        return PROJECT

    def fail_json(self, msg, **kwargs):
        raise Failed(msg, **kwargs)

    def fail_gns3(self, err, msg=None, **kwargs):
        raise Failed(msg or str(err), **kwargs)

    def sha1(self, path):
        with open(path, "rb") as handle:
            return hashlib.sha1(handle.read()).hexdigest()

    def atomic_move(self, src, dest):
        os.replace(src, dest)


LINK_DEFAULTS = {"project": "lab", "state": "present", "filters": None, "suspend": None}
CAPTURE_DEFAULTS = {
    "project": "lab", "link_id": None, "endpoints": None, "state": "started", "file_name": None,
    "data_link_type": "DLT_EN10MB", "dest": None, "duration": None, "idle": None, "max_bytes": None,
}


def ends(a, b):
    return [dict({"port": None, "adapter": None, "port_number": 0}, **a),
            dict({"port": None, "adapter": None, "port_number": 0}, **b)]


def link_module(client, endpoints, **params):
    return FakeModule(client, LINK_DEFAULTS, endpoints=endpoints, **params)


def run_link(module):
    result = {"changed": False, "link": {}, "endpoints": [], "recreated": False}
    return gns3_link.run(module, result)


def run_capture(module):
    result = {"changed": False, "link": {}, "saved": {}}
    return gns3_capture.run(module, result)


# ---- find_endpoint_link -------------------------------------------------------------------


def test_find_by_node_names_keeps_endpoint_order():
    topology = Topology(NODES, [link("l1", ("n1", 1), ("n2", 0))])
    found, ports = find_endpoint_link(None, topology, ends({"node": "r2"}, {"node": "r1"}))
    assert found["link_id"] == "l1"
    assert [(p.node_name, p.name) for p in ports] == [("r2", "eth0"), ("r1", "eth1")]


def test_find_by_node_and_one_port_picks_among_several():
    topology = Topology(NODES, [link("l1", ("n1", 0), ("n2", 0)), link("l2", ("n1", 1), ("n2", 1))])
    found, ports = find_endpoint_link(
        None, topology, ends({"node": "r2", "port": "eth1"}, {"node": "r1"})
    )
    assert found["link_id"] == "l2"
    assert ports[1].name == "eth1"


def test_find_by_node_names_fails_when_several_fit():
    topology = Topology(NODES, [link("l1", ("n1", 0), ("n2", 0)), link("l2", ("n1", 1), ("n2", 1))])
    module = link_module(None, None)
    with pytest.raises(Failed) as failed:
        find_endpoint_link(module, topology, ends({"node": "r1"}, {"node": "r2"}))
    assert "2 links" in str(failed.value)
    assert [item["link_id"] for item in failed.value.kwargs["links"]] == ["l1", "l2"]


def test_find_by_node_names_without_link():
    topology = Topology(NODES, [link("l1", ("n1", 0), ("n3", 0))])
    found, ports = find_endpoint_link(None, topology, ends({"node": "r1"}, {"node": "r2"}))
    assert found is None
    assert ports == [None, None]


# ---- gns3_link ------------------------------------------------------------------------------


def test_filters_equal_after_normalising_change_nothing():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), filters={"delay": [50, 5]})])
    module = link_module(client, ends({"node": "r1"}, {"node": "r2"}), filters={"delay": ["50", 5]})
    result = run_link(module)
    assert result["changed"] is False
    assert client.calls == []


def test_filters_replace_the_whole_set():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), filters={"delay": [50, 5]})])
    module = link_module(client, ends({"node": "r1"}, {"node": "r2"}), filters={"packet_loss": 10})
    result = run_link(module)
    assert result["changed"] is True
    assert client.calls == [("filters", "l1", {"packet_loss": [10]})]
    assert result["diff"]["before"]["filters"] == {"delay": [50, 5]}
    assert result["diff"]["after"]["filters"] == {"packet_loss": [10]}
    assert result["recreated"] is False


def test_unknown_filter_fails_before_any_change():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))])
    module = link_module(client, ends({"node": "r1"}, {"node": "r2"}), filters={"jam": 1})
    with pytest.raises(Exception, match="Unknown link filter"):
        run_link(module)
    assert client.calls == []


def test_check_mode_changes_nothing():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))])
    module = link_module(
        client, ends({"node": "r1"}, {"node": "r2"}), check_mode=True, filters={"bpf": "icmp"}, suspend=True
    )
    result = run_link(module)
    assert result["changed"] is True
    assert client.calls == []
    assert result["diff"]["after"] == {"state": "present", "filters": {"bpf": ["icmp"]}, "suspend": True}


def test_clearing_filters_while_resuming_recreates_once():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), filters={"delay": [50]}, suspend=True)])
    module = link_module(client, ends({"node": "r1"}, {"node": "r2"}), filters={}, suspend=False)
    result = run_link(module)
    # Resume first (the link still has filters: a plain PUT), then clear (created again)
    assert client.calls == [("resume", "l1"), ("filters", "l1", {})]
    assert result["recreated"] is True
    assert result["previous_link_id"] == "l1"
    assert result["link"]["link_id"] == "new-1"
    assert result["diff"]["after"] == {"state": "present", "filters": {}, "suspend": False}


def test_filters_before_resume_keeps_the_link():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), suspend=True)])
    module = link_module(client, ends({"node": "r1"}, {"node": "r2"}), filters={"delay": 20}, suspend=False)
    result = run_link(module)
    assert client.calls == [("filters", "l1", {"delay": [20]}), ("resume", "l1")]
    assert result["recreated"] is False


def test_resume_without_filters_reports_the_new_link():
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), suspend=True)])
    result = run_link(link_module(client, ends({"node": "r1"}, {"node": "r2"}), suspend=False))
    assert result["recreated"] is True
    assert result["link"]["link_id"] == "new-1"


def test_create_needs_both_ports():
    client = FakeClient([])
    with pytest.raises(Failed, match="name the port of both ends"):
        run_link(link_module(client, ends({"node": "r1", "port": "eth0"}, {"node": "r2"})))


def test_create_suspended_with_filters():
    client = FakeClient([])
    module = link_module(
        client, ends({"node": "r1", "port": "eth0"}, {"node": "r2", "adapter": 1}),
        filters={"delay": 5}, suspend=True,
    )
    result = run_link(module)
    assert client.calls[0] == ("create", {
        "nodes": [
            {"node_id": "n1", "adapter_number": 0, "port_number": 0},
            {"node_id": "n2", "adapter_number": 1, "port_number": 0},
        ],
        "suspend": True,
    })
    assert client.calls[1] == ("filters", "created", {"delay": [5]})
    assert result["changed"] is True


# ---- gns3_capture ----------------------------------------------------------------------------


def capture_module(client, tmp_path, **params):
    params.setdefault("endpoints", ends({"node": "r1"}, {"node": "r2"}))
    return FakeModule(client, CAPTURE_DEFAULTS, tmpdir=tmp_path, **params)


def test_start_then_again_is_unchanged(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))])
    result = run_capture(capture_module(client, tmp_path))
    assert result["changed"] is True
    assert result["capturing"] is True
    again = run_capture(capture_module(client, tmp_path))
    assert again["changed"] is False
    assert [call[0] for call in client.calls] == ["start"]


def test_other_file_name_restarts(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), capturing=True, capture_file_name="a.pcap")])
    result = run_capture(capture_module(client, tmp_path, link_id="l1", endpoints=None, file_name="b.pcap"))
    assert client.calls == [("stop", "l1"), ("start", "l1", "b.pcap")]
    assert result["diff"]["before"]["capture_file_name"] == "a.pcap"
    assert result["capture_file_name"] == "b.pcap"


def test_stopped_saves_before_stopping(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), capturing=True)], capture=b"pcap")
    dest = tmp_path / "out.pcap"
    result = run_capture(capture_module(client, tmp_path, state="stopped", dest=str(dest), idle=1.0))
    assert [call[0] for call in client.calls] == ["download", "stop"]
    assert dest.read_bytes() == b"pcap"
    assert result["saved"]["packets"] == 3
    assert result["saved"]["changed"] is True
    assert result["capturing"] is False


def test_same_capture_leaves_dest(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0), capturing=True)], capture=b"pcap")
    dest = tmp_path / "out.pcap"
    dest.write_bytes(b"pcap")
    result = run_capture(capture_module(client, tmp_path, dest=str(dest), duration=1.0))
    assert result["saved"]["changed"] is False
    assert result["changed"] is False


def test_stopped_without_capture_is_unchanged(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))])
    result = run_capture(capture_module(client, tmp_path, state="stopped", dest=str(tmp_path / "x"), idle=1.0))
    assert result["changed"] is False
    assert client.calls == []
    assert result["saved"] == {}


def test_dest_needs_a_limit(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))])
    with pytest.raises(Failed, match="duration, idle or max_bytes"):
        run_capture(capture_module(client, tmp_path, dest=str(tmp_path / "x")))


def test_conflict_says_a_node_must_run(tmp_path):
    request = httpx.Request("POST", "http://gns3.example/v3/projects/p1/links/l1/capture/start")
    error = api_error(httpx.Response(409, request=request, json={"message": "no running node"}))
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))], start_error=error)
    with pytest.raises(Failed, match="must be running"):
        run_capture(capture_module(client, tmp_path))


def test_check_mode_starts_nothing(tmp_path):
    client = FakeClient([link("l1", ("n1", 0), ("n2", 0))])
    result = run_capture(capture_module(client, tmp_path, check_mode=True, file_name="x.pcap"))
    assert result["changed"] is True
    assert client.calls == []
    assert result["diff"]["after"] == {"capturing": True, "capture_file_name": "x.pcap"}
