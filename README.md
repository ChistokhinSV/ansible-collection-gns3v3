# chistokhinsv.gns3v3

[![CI](https://github.com/ChistokhinSV/ansible-collection-gns3v3/actions/workflows/ci.yml/badge.svg)](https://github.com/ChistokhinSV/ansible-collection-gns3v3/actions/workflows/ci.yml) · [Ansible Galaxy](https://galaxy.ansible.com/ui/repo/published/chistokhinsv/gns3v3/)

Ansible collection for [GNS3](https://www.gns3.com/) v3 network labs. It builds and changes labs through the GNS3 v3 API: projects, nodes, links, snapshots, templates, images, project and node files, drawings. Its inventory plugin turns the nodes of a lab into inventory hosts.

The modules use the [gns3v3](https://pypi.org/project/gns3v3/) Python library. Each one reads the current state first and changes only what differs, so you can run a playbook again with the same result. Check mode and diff mode work wherever the module documents them.

Not affiliated with the GNS3 project.

## Contents

| Name | Type | What it does |
| --- | --- | --- |
| `gns3_project` | module | Create, delete, open, close, import, clone and export projects; project settings |
| `gns3_node` | module | Create nodes from templates, change their settings and position, start, stop, suspend, restart, delete |
| `gns3_link` | module | Connect and disconnect node ports, by port name or adapter/port number |
| `gns3_snapshot` | module | Create, delete and restore snapshots |
| `gns3_template` | module | Create, clone, change and delete templates |
| `gns3_image` | module | Upload, create (empty QEMU disks) and delete images |
| `gns3_project_file` | module | Write and fetch files in a project folder |
| `gns3_node_file` | module | Write and fetch files of a node (Docker nodes, for example) |
| `gns3_drawing` | module | Rectangles, ellipses, lines, text and raw SVG on the project canvas, by name |
| `gns3_info` | module | Server version, computes, projects, templates, images; one project's nodes, links, drawings and snapshots |
| `gns3` | inventory | One host per node, with `gns3_*` variables and groups per project and node type |

Every module has its documentation: `ansible-doc chistokhinsv.gns3v3.gns3_node`.

## Requirements

- ansible-core 2.20 or later
- `gns3v3` 0.4.0 or later on the host that runs the modules, usually the controller (`hosts: localhost`): `pip install -r requirements.txt` from this collection, or `pip install gns3v3`
- A GNS3 server 3.0 or later

## Installation

```bash
ansible-galaxy collection install chistokhinsv.gns3v3
pip install "gns3v3>=0.4.0"
```

From a checkout of this repository:

```bash
just build    # or: ansible-galaxy collection build
ansible-galaxy collection install chistokhinsv-gns3v3-0.1.0.tar.gz
```

## Connection

Every module and the inventory plugin take the same connection options. Each falls back to an environment variable:

| Option | Environment | Default |
| --- | --- | --- |
| `host` | `GNS3_HOST` | `localhost` |
| `port` | `GNS3_PORT` | `80` |
| `username` | `GNS3_USER` | `admin` |
| `password` | `GNS3_PASSWORD` | |
| `use_https` | `GNS3_USE_HTTPS` | `false` |
| `validate_certs` | `GNS3_VERIFY_SSL` | `true` |
| `timeout` | | `30` |

The modules form the action group `chistokhinsv.gns3v3.gns3`, so you can set the connection once per play:

```yaml
- hosts: localhost
  gather_facts: false
  module_defaults:
    group/chistokhinsv.gns3v3.gns3:
      host: gns3.lab.example
      username: admin
      password: "{{ vault_gns3_password }}"
  tasks:
    - ...
```

## Example: a two-router lab

```yaml
- name: Build the OSPF lab
  hosts: localhost
  gather_facts: false
  module_defaults:
    group/chistokhinsv.gns3v3.gns3:
      host: gns3.lab.example
      password: "{{ vault_gns3_password }}"
  vars:
    lab: ospf-lab
  tasks:
    - name: Project, opened
      chistokhinsv.gns3v3.gns3_project:
        name: "{{ lab }}"
        state: opened
        settings:
          show_interface_labels: true

    - name: Routers
      chistokhinsv.gns3v3.gns3_node:
        project: "{{ lab }}"
        name: "{{ item.name }}"
        template: Cisco IOSv
        x: "{{ item.x }}"
        y: 0
      loop:
        - {name: R1, x: -150}
        - {name: R2, x: 150}

    - name: R1 Gi0/0 to R2 Gi0/0
      chistokhinsv.gns3v3.gns3_link:
        project: "{{ lab }}"
        endpoints:
          - {node: R1, port: GigabitEthernet0/0}
          - {node: R2, port: GigabitEthernet0/0}

    - name: Label
      chistokhinsv.gns3v3.gns3_drawing:
        project: "{{ lab }}"
        name: title
        shape: text
        text: OSPF area 0
        x: -60
        y: -120

    - name: Start everything
      chistokhinsv.gns3v3.gns3_node:
        project: "{{ lab }}"
        name: "{{ item }}"
        state: started
      loop: [R1, R2]

    - name: Baseline snapshot
      chistokhinsv.gns3v3.gns3_snapshot:
        project: "{{ lab }}"
        name: baseline
```

## Inventory

The inventory configuration file name must end with `gns3.yml` or `gns3.yaml`:

```yaml
# ospf.gns3.yml
plugin: chistokhinsv.gns3v3.gns3
host: gns3.lab.example
projects:
  - ospf-lab
compose:
  # GNS3 does not know the device addresses; map them yourself
  ansible_host: "{'R1': '192.0.2.1', 'R2': '192.0.2.2'}.get(inventory_hostname)"
keyed_groups:
  - key: gns3_status
    prefix: status
```

```console
$ ansible-inventory -i ospf.gns3.yml --graph
@all:
  |--@ungrouped:
  |--@gns3_project_ospf_lab:
  |  |--R1
  |  |--R2
  |--@gns3_type_qemu:
  |  |--R1
  |  |--R2
  |--@status_started:
  |  |--R1
  |  |--R2
```

Host variables: `gns3_node_id`, `gns3_node_name`, `gns3_node_type`, `gns3_status`, `gns3_console`, `gns3_console_type`, `gns3_console_host`, `gns3_template_id`, `gns3_compute_id`, `gns3_project`, `gns3_project_id`, `gns3_ports`. With no `projects`, the plugin reads every opened project. Use `hostname_format: '{project}_{node}'` when projects reuse node names.

## GNS3 behaviour to know

- GNS3 changes nodes, links and drawings of opened projects only. Open the project first (`gns3_project` with `state: opened`); the modules fail with that hint otherwise.
- Locked nodes and drawings cannot be deleted. `state: absent` unlocks them first.
- Snapshot ids change every time a project loads, so `gns3_snapshot` works by name.
- GNS3 creates no folders when it writes a project file, so a write into a folder that does not exist fails. A new project has no folders at all, not even `project-files/`.
- Uploading an image over an existing name fails in GNS3. `gns3_image` with `force: true` deletes the old image, then uploads.
- Ethernet switches always report `started`.

## Development

The tests run in a Docker image (`dev/Dockerfile`: Python 3.13, ansible-core, gns3v3, antsibull-changelog), because ansible-test needs a POSIX controller and the `ansible_collections/<namespace>/<name>` layout. The [just](https://just.systems) recipes run it:

```bash
just sanity        # ansible-test sanity
just units         # ansible-test units
just integration   # against a real GNS3 server, see below
just changelog lint
just build
```

`GNS3V3_SRC=<path to a gns3v3 source tree>` tests against that tree instead of the released library.

### Integration tests

They create and delete projects, nodes, templates and images named `ansible-it-*` on a real GNS3 server, and clean up after themselves. They never prune or install images. Use a lab server, not one that others depend on.

`just integration` reads the connection from an env file, `~/.gns3-mcp/.env` by default (set `GNS3_ENV_FILE` for another one):

```ini
GNS3_HOST=192.0.2.10
GNS3_PORT=80
GNS3_USER=admin
GNS3_PASSWORD=change-me
```

Without the dev image, copy `tests/integration/integration_config.yml.template` to `integration_config.yml` and run `ansible-test integration --allow-unsupported`.

### Releases

GitHub Actions runs sanity and unit tests on ansible-core 2.20, 2.21 and 2.22 for every push and pull request. To release:

1. Set `version` in `galaxy.yml` and add a fragment under `changelogs/fragments/`.
2. `just changelog release`, then commit.
3. Push a tag `v<version>`. The Release workflow tests, builds, publishes to Ansible Galaxy (secret `ANSIBLE_GALAXY_TOKEN`) and creates the GitHub release with the tarball.

## License

GNU General Public License v3.0 or later. See [LICENSE](LICENSE).
