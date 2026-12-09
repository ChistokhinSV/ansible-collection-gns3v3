# Role chistokhinsv.gns3v3.lab

Builds a GNS3 lab from one topology variable, `lab_topology`: the project, its nodes and links, a snapshot, then node start. `lab_state: absent` closes the project, which stops its nodes, exports it when `lab_backup_dest` is set, and deletes it.

Options: `ansible-doc -t role chistokhinsv.gns3v3.lab`. An example is in the collection's README.
