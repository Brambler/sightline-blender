"""Makes one material of those that differ only in numbers. The numbers go onto the faces that wear it.

A map's converter writes a new material for every tint a prop comes in, so one shot can have a thousand materials of two
hundred kinds. Blender builds each of them before it draws, at several MB apiece. Here a kind is one material that reads
its tint, or whatever else differs, from face attributes; the picture stays the same.
"""

import bpy
import numpy as np

SAME = {"name", "location", "location_absolute", "width", "height", "select", "parent", "label", "color", "dimensions",
        "show_options", "show_preview", "show_texture", "hide", "use_custom_color", "warning_propagation",
        "is_active_output", "color_tag"}
NUMBERS = {"VALUE": 1, "RGBA": 3, "VECTOR": 3}
ATTRIBUTE = "own numbers {}"
MOST = 12       # numbers per face; a kind with more keeps its materials


def plain(value):
    if isinstance(value, bpy.types.ID):
        return value.as_pointer()
    if hasattr(value, "__len__") and not isinstance(value, (str, set)):
        return tuple(value)
    return tuple(sorted(value)) if isinstance(value, set) else value


def shape(tree, seen):
    """(what the tree is made of, its loose numbers). A number is (path of node names, input, kind, value)."""
    if tree in seen:
        return seen[tree]
    nodes = list(tree.nodes)
    place = {n.name: i for i, n in enumerate(nodes)}
    made, numbers = [], []
    for n in nodes:
        settings = [n.bl_idname]
        for p in n.bl_rna.properties:
            if p.is_readonly or p.identifier in SAME or n.type == "GROUP" and p.identifier == "node_tree":
                continue
            value = getattr(n, p.identifier, None)
            if p.type == "POINTER" and value is not None and not isinstance(value, bpy.types.ID):
                raise ValueError(p.identifier)
            settings.append((p.identifier, plain(value)))
        if getattr(n, "color_ramp", None) is not None:
            r = n.color_ramp
            settings.append((r.interpolation, r.color_mode, tuple((e.position, tuple(e.color)) for e in r.elements)))
        if getattr(n, "mapping", None) is not None:
            raise ValueError("curves")
        if n.type == "GROUP" and n.node_tree:
            inner, loose = shape(n.node_tree, seen)
            settings.append(inner)
            numbers += [((n.name, *path), *rest) for path, *rest in loose]
        for k, s in enumerate(n.inputs):
            if s.is_linked:
                settings.append(tuple((place[x.from_node.name], x.from_socket.identifier, x.is_muted) for x in s.links))
            elif s.type in NUMBERS and s.enabled:
                value = s.default_value
                value = (float(value),) if s.type == "VALUE" else tuple(float(v) for v in value[:3])
                settings.append(s.type)
                numbers.append(((n.name,), k, s.type, value))
            elif hasattr(s, "default_value"):
                settings.append(plain(s.default_value))
        made.append(tuple(settings))
    # Node names differ between copies; their places don't.
    seen[tree] = hash(tuple(made)), numbers
    return seen[tree]


def places(tree, numbers):
    """The numbers' paths as places in each tree, comparable between materials."""
    index = {}

    def at(t, name):
        if t not in index:
            index[t] = {n.name: i for i, n in enumerate(t.nodes)}
        return index[t][name]

    out = []
    for path, k, kind, value in numbers:
        t, steps = tree, []
        for name in path:
            steps.append(at(t, name))
            t = getattr(t.nodes[name], "node_tree", None)
        out.append((tuple(steps), k, kind))
    return out


def merge():
    """Merge the open scene's materials. Returns (how many there were, how many are left)."""
    used = [m for m in bpy.data.materials if m.users]
    # Only what meshes wear directly: a node group or an object that names a material needs that very one.
    on = bpy.data.user_map(subset=used)
    # An object that overrides one slot counts on the order of all of them.
    by_object = {s.material for o in bpy.data.objects if any(s.link == "OBJECT" for s in o.material_slots)
                 for s in [*o.material_slots] if s.material}
    by_object |= {m for o in bpy.data.objects if o.data and hasattr(o.data, "materials")
                  and any(s.link == "OBJECT" for s in o.material_slots) for m in o.data.materials if m}
    kinds, seen = {}, {}
    for m in used:
        t = m.node_tree
        if (t is None or t.animation_data or m.animation_data or m in by_object or m.library
                or any(not isinstance(u, bpy.types.Mesh) for u in on[m]) or driven(t)):
            continue
        try:
            made, numbers = shape(t, seen)
        except ValueError:
            continue
        key = (m.name.split(".")[0], made, m.use_backface_culling, m.use_backface_culling_shadow, m.surface_render_method,
               m.displacement_method, m.pass_index, m.use_transparent_shadow, m.volume_intersection_method,
               tuple(places(t, numbers)))
        kinds.setdefault(key, []).append((m, numbers))

    becomes = {}      # material: (the one it becomes, its numbers per attribute)
    for same in kinds.values():
        if len(same) < 2:
            continue
        columns = {}  # the values of one input over the kind's materials: the inputs that take them
        for i, (path, k, kind, _) in enumerate(same[0][1]):
            column = tuple(numbers[i][3] for _, numbers in same)
            if any(v != column[0] for v in column):
                columns.setdefault(column, []).append((path, k))
        if sum(len(c[0]) for c in columns) > MOST:
            continue
        # Colours take the first three places of an attribute, single numbers what is left.
        slots, singles = [], [c for c in columns if len(c[0]) == 1]
        where = {}
        for c in (c for c in columns if len(c[0]) == 3):
            where[c] = (len(slots), None)
            slots.append([c, singles.pop() if singles else None])
            if slots[-1][1]:
                where[slots[-1][1]] = (len(slots) - 1, 3)
        while singles:
            four = [singles.pop() for _ in range(min(4, len(singles)))]
            for j, c in enumerate(four):
                where[c] = (len(slots), j)
            slots.append(four)
        keep = same[0][0]
        for c, targets in columns.items():
            for path, k in targets:
                read(keep.node_tree, path, k, *where[c])
        for i, (m, _) in enumerate(same):
            rows = []
            for slot in slots:
                if len(slot[0][0]) == 3:
                    rows.append((*slot[0][i], slot[1][i][0] if slot[1] else 1.0))
                else:
                    rows.append(tuple([c[i][0] for c in slot] + [1.0] * (4 - len(slot))))
            becomes[m] = keep, rows

    for mesh in {u for m in becomes for u in on[m]}:
        wear(mesh, becomes)
    before = len(used)
    bpy.data.batch_remove([m for m in becomes if becomes[m][0] != m and not m.users])
    while loose := [g for g in bpy.data.node_groups if not g.users]:
        bpy.data.batch_remove(loose)
    return before, sum(1 for m in bpy.data.materials if m.users)


def driven(tree):
    """Animated anywhere inside?"""
    return any(n.type == "GROUP" and n.node_tree and (n.node_tree.animation_data or driven(n.node_tree)) for n in tree.nodes)


def read(tree, path, k, slot, part):
    """Give input `k` of the node at `path` the number the face carries."""
    for name in path[:-1]:
        node = tree.nodes[name]
        if node.node_tree.users > 1:    # others use this group too, with their own number
            node.node_tree = node.node_tree.copy()
        tree = node.node_tree
    node = tree.nodes[path[-1]]
    label = ATTRIBUTE.format(slot + 1)
    source = next((n for n in tree.nodes if n.type == "ATTRIBUTE" and n.attribute_name == label), None)
    if source is None:
        source = tree.nodes.new("ShaderNodeAttribute")
        source.attribute_type, source.attribute_name = "GEOMETRY", label
        source.location = node.location.x - 400, node.location.y
    if part is None:
        out = source.outputs["Color" if node.inputs[k].type == "RGBA" else "Vector"]
    elif part == 3:
        out = source.outputs["Alpha"]
    else:
        split = next((n for n in tree.nodes if n.type == "SEPARATE_COLOR" and n.inputs[0].is_linked
                      and n.inputs[0].links[0].from_node == source), None)
        if split is None:
            split = tree.nodes.new("ShaderNodeSeparateColor")
            split.location = source.location.x + 180, source.location.y
            tree.links.new(source.outputs["Color"], split.inputs[0])
        out = split.outputs[part]
    tree.links.new(out, node.inputs[k])


def wear(mesh, becomes):
    """Write the numbers onto the mesh's faces and leave one slot per material."""
    slots = list(mesh.materials)
    face = np.zeros(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("material_index", face)
    face = np.clip(face, 0, len(slots) - 1)
    rows = [becomes.get(m, (m, []))[1] for m in slots]
    for a in range(max((len(r) for r in rows), default=0)):
        table = np.array([r[a] if a < len(r) else (0, 0, 0, 0) for r in rows], np.float32)
        name = ATTRIBUTE.format(a + 1)
        attribute = mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT_COLOR", "FACE")
        attribute.data.foreach_set("color", table[face].ravel())
    now = [becomes.get(m, (m, []))[0] for m in slots]
    left = list(dict.fromkeys(now))
    mesh.materials.clear()
    for m in left:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", np.array([left.index(m) for m in now], np.int32)[face])
    mesh.update()
