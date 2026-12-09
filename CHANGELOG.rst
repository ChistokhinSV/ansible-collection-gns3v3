=================================
chistokhinsv.gns3v3 Release Notes
=================================

.. contents:: Topics

v0.4.0
======

Release Summary
---------------

Role ``lab`` builds a GNS3 lab from one topology variable (project, nodes, links, snapshot, start) and tears it down. The collection now needs gns3v3 0.9.0 or later.

Minor Changes
-------------

- The collection needs gns3v3 0.9.0 or later (``pip install -r requirements.txt``).
- gns3_pool - with ``state=absent`` gns3v3 empties the pool and deletes the ACL entries on its path before it deletes the pool, which GNS3 3.1 also needs.

Bugfixes
--------

- gns3_pool - adding a project whose name a stale pool record holds renews or removes that record and adds the project, instead of failing with 500.
- gns3_project - deleting a project that is in a resource pool, or renaming it, no longer leaves a pool record on GNS3 3.0 that hides the project and stops a later project of that name from joining a pool (500).

New Roles
---------

- chistokhinsv.gns3v3.lab - Build a GNS3 lab from one topology variable, or tear it down.

v0.3.0
======

Release Summary
---------------

Access control: new modules for users, groups, roles, ACL entries and resource pools, and ``gns3_info`` reads them. The collection now needs gns3v3 0.8.0.

Minor Changes
-------------

- The modules need the gns3v3 Python library 0.8.0 or later (was 0.7.0).
- gns3_info - new ``gather`` choices ``users``, ``groups`` (with their members), ``roles``, ``privileges``, ``acl`` and ``pools`` (with their projects).

Breaking Changes / Porting Guide
--------------------------------

- The connection option ``username`` no longer has the alias ``user``: ``gns3_acl`` uses ``user`` for the user an ACL entry is for. Write ``username`` (or set ``GNS3_USER``) where a play used ``user``.

Known Issues
------------

- gns3_project - with gns3v3 0.8.0, deleting a project that is still in a resource pool leaves a record of it in GNS3 3.0, and a later project of the same name cannot join a pool (500). Collection 0.4.0 needs gns3v3 0.9.0, which removes the record.
- gns3_user - GNS3 never returns a password, so the module cannot compare one. With ``update_password=always`` it sends ``user_password`` and reports a change on every run; the default ``on_create`` sends it only when it creates the user.

New Modules
-----------

- chistokhinsv.gns3v3.gns3_acl - Give a role to a GNS3 user or group on a path, or take it away.
- chistokhinsv.gns3v3.gns3_group - Create and delete GNS3 user groups and set their members.
- chistokhinsv.gns3v3.gns3_pool - Create and delete GNS3 resource pools and set their projects.
- chistokhinsv.gns3v3.gns3_role - Create, change and delete GNS3 roles and set their privileges.
- chistokhinsv.gns3v3.gns3_user - Create, change and delete GNS3 users.

v0.2.0
======

Release Summary
---------------

Link filters and suspension in ``gns3_link``, and the new ``gns3_capture`` module for packet captures. The collection now needs gns3v3 0.7.0.

Minor Changes
-------------

- The modules need the gns3v3 Python library 0.7.0 or later (was 0.4.0).
- gns3_link - an existing link can be given by its two node names alone (an end without ``port`` or ``adapter``); the module fails when more than one link fits.
- gns3_link - new option ``filters`` states the whole set of filters of a link (delay, packet loss, corruption, frequency drop, BPF); ``{}`` removes them all. The set is checked against the filters the link offers before anything changes.
- gns3_link - new option ``suspend`` suspends and resumes a link.
- gns3_link - returns ``recreated`` and ``previous_link_id`` when GNS3 3.0 needed the link deleted and created again (removing the last filter, or resuming a link without filters); the link then has a new ``link_id``.
- gns3_link - supports diff mode (state, filters and suspension).

Known Issues
------------

- gns3_link - on GNS3 3.0, removing every filter of a link or resuming a link without filters gives the link a new ``link_id`` and ends a capture on it. GNS3 3.0 has no way to do either in place (fixed in GNS3 3.1).

New Modules
-----------

- chistokhinsv.gns3v3.gns3_capture - Start and stop packet captures on GNS3 links and save them as pcap files.

v0.1.0
======

Release Summary
---------------

First release. Modules for GNS3 v3 projects, nodes, links, snapshots, templates, images, project and node files and drawings, plus an inventory plugin for lab nodes.

New Plugins
-----------

Inventory
~~~~~~~~~

- chistokhinsv.gns3v3.gns3 - Nodes of GNS3 projects as inventory hosts.

New Modules
-----------

- chistokhinsv.gns3v3.gns3_drawing - Add, change and remove shapes and text on a GNS3 project canvas.
- chistokhinsv.gns3v3.gns3_image - Upload, create and delete disk images on a GNS3 server.
- chistokhinsv.gns3v3.gns3_info - Read the GNS3 server version, computes, projects, templates and images, and one project's contents.
- chistokhinsv.gns3v3.gns3_link - Connect and disconnect ports of GNS3 nodes.
- chistokhinsv.gns3v3.gns3_node - Create, change, start, stop and delete nodes of a GNS3 project.
- chistokhinsv.gns3v3.gns3_node_file - Write and fetch files of a GNS3 node.
- chistokhinsv.gns3v3.gns3_project - Create, delete, open, close and export GNS3 projects.
- chistokhinsv.gns3v3.gns3_project_file - Write and fetch files in a GNS3 project folder.
- chistokhinsv.gns3v3.gns3_snapshot - Create, delete and restore snapshots of a GNS3 project.
- chistokhinsv.gns3v3.gns3_template - Create, change and delete GNS3 templates.
