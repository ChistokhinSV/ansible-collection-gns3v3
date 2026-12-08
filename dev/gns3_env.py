"""GNS3_* settings inside the dev image

  gns3_env.py exports          shell lines that drop the quotes docker --env-file keeps
                               from a dotenv file (eval them)
  gns3_env.py config <file>    write ansible-test's integration_config.yml
"""

import json
import os
import shlex
import sys


def unquoted(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def setting(name, default=None):
    value = unquoted(os.environ.get(name) or "") or default
    if not value:
        sys.exit("%s is not set" % name)
    return value


def exports():
    for name, value in os.environ.items():
        if name.startswith("GNS3_") and unquoted(value) != value:
            print("export %s=%s" % (name, shlex.quote(unquoted(value))))


def config(path):
    values = {
        "gns3_host": setting("GNS3_HOST"),
        "gns3_port": int(setting("GNS3_PORT", "80")),
        "gns3_user": setting("GNS3_USER", "admin"),
        "gns3_password": setting("GNS3_PASSWORD"),
        "gns3_use_https": setting("GNS3_USE_HTTPS", "false").lower() in ("1", "true", "yes"),
    }
    with open(path, "w", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write("%s: %s\n" % (key, json.dumps(value)))  # JSON values are valid YAML


if __name__ == "__main__":
    if sys.argv[1:2] == ["exports"]:
        exports()
    elif sys.argv[1:2] == ["config"] and len(sys.argv) == 3:
        config(sys.argv[2])
    else:
        sys.exit(__doc__)
