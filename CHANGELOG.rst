=================================
chistokhinsv.gns3v3 Release Notes
=================================

.. contents:: Topics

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
