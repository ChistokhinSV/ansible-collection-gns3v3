# chistokhinsv.gns3v3

[![CI](https://github.com/ChistokhinSV/ansible-collection-gns3v3/actions/workflows/ci.yml/badge.svg)](https://github.com/ChistokhinSV/ansible-collection-gns3v3/actions/workflows/ci.yml) · [Ansible Galaxy](https://galaxy.ansible.com/ui/repo/published/chistokhinsv/gns3v3/)

Ansible collection for [GNS3](https://www.gns3.com/) v3 network labs. It builds and changes labs through the GNS3 v3 API: projects, nodes, links (with filters, suspension and packet captures), snapshots, templates, images, project and node files, drawings, and who may use them: users, groups, roles, ACL entries and resource pools. Its role `lab` builds a whole lab from one topology variable and tears it down. Its inventory plugin turns the nodes of a lab into inventory hosts.

The modules use the [gns3v3](https://pypi.org/project/gns3v3/) Python library. Each one reads the current state first and changes only what differs, so you can run a playbook again with the same result. Check mode and diff mode work wherever the module documents them.

Not affiliated with the GNS3 project.

## Contents

| Name | Type | What it does |
| --- | --- | --- |
| `gns3_project` | module | Create, delete, open, close, import, clone and export projects; project settings |
| `gns3_node` | module | Create nodes from templates, change their settings and position, start, stop, suspend, restart, delete |
| `gns3_link` | module | Connect and disconnect node ports, by port name or adapter/port number; link filters (delay, loss, corruption, BPF), suspend and resume |
| `gns3_capture` | module | Start and stop packet captures on links; save them as pcap files |
| `gns3_snapshot` | module | Create, delete and restore snapshots |
| `gns3_template` | module | Create, clone, change and delete templates |
| `gns3_image` | module | Upload, create (empty QEMU disks) and delete images |
| `gns3_project_file` | module | Write and fetch files in a project folder |
| `gns3_node_file` | module | Write and fetch files of a node (Docker nodes, for example) |
| `gns3_drawing` | module | Rectangles, ellipses, lines, text and raw SVG on the project canvas, by name |
| `gns3_user` | module | Create, change, lock and delete users; their passwords and groups |
| `gns3_group` | module | Create and delete user groups; set their members |
| `gns3_role` | module | Create, describe and delete roles; set their privileges |
| `gns3_acl` | module | Give a role to a user or group on a path, project or pool (ACL entries) |
| `gns3_pool` | module | Create and delete resource pools; set their projects |
| `gns3_info` | module | Server version, computes, projects, templates, images, users, groups, roles, privileges, ACL and pools; one project's nodes, links, drawings and snapshots |
| `lab` | role | Build a lab from one topology variable (project, nodes, links, snapshot, start) and tear it down |
| `gns3` | inventory | One host per node, with `gns3_*` variables and groups per project and node type |

Every module has its documentation: `ansible-doc chistokhinsv.gns3v3.gns3_node`. The role's: `ansible-doc -t role chistokhinsv.gns3v3.lab`.

## Requirements

- ansible-core 2.20 or later
- `gns3v3` 0.9.0 or later on the host that runs the modules, usually the controller (`hosts: localhost`): `pip install -r requirements.txt` from this collection, or `pip install gns3v3`
- A GNS3 server 3.0 or later

## Installation

```bash
ansible-galaxy collection install chistokhinsv.gns3v3
pip install "gns3v3>=0.9.0"
```

From a checkout of this repository:

```bash
just build    # or: ansible-galaxy collection build
ansible-galaxy collection install chistokhinsv-gns3v3-0.3.0.tar.gz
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

## Example: a lab from one variable (role `lab`)

Describe the lab in a file, `labs/ospf.yml`:

```yaml
lab_topology:
  project: ospf-lab
  nodes:
    - {name: R1, template: Cisco IOSv, x: -150, y: 0}
    - {name: R2, template: Cisco IOSv, x: 150, y: 0}
    - {name: PC1, template: VPCS, x: -150, y: 150, start: false}
  links:
    - endpoints:
        - {node: R1, port: Gi0/0}
        - {node: R2, port: Gi0/0}
      filters:
        delay: [50, 5]          # as gns3_link
    - endpoints:
        - {node: PC1, port: Ethernet0}
        - {node: R1, port: Gi0/1}
  snapshot: baseline            # taken once, before the nodes start
  start: true                   # a node's own start wins
```

Build it, and tear it down with `-e lab_state=absent`:

```yaml
- name: OSPF lab
  hosts: localhost
  gather_facts: false
  module_defaults:
    group/chistokhinsv.gns3v3.gns3:
      host: gns3.lab.example
      password: "{{ vault_gns3_password }}"
  vars_files:
    - labs/ospf.yml
  roles:
    - chistokhinsv.gns3v3.lab
```

- `lab_state: present` (default) creates and opens the project, creates the nodes, connects the links, takes the snapshot and starts the nodes. A second run changes nothing. A node with `start: false` is not started, but a running one is not stopped either.
- `lab_state: absent` closes the project, which stops its nodes, exports it to `lab_backup_dest` when that is set (no images; an existing file is overwritten), then deletes it. A missing project is no change.
- Nodes and links in the project that the topology does not list stay, unless `lab_prune: true`; then they are deleted. Preview that with `--check`.
- Before any change the role checks that node names are unique and that each link has two ends on listed nodes. Unknown keys fail the run.
- Check mode previews nodes and links in a project that is already opened. For a project it would create or open, it reports that and stops.

## Example: a bad WAN link and a capture

```yaml
    - name: 80 ms delay and 2 % loss between R1 and R2 (found by node names)
      chistokhinsv.gns3v3.gns3_link:
        project: "{{ lab }}"
        endpoints: [{node: R1}, {node: R2}]
        filters:
          delay: [80, 10]      # latency ms, jitter ms
          packet_loss: 2       # percent

    - name: Capture on that link
      chistokhinsv.gns3v3.gns3_capture:
        project: "{{ lab }}"
        endpoints: [{node: R1}, {node: R2}]

    - name: Some traffic
      ansible.builtin.pause:
        seconds: 30

    - name: Save the capture, then stop it
      chistokhinsv.gns3v3.gns3_capture:
        project: "{{ lab }}"
        endpoints: [{node: R1}, {node: R2}]
        state: stopped
        dest: r1-r2.pcap
        idle: 3                # end the file 3 s after the last packet

    - name: A clean link again
      chistokhinsv.gns3v3.gns3_link:
        project: "{{ lab }}"
        endpoints: [{node: R1}, {node: R2}]
        filters: {}
```

`filters` states the whole set: filters you leave out are removed. `suspend: true` cuts a link without deleting it.

## Example: student accounts for a course

```yaml
    - name: A role for lab work
      chistokhinsv.gns3v3.gns3_role:
        name: lab-operator
        description: Open consoles, start and stop nodes, capture
        privileges: [Project.Audit, Node.Audit, Node.Console, Node.PowerMgmt, Link.Audit, Link.Capture]

    - name: Student accounts (the password is sent only when the account is created)
      chistokhinsv.gns3v3.gns3_user:
        name: "{{ item }}"
        user_password: "{{ initial_password }}"
        groups: [students]
      loop: [student01, student02]
      no_log: true

    - name: The course labs in one pool
      chistokhinsv.gns3v3.gns3_pool:
        name: course-labs
        projects: [ospf-lab, bgp-lab]

    - name: Students may work in every lab of the pool
      chistokhinsv.gns3v3.gns3_acl:
        group: students
        role: lab-operator
        pool: course-labs
```

`groups` (on a user), `members` (on a group), `privileges` and `projects` state the whole list; add `append: true` to add without removing. `gns3_info` with `gather: [users, groups, roles, acl, pools]` shows who may do what.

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
- GNS3 3.0 never clears a link's filters in place, and a resumed link without filters keeps dropping packets (fixed in 3.1). On 3.0, `gns3_link` therefore deletes and re-creates the link when `filters: {}` removes the last filter, or `suspend: false` resumes a link without filters. The link gets a new `link_id` (the result has `recreated: true`, `previous_link_id` and the new link), and a capture on it ends.
- GNS3 never returns a password, so `gns3_user` cannot tell whether one differs. It sends `user_password` when it creates the user; `update_password: always` sends it on every run and reports a change each time.
- An ACL entry is known by its user or group, role and path. GNS3 3.0 can store the same entry twice; `gns3_acl` keeps one and deletes the copies. Deleting a user, group, role or pool also deletes the ACL entries on its path, which GNS3 3.0 leaves behind.
- The built-in groups and roles cannot be renamed or deleted, but their members and privileges can change. Changing the privileges of a built-in role changes what every entry with that role allows.
- Taking a project out of one pool takes it out of every pool on GNS3 3.0; `gns3_pool` puts it back into the others.
- A project in a pool is hidden from users whose rights come from an entry on `/projects`: give them an entry on the pool. GNS3 3.0 keeps a record of a project after its pool or the project is deleted, and its old name after a rename: the project stays hidden, and a later project of that name cannot join any pool (500). gns3v3 0.9.0 removes or renews these records whenever this collection deletes a pool or a project or renames a project. Remove a record left by other tools with gns3v3's `remove_pool_record()`.
- A capture needs a running node on the link; it ends when a node of the link stops. GNS3 streams a capture only while it runs, so `gns3_capture` saves it (`dest`) before it stops it.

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

They create and delete projects, nodes, templates, images, users, groups, roles, ACL entries and pools named `ansible-it-*` on a real GNS3 server, and clean up after themselves. They never prune or install images, and never change the admin user or the built-in groups and roles. Use a lab server, not one that others depend on.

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
