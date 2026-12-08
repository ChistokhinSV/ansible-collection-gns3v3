# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations


class ModuleDocFragment:
    # Connection options shared by every module of the collection.
    DOCUMENTATION = r"""
options:
  host:
    description:
      - Address of the GNS3 v3 server (controller).
      - Read from the E(GNS3_HOST) environment variable when not set.
    type: str
    default: localhost
  port:
    description:
      - TCP port of the GNS3 server API.
      - Read from the E(GNS3_PORT) environment variable when not set.
    type: int
    default: 80
  username:
    description:
      - GNS3 user to log in as.
      - Read from the E(GNS3_USER) environment variable when not set.
    type: str
    default: admin
    aliases: [user]
  password:
    description:
      - Password of O(username).
      - Read from the E(GNS3_PASSWORD) environment variable when not set.
    type: str
  use_https:
    description:
      - Connect over HTTPS instead of HTTP.
      - Read from the E(GNS3_USE_HTTPS) environment variable when not set.
    type: bool
    default: false
  validate_certs:
    description:
      - Check the server's TLS certificate when O(use_https=true).
      - Read from the E(GNS3_VERIFY_SSL) environment variable when not set.
    type: bool
    default: true
  timeout:
    description:
      - Seconds to wait for an ordinary API request.
      - File transfers (images, exports, imports) wait up to an hour for data.
    type: float
    default: 30
requirements:
  - gns3v3 >= 0.4.0 (Python library, on the host that runs the module)
notes:
  - "The modules talk to the GNS3 API, not to lab devices. Run them on the controller
    (C(hosts: localhost)) or delegate them to a host that can reach the GNS3 server."
  - Set the connection options once for all modules with
    C(module_defaults) and the C(group/chistokhinsv.gns3v3.gns3) action group.
"""

    # File options of gns3_project_file and gns3_node_file
    FILES = r"""
options:
  path:
    description:
      - Path of the file on the GNS3 server, relative to the folder the module works in.
      - A file is written only into a folder that exists; GNS3 creates no folders.
    type: str
    required: true
  content:
    description:
      - Text to write to O(path) when the file there differs.
      - Exactly one of O(content), O(src) and O(dest) is required.
    type: str
  src:
    description:
      - Local file to copy to O(path) when the file there differs. Any content, binary too.
    type: path
  dest:
    description:
      - Local file to save a copy of O(path) to. It changes only when the content differs.
    type: path
attributes:
  check_mode:
    support: full
    description: Compares the files and reports what would change; writes nothing.
  diff_mode:
    support: full
    description: Shows the text before and after, for UTF-8 files up to 1 MiB.
"""
