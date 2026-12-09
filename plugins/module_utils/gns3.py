# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

"""Shared code of the chistokhinsv.gns3v3 modules.

Modules import gns3v3 names from here, never from gns3v3 itself: the import is
guarded, so a host without gns3v3 gets a clear message instead of a traceback.
"""

from __future__ import annotations

import os
import traceback
from typing import Any

from ansible.module_utils.basic import AnsibleModule, env_fallback, missing_required_lib
from ansible.module_utils.common.text.converters import to_native

# 0.9.0: link filters, suspend / resume and captures (0.6.0), Topology.links_between (0.7.0),
# users, groups, roles, ACL entries and pools (gns3v3.access, 0.8.0), pool deletes and
# project deletes and renames that leave no pool records on GNS3 3.0 (0.9.0)
GNS3V3_MIN_VERSION = "0.9.0"

# Names the modules import from here (some come from gns3v3 unchanged)
__all__ = [
    "GNS3APIError",
    "GNS3AmbiguousNameError",
    "GNS3ConflictError",
    "GNS3Error",
    "GNS3LinkError",
    "GNS3Module",
    "GNS3NotFoundError",
    "FILE_ARGUMENT_SPEC",
    "FILE_MODES",
    "HAS_GNS3V3",
    "LINK_ENDPOINT_OPTIONS",
    "acl_path",
    "changed_properties",
    "changed_values",
    "check_endpoints",
    "check_link_filters",
    "describe_port",
    "drawing_name",
    "ellipse_svg",
    "error_details",
    "find_endpoint_link",
    "gns3_argument_spec",
    "line_svg",
    "node_property",
    "normalize_link_filters",
    "plan_membership",
    "rectangle_svg",
    "resolve_privileges",
    "set_drawing_name",
    "sync_file",
    "text_svg",
]

try:
    import gns3v3
    from gns3v3 import (
        GNS3AmbiguousNameError,
        GNS3APIError,
        GNS3Client,
        GNS3ConflictError,
        GNS3Error,
        GNS3LinkError,
        GNS3NotFoundError,
    )
    from gns3v3.access import acl_path, membership_changes, resolve_privileges
    from gns3v3.drawings import (
        drawing_name,
        ellipse_svg,
        line_svg,
        rectangle_svg,
        set_drawing_name,
        text_svg,
    )
    from gns3v3.links import check_link_filters, normalize_link_filters
    from gns3v3.nodes import changed_properties, node_property
except ImportError:
    HAS_GNS3V3 = False
    GNS3V3_IMPORT_ERROR: str | None = traceback.format_exc()

    # Stand-ins so modules can name them in except clauses; GNS3Module fails
    # before any of them could be raised.
    class GNS3Error(Exception):  # type: ignore[no-redef]
        pass

    class GNS3APIError(GNS3Error):  # type: ignore[no-redef]
        pass

    class GNS3NotFoundError(GNS3APIError):  # type: ignore[no-redef]
        pass

    class GNS3ConflictError(GNS3APIError):  # type: ignore[no-redef]
        pass

    class GNS3AmbiguousNameError(GNS3Error):  # type: ignore[no-redef]
        pass

    class GNS3LinkError(GNS3Error):  # type: ignore[no-redef]
        pass

    drawing_name = set_drawing_name = None  # type: ignore[assignment]
    ellipse_svg = line_svg = rectangle_svg = text_svg = None  # type: ignore[assignment]
    changed_properties = node_property = None  # type: ignore[assignment]
    check_link_filters = normalize_link_filters = None  # type: ignore[assignment]
    acl_path = membership_changes = resolve_privileges = None  # type: ignore[assignment]

else:
    HAS_GNS3V3 = True
    GNS3V3_IMPORT_ERROR = None


def gns3_argument_spec() -> dict[str, Any]:
    """Connection options of every module (doc fragment chistokhinsv.gns3v3.gns3)"""
    return dict(
        host=dict(type="str", default="localhost", fallback=(env_fallback, ["GNS3_HOST"])),
        port=dict(type="int", default=80, fallback=(env_fallback, ["GNS3_PORT"])),
        # No alias "user": gns3_acl names the user an entry is for with that option
        username=dict(type="str", default="admin", fallback=(env_fallback, ["GNS3_USER"])),
        password=dict(type="str", no_log=True, fallback=(env_fallback, ["GNS3_PASSWORD"])),
        use_https=dict(type="bool", default=False, fallback=(env_fallback, ["GNS3_USE_HTTPS"])),
        validate_certs=dict(
            type="bool", default=True, fallback=(env_fallback, ["GNS3_VERIFY_SSL"])
        ),
        timeout=dict(type="float", default=30.0),
    )


def _version_tuple(version: str) -> tuple[int, ...]:
    parts = []
    for part in version.split("."):
        digits = ""
        for char in part:
            if not char.isdigit():
                break
            digits += char
        parts.append(int(digits or 0))
    return tuple(parts)


def error_details(err: BaseException) -> dict[str, Any]:
    """What a failed GNS3 call returns besides msg: HTTP status and GNS3's reason"""
    details: dict[str, Any] = {}
    if isinstance(err, GNS3APIError):
        for key, attr in (("status", "status_code"), ("method", "method"), ("path", "path")):
            try:
                details[key] = getattr(err, attr)
            except Exception:  # an error built without request/response
                pass
        detail = getattr(err, "detail", None)
        if detail:
            details["detail"] = detail
    reason = getattr(err, "reason", None)
    if reason:
        details["reason"] = reason
    return details


class GNS3Module(AnsibleModule):
    """AnsibleModule with the connection options and a lazily created GNS3Client"""

    def __init__(self, argument_spec: dict[str, Any] | None = None, **kwargs: Any) -> None:
        spec = gns3_argument_spec()
        own = argument_spec or {}
        # A module option must not replace a connection option or alias: the module would
        # log in with the value meant for the object it manages
        taken = set(spec) | {alias for option in spec.values() for alias in option.get("aliases", [])}
        clash = sorted(taken & (set(own) | {a for o in own.values() for a in o.get("aliases", [])}))
        if clash:
            raise ValueError("module options clash with connection options: %s" % ", ".join(clash))
        spec.update(own)
        self._client: Any = None
        super().__init__(argument_spec=spec, **kwargs)
        if not HAS_GNS3V3:
            self.fail_json(msg=missing_required_lib("gns3v3"), exception=GNS3V3_IMPORT_ERROR)
        found = getattr(gns3v3, "__version__", "0")
        if _version_tuple(found) < _version_tuple(GNS3V3_MIN_VERSION):
            self.fail_json(
                msg="gns3v3 >= %s is required on this host, found %s" % (GNS3V3_MIN_VERSION, found)
            )

    @property
    def client(self) -> Any:
        """Blocking GNS3Client; logs in on its first request"""
        if self._client is None:
            params = self.params
            self._client = GNS3Client(
                host=params["host"],
                port=params["port"],
                username=params["username"],
                password=params["password"] or "",
                use_https=params["use_https"],
                verify_ssl=params["validate_certs"],
                timeout=params["timeout"],
            )
        return self._client

    def close(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            try:
                client.close()
            except Exception:  # closing never hides the result
                pass

    def exit_json(self, **kwargs: Any) -> None:  # type: ignore[override]
        self.close()
        super().exit_json(**kwargs)

    def fail_json(self, msg: str, **kwargs: Any) -> None:  # type: ignore[override]
        self.close()
        super().fail_json(msg=msg, **kwargs)

    def fail_gns3(self, err: BaseException, msg: str | None = None, **kwargs: Any) -> None:
        """Fail with GNS3's answer: status, detail and (for library errors) reason"""
        text = to_native(err)
        kwargs.update(error_details(err))
        self.fail_json(msg="%s: %s" % (msg, text) if msg else text, **kwargs)

    # Lookups shared by the modules

    def find_project(self, ref: str) -> dict[str, Any] | None:
        """Project by exact name, else by project_id"""
        project = self.client.find_project(ref)
        if project is not None:
            return project
        for project in self.client.get_projects():
            if project.get("project_id") == ref:
                return project
        return None

    def get_project(self, ref: str) -> dict[str, Any]:
        """Project by name or id; fails the module when there is none"""
        project = self.find_project(ref)
        if project is None:
            self.fail_json(msg="GNS3 project %r not found" % ref)
        return project  # type: ignore[return-value]

    def find_node(self, project_id: str, ref: str) -> dict[str, Any] | None:
        """Node by exact name, else by node_id"""
        node = self.client.find_node(project_id, ref)
        if node is not None:
            return node
        for node in self.client.get_nodes(project_id):
            if node.get("node_id") == ref:
                return node
        return None

    def get_opened_project(self, ref: str) -> dict[str, Any]:
        """Project by name or id, which must be opened: GNS3 changes nodes, links and
        drawings of opened projects only"""
        project = self.get_project(ref)
        if project.get("status") != "opened":
            self.fail_json(
                msg="GNS3 project %r is %s; open it first (chistokhinsv.gns3v3.gns3_project "
                "with state=opened)" % (project["name"], project.get("status")),
                project=project,
            )
        return project

    def find_template(self, ref: str) -> dict[str, Any] | None:
        """Template by exact name, else by template_id"""
        template = self.client.find_template(ref)
        if template is not None:
            return template
        for template in self.client.get_templates():
            if template.get("template_id") == ref:
                return template
        return None

    def get_node(self, project: dict[str, Any], ref: str) -> dict[str, Any]:
        node = self.find_node(project["project_id"], ref)
        if node is None:
            self.fail_json(msg="Node %r not found in GNS3 project %r" % (ref, project["name"]))
        return node  # type: ignore[return-value]

    # Access control: users, groups, roles and pools by name, else by id

    def _find_named(self, find: Any, list_all: Any, id_key: str, ref: str) -> dict[str, Any] | None:
        item = find(ref)
        if item is not None:
            return item
        for item in list_all():
            if item.get(id_key) == ref:
                return item
        return None

    def find_user(self, ref: str) -> dict[str, Any] | None:
        """User by username, else by user_id"""
        return self._find_named(self.client.find_user, self.client.get_users, "user_id", ref)

    def find_group(self, ref: str) -> dict[str, Any] | None:
        """User group by name, else by user_group_id"""
        return self._find_named(
            self.client.find_group, self.client.get_groups, "user_group_id", ref
        )

    def find_role(self, ref: str) -> dict[str, Any] | None:
        """Role by name, else by role_id"""
        return self._find_named(self.client.find_role, self.client.get_roles, "role_id", ref)

    def find_pool(self, ref: str) -> dict[str, Any] | None:
        """Resource pool by name, else by resource_pool_id"""
        return self._find_named(
            self.client.find_pool, self.client.get_pools, "resource_pool_id", ref
        )

    def resolve_all(self, kind: str, refs: list[str]) -> list[dict[str, Any]]:
        """The users, groups, projects or roles that refs name; fails naming every missing one

        kind: user, group, project or role.
        """
        find = {
            "user": self.find_user,
            "group": self.find_group,
            "project": self.find_project,
            "role": self.find_role,
        }[kind]
        found, missing = [], []
        for ref in refs:
            item = find(ref)
            if item is None:
                missing.append(ref)
            else:
                found.append(item)
        if missing:
            self.fail_json(msg="GNS3 %s not found: %s" % (kind, ", ".join(missing)))
        return found


def changed_values(wanted: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Keys of wanted whose value differs from current (None in wanted = leave as is)"""
    return {
        key: value
        for key, value in wanted.items()
        if value is not None and current.get(key) != value
    }


def plan_membership(
    current: list[str], requested: list[str], append: bool
) -> tuple[list[str], list[str], list[str]]:
    """(ids wanted, ids to add, ids to remove) for a member list

    append keeps the current ids and adds the requested ones; otherwise the requested ids
    become the whole list.
    """
    wanted = list(dict.fromkeys((list(current) if append else []) + list(requested)))
    add, remove = membership_changes(current, wanted)
    return wanted, add, remove


# Links: gns3_link and gns3_capture

# One end of a link (the endpoints option): a node, and a port by name or by numbers
LINK_ENDPOINT_OPTIONS = dict(
    node=dict(type="str", required=True),
    port=dict(type="str"),
    adapter=dict(type="int"),
    port_number=dict(type="int", default=0),
)


def check_endpoints(module: Any, endpoints: list[dict[str, Any]]) -> None:
    """Fail unless there are two ends, none naming its port both by name and by number"""
    if len(endpoints) != 2:
        module.fail_json(msg="endpoints must name exactly two ends")
    for end in endpoints:
        if end.get("port") is not None and end.get("adapter") is not None:
            module.fail_json(msg="endpoint %r: give port or adapter, not both" % end["node"])


def _endpoint_port(topology: Any, end: dict[str, Any]) -> Any:
    """The Port an end names; None for an end that gives only its node"""
    if end.get("port") is not None:
        return topology.port_by_spec(end["node"], end["port"])
    if end.get("adapter") is not None:
        return topology.port_by_spec(end["node"], (end["adapter"], end.get("port_number") or 0))
    return None


def describe_port(port: Any, end: dict[str, Any] | None = None) -> dict[str, Any]:
    """An end as the modules return it; only the node when no port is known"""
    if port is None:
        return {"node": (end or {}).get("node")}
    return {
        "node": port.node_name,
        "node_id": port.node_id,
        "adapter": port.adapter,
        "port_number": port.port,
        "port": port.name,
    }


def _same_port(a: Any, b: Any) -> bool:
    return (a.node_id, a.adapter, a.port) == (b.node_id, b.adapter, b.port)


def find_endpoint_link(
    module: Any, topology: Any, endpoints: list[dict[str, Any]]
) -> tuple[dict[str, Any] | None, list[Any]]:
    """The link between two ends, or None, and the two ends as Ports (None if unknown)

    An end that names its port must be on the link; an end that gives only its node matches
    any port of that node (Topology.links_between). When that leaves more than one link the
    module fails and lists them. With a link found, the ends are its ports, in the order of
    `endpoints`.
    """
    ports = [_endpoint_port(topology, end) for end in endpoints]
    if ports[0] is not None and ports[1] is not None:
        return topology.find_link(ports[0], ports[1]), ports
    links = topology.links_between(endpoints[0]["node"], endpoints[1]["node"])
    for port in ports:
        if port is not None:
            links = [
                link
                for link in links
                if any(_same_port(port, end) for end in topology.link_ports(link))
            ]
    if len(links) > 1:
        module.fail_json(
            msg="%d links connect %s and %s; name the port of one end"
            % (len(links), endpoints[0]["node"], endpoints[1]["node"]),
            links=[
                {
                    "link_id": link["link_id"],
                    "endpoints": [describe_port(p) for p in topology.link_ports(link)],
                }
                for link in links
            ],
        )
    if not links:
        return None, ports
    link = links[0]
    ends = topology.link_ports(link)
    if len(ends) == 2:
        first, second = ends
        # Keep the order of endpoints: swap when the first end is the second endpoint's
        if (ports[0] is not None and not _same_port(ports[0], first)) or (
            ports[1] is not None and _same_port(ports[1], first)
        ):
            first, second = second, first
        elif ports[0] is None and ports[1] is None and first.node_name != endpoints[0]["node"]:
            first, second = second, first
        ports = [first, second]
    return link, ports


# Files: gns3_project_file and gns3_node_file

DIFF_LIMIT = 1024 * 1024  # bytes; bigger files get no text diff

FILE_ARGUMENT_SPEC = dict(
    path=dict(type="str", required=True),
    content=dict(type="str"),
    src=dict(type="path"),
    dest=dict(type="path"),
)
FILE_MODES = dict(
    mutually_exclusive=[("content", "src", "dest")],
    required_one_of=[("content", "src", "dest")],
)


def _read(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


def _text(data: bytes | None) -> str | None:
    if data is None or len(data) > DIFF_LIMIT:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def sync_file(module: GNS3Module, download: Any, upload: Any) -> dict[str, Any]:
    """Upload content/src when it differs from the GNS3 copy, or fetch the GNS3 copy to dest

    download(local_path) saves the GNS3 copy (GNS3NotFoundError when there is none);
    upload(data) writes it.
    """
    params = module.params
    result: dict[str, Any] = {"changed": False, "path": params["path"]}
    remote_copy = os.path.join(module.tmpdir, "gns3-file")
    try:
        download(remote_copy)
        current: bytes | None = _read(remote_copy)
    except GNS3NotFoundError:
        current = None

    if params["dest"] is not None:
        if current is None:
            module.fail_json(msg="%s not found on the GNS3 server" % params["path"])
        dest = params["dest"]
        old = _read(dest) if os.path.isfile(dest) else None
        result.update(dest=dest, size=len(current), checksum=module.sha1(remote_copy))
        if old != current:
            result["changed"] = True
            if not module.check_mode:
                parent = os.path.dirname(os.path.abspath(dest))
                if not os.path.isdir(parent):
                    module.fail_json(msg="dest: folder %s does not exist" % parent)
                module.atomic_move(remote_copy, os.path.abspath(dest))
        wanted, before = current, old
    else:
        if params["content"] is not None:
            wanted = params["content"].encode("utf-8")
        else:
            if not os.path.isfile(params["src"]):
                module.fail_json(msg="src: no such file: %s" % params["src"])
            wanted = _read(params["src"])
        result["size"] = len(wanted)
        before = current
        if current != wanted:
            result["changed"] = True
            if not module.check_mode:
                try:
                    upload(wanted)
                except GNS3NotFoundError as err:
                    # GNS3 creates no folders: a write into a missing one answers 404
                    module.fail_gns3(
                        err,
                        msg="Cannot write %s; its folder must exist on the GNS3 server"
                        % params["path"],
                    )

    if result["changed"] and module._diff:
        before_text, after_text = _text(before), _text(wanted)
        if (before is None or before_text is not None) and after_text is not None:
            result["diff"] = {"before": before_text or "", "after": after_text}
    return result
