#!/usr/bin/python
# Copyright: (c) 2026, Sergei Chistokhin
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: gns3_drawing
short_description: Add, change and remove shapes and text on a GNS3 project canvas
version_added: 0.1.0
description:
  - Makes sure a drawing (rectangle, ellipse, line, text or any SVG) is on the canvas of an
    opened GNS3 project, at the position and with the look given; or that it is not there.
  - GNS3 drawings have no name. The module keeps O(name) in a C(data-name) attribute of the
    drawing's SVG and finds the drawing by it. Editing the drawing in the GNS3 GUI rewrites
    the SVG and drops the name; the module then adds a new drawing.
  - Drawings without a name (made in the GUI) are changed or removed by O(drawing_id).
author:
  - Sergei Chistokhin (@ChistokhinSV)
extends_documentation_fragment:
  - chistokhinsv.gns3v3.gns3
attributes:
  check_mode:
    support: full
    description: Reports what would change; draws, changes and removes nothing.
  diff_mode:
    support: full
    description: Shows SVG, position, layer, rotation and lock before and after.
options:
  project:
    description: Name or id of the project. The project must be opened.
    type: str
    required: true
  name:
    description:
      - Name of the drawing, stored in its SVG. Unique within the project.
    type: str
  drawing_id:
    description:
      - Id of an existing drawing, for drawings without a name. The module does not create
        a drawing by id.
    type: str
  state:
    description:
      - V(present) adds the drawing when it is missing and changes what differs.
      - V(absent) removes it, locked or not.
    type: str
    choices: [present, absent]
    default: present
  shape:
    description:
      - What to draw. Required when the drawing is added; for an existing drawing the SVG
        changes only when O(shape) is given.
      - V(svg) takes the SVG document from O(svg) as it is (the name is added to it).
    type: str
    choices: [rectangle, ellipse, line, text, svg]
  x:
    description:
      - Horizontal position of the top-left corner (start of a line). A new drawing gets
        V(0) when not set.
    type: int
  y:
    description:
      - Vertical position of the top-left corner (start of a line). A new drawing gets V(0)
        when not set.
    type: int
  z:
    description:
      - Layer; higher is in front. A new drawing gets V(0) (V(1) for text) when not set.
    type: int
  rotation:
    description: Rotation in degrees. A new drawing gets V(0) when not set.
    type: int
  locked:
    description: Lock the drawing against moves in the GUI. A new drawing is not locked.
    type: bool
  width:
    description: Width of a V(rectangle).
    type: int
  height:
    description: Height of a V(rectangle).
    type: int
  rx:
    description: Horizontal radius of an V(ellipse).
    type: int
  ry:
    description: Vertical radius of an V(ellipse); the same as O(rx) for a circle.
    type: int
  dx:
    description: Horizontal length of a V(line) from O(x); negative goes left.
    type: int
  dy:
    description: Vertical length of a V(line) from O(y); negative goes up.
    type: int
  fill:
    description: Fill colour of a V(rectangle) or V(ellipse).
    type: str
    default: '#ffffff'
  border:
    description: Outline colour of a V(rectangle) or V(ellipse).
    type: str
    default: '#000000'
  border_width:
    description: Outline width of a V(rectangle) or V(ellipse), and width of a V(line).
    type: int
    default: 2
  text:
    description: The text of a V(text) drawing.
    type: str
  font_size:
    description: Font size of a V(text) drawing.
    type: int
    default: 10
  font_weight:
    description: Font weight of a V(text) drawing.
    type: str
    choices: [normal, bold]
    default: normal
  font_family:
    description: Font of a V(text) drawing.
    type: str
    default: TypeWriter
  color:
    description: Colour of a V(text) drawing or a V(line).
    type: str
    default: '#000000'
  svg:
    description: The SVG document of a V(svg) drawing.
    type: str
"""

EXAMPLES = r"""
- name: Area box behind the core routers
  chistokhinsv.gns3v3.gns3_drawing:
    project: ospf-lab
    name: area0-box
    shape: rectangle
    x: -320
    y: -120
    width: 640
    height: 240
    fill: '#e8f4ff'
    border: '#4a90d9'

- name: Area label
  chistokhinsv.gns3v3.gns3_drawing:
    project: ospf-lab
    name: area0-label
    shape: text
    text: OSPF area 0
    font_size: 14
    font_weight: bold
    x: -310
    y: -115

- name: Move the label only
  chistokhinsv.gns3v3.gns3_drawing:
    project: ospf-lab
    name: area0-label
    x: -300

- name: Remove a drawing made in the GUI
  chistokhinsv.gns3v3.gns3_drawing:
    project: ospf-lab
    drawing_id: 6f5e4d3c-0000-4000-8000-000000000007
    state: absent
"""

RETURN = r"""
drawing:
  description:
    - The drawing as GNS3 returns it. Empty when it is absent, or would be added in check
      mode.
  returned: always
  type: dict
  sample:
    drawing_id: 6f5e4d3c-0000-4000-8000-000000000007
    x: -310
    y: -115
    z: 1
    rotation: 0
    locked: false
    svg: <svg data-name="area0-label" width="138" height="33"><text ...>OSPF area 0</text></svg>
"""

from ansible_collections.chistokhinsv.gns3v3.plugins.module_utils.gns3 import (
    GNS3Error,
    GNS3Module,
    GNS3NotFoundError,
    ellipse_svg,
    line_svg,
    rectangle_svg,
    set_drawing_name,
    text_svg,
)

FIELDS = ("svg", "x", "y", "z", "rotation", "locked")
SHAPE_OPTIONS = {
    "rectangle": ("width", "height"),
    "ellipse": ("rx", "ry"),
    "line": ("dx", "dy"),
    "text": ("text",),
    "svg": ("svg",),
}


def build_svg(module):
    params = module.params
    shape = params["shape"]
    missing = [key for key in SHAPE_OPTIONS[shape] if params[key] is None]
    if missing:
        module.fail_json(msg="shape=%s needs %s" % (shape, ", ".join(missing)))
    if shape == "rectangle":
        svg = rectangle_svg(
            params["width"], params["height"], params["fill"], params["border"],
            params["border_width"],
        )
    elif shape == "ellipse":
        svg = ellipse_svg(
            params["rx"], params["ry"], params["fill"], params["border"], params["border_width"]
        )
    elif shape == "line":
        svg = line_svg(params["dx"], params["dy"], params["color"], params["border_width"])
    elif shape == "text":
        svg = text_svg(
            params["text"], params["font_size"], params["font_weight"], params["font_family"],
            params["color"],
        )
    else:
        svg = params["svg"]
    try:
        return set_drawing_name(svg, params["name"]) if params["name"] else svg
    except ValueError as err:
        module.fail_json(msg="svg: %s" % err)


def find(module, project_id):
    params = module.params
    if params["drawing_id"]:
        for drawing in module.client.get_drawings(project_id):
            if drawing.get("drawing_id") == params["drawing_id"]:
                return drawing
        return None
    return module.client.find_drawing(project_id, params["name"])


def wanted_fields(module):
    params = module.params
    wanted = {key: params[key] for key in ("x", "y", "z", "rotation", "locked")}
    if params["shape"]:
        wanted["svg"] = build_svg(module)
    return {key: value for key, value in wanted.items() if value is not None}


def run(module):
    params = module.params
    client = module.client
    result = {"changed": False, "drawing": {}}
    project_id = module.get_opened_project(params["project"])["project_id"]
    drawing = find(module, project_id)

    if params["state"] == "absent":
        if drawing is not None:
            result["changed"] = True
            if module._diff:
                result["diff"] = {"before": {k: drawing.get(k) for k in FIELDS}, "after": {}}
            if not module.check_mode:
                if drawing.get("locked"):  # GNS3 refuses to delete a locked drawing (409)
                    client.update_drawing(project_id, drawing["drawing_id"], {"locked": False})
                try:
                    client.delete_drawing(project_id, drawing["drawing_id"])
                except GNS3NotFoundError:
                    pass
        return result

    wanted = wanted_fields(module)
    if drawing is None:
        if params["drawing_id"]:
            module.fail_json(msg="Drawing %s not found" % params["drawing_id"])
        if not params["shape"]:
            module.fail_json(msg="Drawing %r does not exist; give shape to add it" % params["name"])
        new = dict({"x": 0, "y": 0, "z": 1 if params["shape"] == "text" else 0,
                    "rotation": 0, "locked": False}, **wanted)
        result["changed"] = True
        if module._diff:
            result["diff"] = {"before": {}, "after": new}
        if not module.check_mode:
            result["drawing"] = client.create_drawing(project_id, new)
        return result

    changes = {key: value for key, value in wanted.items() if drawing.get(key) != value}
    if changes:
        result["changed"] = True
        if module._diff:
            result["diff"] = {
                "before": {key: drawing.get(key) for key in changes},
                "after": changes,
            }
        if not module.check_mode:
            drawing = client.update_drawing(project_id, drawing["drawing_id"], changes)
    result["drawing"] = drawing
    return result


def main():
    module = GNS3Module(
        argument_spec=dict(
            project=dict(type="str", required=True),
            name=dict(type="str"),
            drawing_id=dict(type="str"),
            state=dict(type="str", default="present", choices=["present", "absent"]),
            shape=dict(type="str", choices=list(SHAPE_OPTIONS)),
            x=dict(type="int"),
            y=dict(type="int"),
            z=dict(type="int"),
            rotation=dict(type="int"),
            locked=dict(type="bool"),
            width=dict(type="int"),
            height=dict(type="int"),
            rx=dict(type="int"),
            ry=dict(type="int"),
            dx=dict(type="int"),
            dy=dict(type="int"),
            fill=dict(type="str", default="#ffffff"),
            border=dict(type="str", default="#000000"),
            border_width=dict(type="int", default=2),
            text=dict(type="str"),
            font_size=dict(type="int", default=10),
            font_weight=dict(type="str", default="normal", choices=["normal", "bold"]),
            font_family=dict(type="str", default="TypeWriter"),
            color=dict(type="str", default="#000000"),
            svg=dict(type="str"),
        ),
        required_one_of=[("name", "drawing_id")],
        mutually_exclusive=[("name", "drawing_id")],
        supports_check_mode=True,
    )
    try:
        result = run(module)
    except GNS3Error as err:
        module.fail_gns3(err)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
