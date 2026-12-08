# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

import hashlib
import os

import httpx
import pytest
from gns3v3 import GNS3LinkError
from gns3v3.errors import api_error

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    _version_tuple,
    changed_values,
    error_details,
    sync_file,
)


def http_error(status, method="PUT", path="/v3/projects/p1/files/a.txt", body=None):
    request = httpx.Request(method, "http://gns3.example" + path)
    return api_error(httpx.Response(status, request=request, json=body))


class Failed(Exception):
    pass


class FakeModule:
    """The parts of GNS3Module that sync_file uses"""

    def __init__(self, tmpdir, check_mode=False, diff=True, **params):
        self.params = {"path": "a.txt", "content": None, "src": None, "dest": None}
        self.params.update(params)
        self.tmpdir = str(tmpdir)
        self.check_mode = check_mode
        self._diff = diff

    def fail_json(self, msg, **kwargs):
        raise Failed(msg)

    def fail_gns3(self, err, msg=None, **kwargs):
        raise Failed(msg)

    def sha1(self, path):
        with open(path, "rb") as handle:
            return hashlib.sha1(handle.read()).hexdigest()

    def atomic_move(self, src, dest):
        os.replace(src, dest)


class Remote:
    """A file on the GNS3 server: None = missing"""

    def __init__(self, data=None, write_error=None):
        self.data = data
        self.write_error = write_error
        self.uploads = []

    def download(self, path):
        if self.data is None:
            raise http_error(404, method="GET")
        with open(path, "wb") as handle:
            handle.write(self.data)

    def upload(self, data):
        if self.write_error is not None:
            raise self.write_error
        self.uploads.append(data)
        self.data = data


@pytest.mark.parametrize(
    "version, expected",
    [("0.4.0", (0, 4, 0)), ("0.4.0rc1", (0, 4, 0)), ("1.10", (1, 10)), ("2", (2,))],
)
def test_version_tuple(version, expected):
    assert _version_tuple(version) == expected


def test_version_tuple_orders_numerically():
    assert _version_tuple("0.10.0") > _version_tuple("0.4.0")


def test_changed_values_skips_none_and_equal():
    current = {"x": 10, "y": 20, "name": "R1"}
    assert changed_values({"x": 10, "y": 30, "name": None, "z": 1}, current) == {"y": 30, "z": 1}


def test_error_details_of_api_error():
    err = http_error(409, body={"message": "Node is locked"})
    assert error_details(err) == {
        "status": 409,
        "method": "PUT",
        "path": "/v3/projects/p1/files/a.txt",
        "detail": "Node is locked",
    }


def test_error_details_of_library_error():
    err = GNS3LinkError(GNS3LinkError.PORT_IN_USE, "port in use", node_name="R1")
    assert error_details(err) == {"reason": "port_in_use"}


def test_error_details_of_other_errors():
    assert error_details(ValueError("x")) == {}


def test_upload_when_different(tmp_path):
    remote = Remote(b"old\n")
    module = FakeModule(tmp_path, content="new\n")
    result = sync_file(module, remote.download, remote.upload)
    assert result["changed"] is True
    assert remote.uploads == [b"new\n"]
    assert result["size"] == 4
    assert result["diff"] == {"before": "old\n", "after": "new\n"}


def test_no_upload_when_equal(tmp_path):
    remote = Remote(b"same")
    result = sync_file(FakeModule(tmp_path, content="same"), remote.download, remote.upload)
    assert result["changed"] is False
    assert remote.uploads == []
    assert "diff" not in result


def test_check_mode_reports_without_upload(tmp_path):
    remote = Remote(None)
    module = FakeModule(tmp_path, check_mode=True, content="x")
    result = sync_file(module, remote.download, remote.upload)
    assert result["changed"] is True
    assert remote.uploads == []
    assert result["diff"] == {"before": "", "after": "x"}


def test_upload_from_src_binary_has_no_diff(tmp_path):
    src = tmp_path / "blob.bin"
    src.write_bytes(b"\xff\x00\xfe")
    remote = Remote(None)
    result = sync_file(FakeModule(tmp_path, src=str(src)), remote.download, remote.upload)
    assert remote.uploads == [b"\xff\x00\xfe"]
    assert "diff" not in result


def test_missing_src_fails(tmp_path):
    remote = Remote(None)
    with pytest.raises(Failed, match="no such file"):
        sync_file(FakeModule(tmp_path, src=str(tmp_path / "nope")), remote.download, remote.upload)


def test_write_into_missing_folder_explains(tmp_path):
    remote = Remote(None, write_error=http_error(404))
    module = FakeModule(tmp_path, path="configs/a.txt", content="x")
    with pytest.raises(Failed, match="its folder must exist"):
        sync_file(module, remote.download, remote.upload)


def test_fetch_to_dest(tmp_path):
    dest = tmp_path / "out" / "a.txt"
    dest.parent.mkdir()
    remote = Remote(b"hello")
    module = FakeModule(tmp_path, dest=str(dest))
    result = sync_file(module, remote.download, remote.upload)
    assert result["changed"] is True
    assert dest.read_bytes() == b"hello"
    assert result["checksum"] == hashlib.sha1(b"hello").hexdigest()

    again = sync_file(FakeModule(tmp_path, dest=str(dest)), remote.download, remote.upload)
    assert again["changed"] is False


def test_fetch_missing_remote_fails(tmp_path):
    remote = Remote(None)
    module = FakeModule(tmp_path, dest=str(tmp_path / "a.txt"))
    with pytest.raises(Failed, match="not found on the GNS3 server"):
        sync_file(module, remote.download, remote.upload)
