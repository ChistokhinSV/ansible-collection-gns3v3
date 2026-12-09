=================================
chistokhinsv.gns3v3 Release Notes
=================================

.. contents:: Topics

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
