# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

"""gns3_user, gns3_group, gns3_role, gns3_acl, gns3_pool and the access part of gns3_info

The modules run against gns3v3's real GNS3Client on httpx.MockTransport. FakeGNS3 answers
the access API the way GNS3 3.0.6 does, quirks included (duplicate ACEs, 500 for removing
a non-member, pool removal that empties every pool of the project), so the library's
work-arounds run as they do against a real server.
"""

from __future__ import annotations

import itertools
import json
import re

import httpx
import pytest
from gns3v3 import GNS3Client

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import GNS3Module
from ansible_collections.chistokhinsv.gns3v3.plugins.modules import (
    gns3_acl,
    gns3_group,
    gns3_info,
    gns3_pool,
    gns3_role,
    gns3_user,
)

PRIVILEGES = ["Project.Audit", "Project.Modify", "Node.Audit", "Node.Console", "Template.Audit"]


class FakeGNS3:
    """In-memory GNS3 3.0.6 access API: users, groups, roles, privileges, ACL, pools"""

    def __init__(self):
        self.ids = itertools.count(1)
        self.changes = []  # (method, path) of every request that is not a GET
        self.users = {}
        self.groups = {}
        self.members = {}
        self.privileges = {"priv-%d" % n: name for n, name in enumerate(PRIVILEGES)}
        self.roles = {}
        self.role_privileges = {}
        self.acl = {}
        self.pools = {}
        self.project_pools = {}  # project id -> pool ids (GNS3 keeps one record per project)
        self.version = "3.0.6"
        self.projects = {
            "proj-1": {"project_id": "proj-1", "name": "lab-one", "status": "closed"},
            "proj-2": {"project_id": "proj-2", "name": "lab-two", "status": "opened"},
        }
        admin = self.add_user({"username": "admin", "email": "admin@example.com"}, superadmin=True)
        self.admin_id = admin["user_id"]
        for name in ("Administrators", "Users"):
            self.add_group(name, builtin=True)
        self.add_role("User", "User role", builtin=True, privileges=["priv-0", "priv-2"])

    # ---- state helpers --------------------------------------------------------------------

    def new_id(self, kind):
        return "%s-%d" % (kind, next(self.ids))

    def add_user(self, body, superadmin=False):
        user_id = self.new_id("user")
        self.users[user_id] = {
            "user_id": user_id,
            "username": body["username"],
            "email": body.get("email"),
            "full_name": body.get("full_name"),
            "is_active": body.get("is_active", True),
            "is_superadmin": superadmin,
        }
        return self.users[user_id]

    def add_group(self, name, builtin=False):
        group_id = self.new_id("group")
        self.groups[group_id] = {"user_group_id": group_id, "name": name, "is_builtin": builtin}
        self.members[group_id] = []
        return self.groups[group_id]

    def add_role(self, name, description=None, builtin=False, privileges=()):
        role_id = self.new_id("role")
        self.roles[role_id] = {
            "role_id": role_id, "name": name, "description": description, "is_builtin": builtin,
        }
        self.role_privileges[role_id] = list(privileges)
        return self.role(role_id)

    def add_pool(self, name):
        pool_id = self.new_id("pool")
        self.pools[pool_id] = {"resource_pool_id": pool_id, "name": name}
        return self.pools[pool_id]

    def add_ace(self, **fields):
        ace = {"ace_id": self.new_id("ace"), "user_id": None, "group_id": None,
               "allowed": True, "propagate": True}
        ace.update(fields)
        self.acl[ace["ace_id"]] = ace
        return ace

    def privilege(self, privilege_id):
        return {"privilege_id": privilege_id, "name": self.privileges[privilege_id], "description": ""}

    def role(self, role_id):
        privileges = [self.privilege(p) for p in self.role_privileges[role_id]]
        return dict(self.roles[role_id], privileges=privileges)

    def pool_projects(self, pool_id):
        return [p for p, pools in self.project_pools.items() if pool_id in pools]

    def group_named(self, name):
        return next(g for g in self.groups.values() if g["name"] == name)

    def member_names(self, group_name):
        group_id = self.group_named(name=group_name)["user_group_id"]
        return sorted(self.users[u]["username"] for u in self.members[group_id])

    def drop_aces(self, key, value):
        for ace_id in [a for a, ace in self.acl.items() if ace.get(key) == value]:
            del self.acl[ace_id]

    def known_path(self, path):
        if path in ("/", "/projects", "/pools", "/templates", "/access/users"):
            return True
        match = re.match(r"^/(projects|pools|access/users|access/groups|access/roles)/([^/]+)$", path)
        if not match:
            return False
        kind, item = match.groups()
        table = {"projects": self.projects, "pools": self.pools, "access/users": self.users,
                 "access/groups": self.groups, "access/roles": self.roles}[kind]
        # GNS3 3.0.6 checks the route only: any UUID fits, whether it exists or not
        return item in table or re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", item) is not None

    # ---- HTTP -----------------------------------------------------------------------------

    def handler(self, request):
        path = request.url.path
        method = request.method
        if path == "/v3/access/users/authenticate":
            return httpx.Response(200, json={"access_token": "t", "token_type": "bearer"})
        if method != "GET":
            self.changes.append((method, path))
        body = json.loads(request.content) if request.content else None
        for pattern, route in self.routes():
            match = re.fullmatch(pattern, method + " " + path)
            if match:
                answer = route(body, *match.groups())
                status, data = answer if isinstance(answer, tuple) else (200, answer)
                if data is None:
                    return httpx.Response(status)
                return httpx.Response(status, json=data)
        return httpx.Response(404, json={"message": "no route %s %s" % (method, path)})

    def routes(self):
        return [
            (r"GET /v3/version", lambda b: {"version": self.version, "local": True}),
            (r"GET /v3/projects", lambda b: list(self.projects.values())),
            (r"GET /v3/access/users", lambda b: list(self.users.values())),
            (r"POST /v3/access/users", self.create_user),
            (r"GET /v3/access/users/([^/]+)", lambda b, u: self.users[u]),
            (r"PUT /v3/access/users/([^/]+)", self.update_user),
            (r"DELETE /v3/access/users/([^/]+)", self.delete_user),
            (r"GET /v3/access/users/([^/]+)/groups", lambda b, u: [
                self.groups[g] for g, members in self.members.items() if u in members]),
            (r"GET /v3/access/groups", lambda b: list(self.groups.values())),
            (r"POST /v3/access/groups", lambda b: (201, self.add_group(b["name"]))),
            (r"GET /v3/access/groups/([^/]+)", lambda b, g: self.groups[g]),
            (r"DELETE /v3/access/groups/([^/]+)", self.delete_group),
            (r"GET /v3/access/groups/([^/]+)/members", lambda b, g: [
                self.users[u] for u in self.members[g]]),
            (r"PUT /v3/access/groups/([^/]+)/members/([^/]+)", self.add_member),
            (r"DELETE /v3/access/groups/([^/]+)/members/([^/]+)", self.remove_member),
            (r"GET /v3/access/privileges", lambda b: [self.privilege(p) for p in self.privileges]),
            (r"GET /v3/access/roles", lambda b: [self.role(r) for r in self.roles]),
            (r"POST /v3/access/roles", lambda b: (201, self.add_role(b["name"], b.get("description")))),
            (r"GET /v3/access/roles/([^/]+)", lambda b, r: self.role(r)),
            (r"PUT /v3/access/roles/([^/]+)", self.update_role),
            (r"DELETE /v3/access/roles/([^/]+)", self.delete_role),
            (r"GET /v3/access/roles/([^/]+)/privileges", lambda b, r: self.role(r)["privileges"]),
            (r"PUT /v3/access/roles/([^/]+)/privileges/([^/]+)", self.add_privilege),
            (r"DELETE /v3/access/roles/([^/]+)/privileges/([^/]+)", self.remove_privilege),
            (r"GET /v3/access/acl", lambda b: list(self.acl.values())),
            (r"POST /v3/access/acl", self.create_ace),
            (r"GET /v3/access/acl/([^/]+)", lambda b, a: self.acl[a]),
            (r"PUT /v3/access/acl/([^/]+)", self.update_ace),
            (r"DELETE /v3/access/acl/([^/]+)", lambda b, a: (204, self.acl.pop(a) and None)),
            (r"GET /v3/pools", lambda b: list(self.pools.values())),
            (r"POST /v3/pools", lambda b: (201, self.add_pool(b["name"]))),
            (r"GET /v3/pools/([^/]+)", lambda b, p: self.pools[p]),
            (r"DELETE /v3/pools/([^/]+)", self.delete_pool),
            (r"GET /v3/pools/([^/]+)/resources", lambda b, p: [
                {"resource_id": r, "resource_type": "project", "name": self.projects[r]["name"]}
                for r in self.pool_projects(p)]),
            (r"PUT /v3/pools/([^/]+)/resources/([^/]+)", self.add_resource),
            (r"DELETE /v3/pools/([^/]+)/resources/([^/]+)", self.remove_resource),
        ]

    def create_user(self, body):
        if len(body.get("password") or "") < 8:
            return 422, {"message": "password too short"}
        for user in self.users.values():
            if user["username"] == body["username"] or (body.get("email") and user["email"] == body["email"]):
                return 400, {"message": "already registered"}
        return 201, self.add_user(body)

    def update_user(self, body, user_id):
        # GNS3 3.0.6 checks a username or email against every user, the user's own too
        for user in self.users.values():
            for key in ("username", "email"):
                if body.get(key) is not None and user[key] == body[key]:
                    return 400, {"message": "%s already registered" % key}
        self.users[user_id].update({k: v for k, v in body.items() if k != "password"})
        return self.users[user_id]

    def delete_user(self, body, user_id):
        if self.users[user_id]["is_superadmin"]:
            return 403, {"message": "The super admin cannot be deleted"}
        del self.users[user_id]
        for members in self.members.values():
            if user_id in members:
                members.remove(user_id)
        self.drop_aces("user_id", user_id)  # its own entries go; entries on its path stay
        return 204, None

    def delete_group(self, body, group_id):
        if self.groups[group_id]["is_builtin"]:
            return 403, {"message": "Built-in user group cannot be deleted"}
        del self.groups[group_id]
        del self.members[group_id]
        self.drop_aces("group_id", group_id)
        return 204, None

    def add_member(self, body, group_id, user_id):
        if user_id in self.members[group_id]:
            return 400, {"message": "already a member"}
        self.members[group_id].append(user_id)
        return 204, None

    def remove_member(self, body, group_id, user_id):
        if user_id not in self.members[group_id]:
            return 500, {"message": "Database error"}
        self.members[group_id].remove(user_id)
        return 204, None

    def update_role(self, body, role_id):
        if self.roles[role_id]["is_builtin"]:
            return 403, {"message": "Built-in role cannot be updated"}
        self.roles[role_id].update(body)
        return self.role(role_id)

    def delete_role(self, body, role_id):
        if self.roles[role_id]["is_builtin"]:
            return 403, {"message": "Built-in role cannot be deleted"}
        del self.roles[role_id]
        self.drop_aces("role_id", role_id)
        return 204, None

    def add_privilege(self, body, role_id, privilege_id):
        if privilege_id not in self.role_privileges[role_id]:
            self.role_privileges[role_id].append(privilege_id)
        return 204, None

    def remove_privilege(self, body, role_id, privilege_id):
        if privilege_id not in self.role_privileges[role_id]:
            return 500, {"message": "Database error"}
        self.role_privileges[role_id].remove(privilege_id)
        return 204, None

    def create_ace(self, body):
        own = "user_id" if body.get("ace_type") == "user" else "group_id"
        if not body.get(own):
            return 500, {"message": "Database error"}
        if not self.known_path(body["path"]):
            return 400, {"message": "Path '%s' doesn't match any existing endpoint" % body["path"]}
        return 201, self.add_ace(**body)

    def update_ace(self, body, ace_id):
        missing = [k for k in ("ace_type", "path", "role_id", "allowed", "propagate") if k not in body]
        if missing:
            return 422, {"message": "missing %s" % missing}
        self.acl[ace_id].update(body)
        return self.acl[ace_id]

    def delete_pool(self, body, pool_id):
        del self.pools[pool_id]
        for pools in self.project_pools.values():
            pools.discard(pool_id)
        return 204, None

    def add_resource(self, body, pool_id, project_id):
        if project_id not in self.projects:
            return 404, {"message": "Project ID %s doesn't exist" % project_id}
        pools = self.project_pools.setdefault(project_id, set())
        if pool_id in pools:
            return 400, {"message": "already in the pool"}
        pools.add(pool_id)
        return 204, None

    def remove_resource(self, body, pool_id, project_id):
        if pool_id not in self.project_pools.get(project_id, set()):
            return 404, {"message": "not in the pool"}
        # GNS3 3.0.6 deletes the project's pool record: it leaves every pool
        self.project_pools[project_id] = set()
        return 204, None


class Failed(Exception):
    def __init__(self, msg, **kwargs):
        super().__init__(msg)
        self.kwargs = kwargs


class FakeModule:
    """GNS3Module's lookups on a real GNS3Client; fail_json raises"""

    find_project = GNS3Module.find_project
    _find_named = GNS3Module._find_named
    find_user = GNS3Module.find_user
    find_group = GNS3Module.find_group
    find_role = GNS3Module.find_role
    find_pool = GNS3Module.find_pool
    resolve_all = GNS3Module.resolve_all

    def __init__(self, client, defaults, check_mode=False, **params):
        self.client = client
        self.params = dict(defaults)
        self.params.update(params)
        self.check_mode = check_mode
        self._diff = True
        self.warnings = []

    def fail_json(self, msg, **kwargs):
        raise Failed(msg, **kwargs)

    def warn(self, msg):
        self.warnings.append(msg)


@pytest.fixture
def gns3():
    fake = FakeGNS3()
    client = GNS3Client("gns3.test", 80, "admin", "secret", transport=httpx.MockTransport(fake.handler))
    fake.client = client
    yield fake
    client.close()


USER = {"state": "present", "user_password": None, "update_password": "on_create", "email": None,
        "full_name": None, "is_active": None, "groups": None, "append": False}
GROUP = {"state": "present", "members": None, "append": False}
ROLE = {"state": "present", "description": None, "privileges": None, "append": False}
ACL = {"state": "present", "user": None, "group": None, "path": None, "project": None,
       "pool": None, "allowed": True, "propagate": True}
POOL = {"state": "present", "projects": None, "append": False}


def run(module_code, gns3, defaults, check_mode=False, **params):
    return module_code.run(FakeModule(gns3.client, defaults, check_mode=check_mode, **params))


# ---- gns3_user ------------------------------------------------------------------------------


def test_user_create_check_mode_changes_nothing(gns3):
    gns3.add_group("students")
    result = run(gns3_user, gns3, USER, check_mode=True, name="student01",
                 user_password="s3cret-pass", groups=["students"])
    assert result["changed"] and result["password_changed"]
    assert result["user"] == {} and result["groups"] == ["students"]
    assert result["diff"]["after"]["groups"] == ["students"]
    assert gns3.changes == []


def test_user_create_then_idempotent(gns3):
    gns3.add_group("students")
    params = dict(name="student01", user_password="s3cret-pass", full_name="Student 01",
                  email="s01@example.com", groups=["students"])
    first = run(gns3_user, gns3, USER, **params)
    assert first["changed"] and first["user"]["full_name"] == "Student 01"
    assert first["groups"] == ["students"] and gns3.member_names("students") == ["student01"]
    assert "password" not in json.dumps(first["diff"])

    gns3.changes.clear()
    second = run(gns3_user, gns3, USER, **params)
    assert not second["changed"] and not second["password_changed"]
    assert gns3.changes == []


def test_user_password_always_is_sent_and_reported(gns3):
    gns3.add_user({"username": "student01"})
    result = run(gns3_user, gns3, USER, name="student01", user_password="n3w-password",
                 update_password="always")
    assert result["changed"] and result["password_changed"]
    assert [m for m, p in gns3.changes] == ["PUT"]


def test_user_same_email_is_no_change(gns3):
    gns3.add_user({"username": "student01", "email": "s01@example.com"})
    result = run(gns3_user, gns3, USER, name="student01", email="s01@example.com",
                 is_active=False)
    assert result["changed"] and result["user"]["is_active"] is False
    assert result["diff"]["before"]["is_active"] is True


def test_user_missing_needs_password(gns3):
    with pytest.raises(Failed, match="give user_password"):
        run(gns3_user, gns3, USER, name="nobody")


def test_user_groups_exact_and_append(gns3):
    user = gns3.add_user({"username": "student01"})
    for name in ("a-team", "b-team", "c-team"):
        gns3.members[gns3.add_group(name)["user_group_id"]] = []
    gns3.members[gns3.group_named("a-team")["user_group_id"]].append(user["user_id"])

    result = run(gns3_user, gns3, USER, name="student01", groups=["b-team"])
    assert result["groups"] == ["b-team"] and gns3.member_names("a-team") == []

    result = run(gns3_user, gns3, USER, name="student01", groups=["c-team"], append=True)
    assert result["groups"] == ["b-team", "c-team"]
    assert result["diff"]["before"]["groups"] == ["b-team"]


def test_user_super_admin_is_not_deleted(gns3):
    with pytest.raises(Failed, match="super admin"):
        run(gns3_user, gns3, USER, name="admin", state="absent")
    assert gns3.changes == []


def test_user_absent_removes_aces_on_its_path(gns3):
    user = gns3.add_user({"username": "student01"})
    role_id = next(iter(gns3.roles))
    gns3.add_ace(ace_type="user", user_id=gns3.admin_id, role_id=role_id,
                 path="/access/users/%s" % user["user_id"])
    result = run(gns3_user, gns3, USER, name="student01", state="absent")
    assert result["changed"] and gns3.acl == {}
    assert not run(gns3_user, gns3, USER, name="student01", state="absent")["changed"]


def test_module_option_may_not_replace_a_connection_option():
    with pytest.raises(ValueError, match="password"):
        GNS3Module(argument_spec={"password": {"type": "str"}})
    with pytest.raises(ValueError, match="username"):
        GNS3Module(argument_spec={"login": {"type": "str", "aliases": ["username"]}})


# ---- gns3_group -----------------------------------------------------------------------------


def test_group_members_exact_append_and_check_mode(gns3):
    for name in ("s1", "s2", "s3"):
        gns3.add_user({"username": name})
    result = run(gns3_group, gns3, GROUP, name="students", members=["s1", "s2"])
    assert result["changed"] and result["members"] == ["s1", "s2"]
    assert result["diff"] == {"before": {}, "after": {"members": ["s1", "s2"]}}

    gns3.changes.clear()
    result = run(gns3_group, gns3, GROUP, check_mode=True, name="students", members=["s3"])
    assert result["changed"] and result["members"] == ["s3"] and gns3.changes == []

    result = run(gns3_group, gns3, GROUP, name="students", members=["s3"], append=True)
    assert result["members"] == ["s1", "s2", "s3"]
    assert not run(gns3_group, gns3, GROUP, name="students", members=["s1", "s2", "s3"])["changed"]

    result = run(gns3_group, gns3, GROUP, name="students", members=[])
    assert result["members"] == [] and gns3.member_names("students") == []


def test_group_unknown_member_fails(gns3):
    with pytest.raises(Failed, match="user not found: ghost"):
        run(gns3_group, gns3, GROUP, name="students", members=["ghost"])
    assert gns3.changes == []


def test_group_builtin_is_not_deleted(gns3):
    with pytest.raises(Failed, match="built-in group"):
        run(gns3_group, gns3, GROUP, name="Users", state="absent")


# ---- gns3_role ------------------------------------------------------------------------------


def test_role_create_with_privileges_then_idempotent(gns3):
    params = dict(name="lab-operator", description="Consoles", privileges=["Node.Console", "Project.Audit"])
    result = run(gns3_role, gns3, ROLE, check_mode=True, **params)
    assert result["changed"] and result["privileges"] == ["Node.Console", "Project.Audit"]
    assert gns3.changes == []

    result = run(gns3_role, gns3, ROLE, **params)
    assert result["changed"] and result["role"]["description"] == "Consoles"
    assert result["privileges"] == ["Node.Console", "Project.Audit"]
    assert not run(gns3_role, gns3, ROLE, **params)["changed"]


def test_role_privileges_append_and_exact(gns3):
    gns3.add_role("lab-operator", privileges=["priv-0"])
    result = run(gns3_role, gns3, ROLE, name="lab-operator", privileges=["Node.Audit"], append=True)
    assert result["privileges"] == ["Node.Audit", "Project.Audit"]
    result = run(gns3_role, gns3, ROLE, name="lab-operator", privileges=["priv-4"])
    assert result["privileges"] == ["Template.Audit"]
    assert result["diff"]["before"]["privileges"] == ["Node.Audit", "Project.Audit"]


def test_role_unknown_privilege_fails_listing_names(gns3):
    with pytest.raises(Exception, match="Node.Teleport.*GNS3 has: .*Project.Audit"):
        run(gns3_role, gns3, ROLE, name="lab-operator", privileges=["Node.Teleport"])
    assert gns3.changes == []


def test_role_builtin_keeps_description_but_privileges_change(gns3):
    with pytest.raises(Failed, match="built-in role"):
        run(gns3_role, gns3, ROLE, name="User", description="Changed")
    result = run(gns3_role, gns3, ROLE, name="User", privileges=["Template.Audit"], append=True)
    assert result["changed"] and "Template.Audit" in result["privileges"]
    with pytest.raises(Failed, match="built-in role"):
        run(gns3_role, gns3, ROLE, name="User", state="absent")


# ---- gns3_acl -------------------------------------------------------------------------------


@pytest.fixture
def subjects(gns3):
    user = gns3.add_user({"username": "student01"})
    group = gns3.add_group("students")
    role = gns3.add_role("lab-operator", privileges=["priv-3"])
    return user, group, role


def test_acl_create_idempotent_and_absent(gns3, subjects):
    params = dict(group="students", role="lab-operator", project="lab-two")
    result = run(gns3_acl, gns3, ACL, check_mode=True, **params)
    assert result["changed"] and result["ace"] == {} and gns3.changes == []
    assert result["path"] == "/projects/proj-2"

    result = run(gns3_acl, gns3, ACL, **params)
    assert result["changed"] and result["ace"]["ace_type"] == "group"
    assert result["ace"]["group_id"] == subjects[1]["user_group_id"] and result["ace"]["user_id"] is None
    assert result["diff"]["after"] == {"group": "students", "role": "lab-operator",
                                       "path": "/projects/proj-2", "allowed": True, "propagate": True}
    assert not run(gns3_acl, gns3, ACL, **params)["changed"]

    result = run(gns3_acl, gns3, ACL, state="absent", **params)
    assert result["changed"] and len(result["removed"]) == 1 and gns3.acl == {}


def test_acl_settings_change_in_place(gns3, subjects):
    ace = gns3.add_ace(ace_type="user", user_id=subjects[0]["user_id"],
                       role_id=subjects[2]["role_id"], path="/")
    result = run(gns3_acl, gns3, ACL, user="student01", role="lab-operator", path="/",
                 allowed=False, propagate=False)
    assert result["changed"] and result["ace"]["ace_id"] == ace["ace_id"]
    assert gns3.acl[ace["ace_id"]]["allowed"] is False and gns3.acl[ace["ace_id"]]["propagate"] is False
    assert result["diff"]["before"]["allowed"] is True


def test_acl_duplicates_are_reduced_to_one(gns3, subjects):
    fields = dict(ace_type="group", group_id=subjects[1]["user_group_id"],
                  role_id=subjects[2]["role_id"], path="/projects")
    stale = gns3.add_ace(allowed=False, **fields)
    good = gns3.add_ace(**fields)
    result = run(gns3_acl, gns3, ACL, group="students", role="lab-operator", path="/projects")
    assert result["changed"] and result["removed"] == [stale["ace_id"]]
    assert list(gns3.acl) == [good["ace_id"]]
    assert ("PUT", "/v3/access/acl/%s" % good["ace_id"]) not in gns3.changes


def test_acl_user_listed_path_is_mapped(gns3, subjects):
    result = run(gns3_acl, gns3, ACL, user="student01", role="lab-operator",
                 path="/users/%s" % subjects[0]["user_id"])
    assert result["ace"]["path"] == "/access/users/%s" % subjects[0]["user_id"]


def test_acl_missing_objects(gns3, subjects):
    result = run(gns3_acl, gns3, ACL, state="absent", user="ghost", role="lab-operator", path="/")
    assert not result["changed"]
    with pytest.raises(Failed, match="user 'ghost' and pool 'nopool' not found"):
        run(gns3_acl, gns3, ACL, user="ghost", role="lab-operator", pool="nopool")


def test_acl_unknown_path_is_refused_by_gns3(gns3, subjects):
    with pytest.raises(Exception, match="doesn't match any existing endpoint"):
        run(gns3_acl, gns3, ACL, user="student01", role="lab-operator", path="/projects/nope")


# ---- gns3_pool ------------------------------------------------------------------------------


def test_pool_projects_and_removal_keeps_other_pools(gns3):
    other = gns3.add_pool("other")
    gns3.project_pools["proj-1"] = {other["resource_pool_id"]}

    result = run(gns3_pool, gns3, POOL, name="course", projects=["lab-one", "proj-2"])
    assert result["changed"] and sorted(p["name"] for p in result["projects"]) == ["lab-one", "lab-two"]
    assert not run(gns3_pool, gns3, POOL, name="course", projects=["lab-two", "lab-one"])["changed"]

    result = run(gns3_pool, gns3, POOL, name="course", projects=["lab-two"])
    assert result["diff"] == {"before": {"projects": ["lab-one", "lab-two"]},
                              "after": {"projects": ["lab-two"]}}
    assert gns3.project_pools["proj-1"] == {other["resource_pool_id"]}


def test_pool_check_mode_and_absent(gns3):
    result = run(gns3_pool, gns3, POOL, check_mode=True, name="course", projects=["lab-one"])
    assert result["changed"] and result["projects"][0]["resource_id"] == "proj-1"
    assert gns3.changes == []
    created = run(gns3_pool, gns3, POOL, name="course", projects=["lab-one"])
    gns3.changes.clear()
    result = run(gns3_pool, gns3, POOL, name="course", state="absent")
    assert result["changed"] and gns3.pools == {} and "proj-1" in gns3.projects
    # gns3v3 empties it before it deletes it, so GNS3 3.0 keeps no record of the project
    pool_id = created["pool"]["resource_pool_id"]
    assert gns3.changes == [("DELETE", "/v3/pools/%s/resources/proj-1" % pool_id),
                            ("DELETE", "/v3/pools/%s" % pool_id)]
    assert not run(gns3_pool, gns3, POOL, name="course", state="absent")["changed"]


def test_pool_absent_keeps_other_pools_and_drops_aces(gns3, subjects):
    user, group, role = subjects
    keep = gns3.add_pool("keep")
    gone = run(gns3_pool, gns3, POOL, name="course", projects=["lab-one", "lab-two"])["pool"]
    run(gns3_pool, gns3, POOL, name="keep", projects=["lab-one"], append=True)
    ace = gns3.add_ace(ace_type="group", group_id=group["user_group_id"], role_id=role["role_id"],
                       path="/pools/%s" % gone["resource_pool_id"])
    result = run(gns3_pool, gns3, POOL, name="course", state="absent")
    assert result["changed"] and list(gns3.pools) == [keep["resource_pool_id"]]
    assert gns3.project_pools["proj-1"] == {keep["resource_pool_id"]}
    assert not gns3.project_pools["proj-2"] and ace["ace_id"] not in gns3.acl


def test_pool_unknown_project_fails(gns3):
    with pytest.raises(Failed, match="project not found: nolab"):
        run(gns3_pool, gns3, POOL, name="course", projects=["nolab"])


# ---- gns3_info ------------------------------------------------------------------------------


def test_info_access_gather(gns3):
    user = gns3.add_user({"username": "student01"})
    group = gns3.add_group("students")
    gns3.members[group["user_group_id"]].append(user["user_id"])
    pool = gns3.add_pool("course")
    gns3.project_pools["proj-1"] = {pool["resource_pool_id"]}
    result = run(gns3_info, gns3, {"project": None},
                 gather=["users", "groups", "roles", "privileges", "acl", "pools"])
    assert [u["username"] for u in result["users"]] == ["admin", "student01"]
    assert {g["name"]: g["members"] for g in result["groups"]}["students"] == ["student01"]
    assert result["pools"][0]["projects"][0]["name"] == "lab-one"
    assert len(result["privileges"]) == len(PRIVILEGES) and result["acl"] == []
    assert result["roles"][0]["privileges"][0]["name"] == "Project.Audit"
