"""Layer materials with their arithmetic shared (Sightline: see sourcemvm/README.md).

A big map has over 500 painted materials of about 340 nodes each, nearly all of it the same arithmetic with other
numbers. `Sketch` writes a material's nodes down without making them; `build` then makes each pattern once, as one node
group, with the numbers that differ between its materials as inputs. A material keeps its own textures and their
coordinates. Blender works through node groups when it draws, so the picture is the same."""

import itertools

import bpy

TEXTURE = 'ShaderNodeTexImage'
SOCKETS = {'VALUE': 'NodeSocketFloat', 'VECTOR': 'NodeSocketVector', 'RGBA': 'NodeSocketColor'}


class Out:
    """A written-down node's output."""
    __slots__ = ("node", "key")

    def __init__(self, node, key):
        self.node, self.key = node, key


class Slot:
    """A written-down node's input."""
    __slots__ = ("node", "key")

    def __init__(self, node, key):
        self.node, self.key = node, key


class Outs:
    def __init__(self, node):
        self.node = node

    def __getitem__(self, key):
        return Out(self.node, key)

    def __iter__(self):
        if self.node.kind != 'ShaderNodeSeparateXYZ':
            raise TypeError(f"The outputs of {self.node.kind} aren't listed here")
        return iter([Out(self.node, k) for k in range(3)])


class Slots:
    def __init__(self, node):
        self.node = node

    def __getitem__(self, key):
        return Slot(self.node, key)

    def __iter__(self):    # taken with zip: as many as there are values
        return (Slot(self.node, k) for k in itertools.count())


class Note:
    """One node, written down."""

    def __init__(self, kind, settings):
        self.kind = kind
        self.own = {k: settings.pop(k) for k in ("image", "label") if k in settings}
        self.settings, self.values, self.marks = settings, {}, {}
        self.inputs, self.outputs = Slots(self), Outs(self)

    def __setitem__(self, key, value):
        self.marks[key] = value

    def make(self, tree, count):
        node = tree.nodes.new(self.kind)
        for key, value in (*self.settings.items(), *self.own.items()):
            setattr(node, key, value)
        for key, value in self.marks.items():
            node[key] = value
        node.location = (220 * (count // 40), -150 * (count % 40))
        return node


def put(tree, socket, value):
    if isinstance(value, bpy.types.NodeSocket):
        tree.links.new(value, socket)
    elif socket.type == 'RGBA' and hasattr(value, '__len__') and len(value) == 3:
        socket.default_value = (*value, 1.0)
    else:
        socket.default_value = value


class Material:
    """One finished sketch: which nodes stay its own, and the pattern of the rest."""

    def __init__(self, notes, outputs, name, marks):
        self.outputs, self.name, self.marks = outputs, name, marks
        used, todo = set(), [v.node for v in outputs.values() if isinstance(v, Out)]
        while todo:
            note = todo.pop()
            if note not in used:
                used.add(note)
                todo += [v.node for v in note.values.values() if isinstance(v, Out)]
        notes = [n for n in notes if n in used]    # in the order they were written
        own, todo = set(), [n for n in notes if n.kind == TEXTURE]
        while todo:
            note = todo.pop()
            if note not in own:
                own.add(note)
                todo += [v.node for v in note.values.values() if isinstance(v, Out)]
        self.own = [n for n in notes if n in own]
        self.shared = [n for n in notes if n not in own]
        place = {n: i for i, n in enumerate(self.shared)}
        self.taken, self.numbers, seen = [], [], {}

        def said(value):
            if isinstance(value, Out):
                if value.node in place:
                    return "node", place[value.node], value.key
                k = (value.node, value.key)
                if k not in seen:
                    seen[k] = len(self.taken)
                    self.taken.append(value)
                return "own", seen[k], value.node.kind, value.key
            value = tuple(float(x) for x in value) if hasattr(value, '__len__') else float(value)
            self.numbers.append(value)
            return "number", len(value) if isinstance(value, tuple) else 0

        self.pattern = (tuple((n.kind, tuple(sorted(n.settings.items())),
                               tuple((k, said(v)) for k, v in n.values.items())) for n in self.shared),
                        tuple((k, said(v)) for k, v in outputs.items()))


def build(materials):
    """Make the node groups of all these materials. Returns them in the same order."""
    kinds = {}
    for m in materials:
        kinds.setdefault(m.pattern, []).append(m)
    made = {}
    for k, same in enumerate(kinds.values()):
        shared, inputs = arithmetic(same, f"Source layer arithmetic {k + 1:03}")
        for i, m in enumerate(same):
            made[m] = one(m, shared, {name: column[i] for name, column in inputs.items()})
    return [made[m] for m in materials], len(kinds)


def arithmetic(same, name):
    """One pattern's node group, and its number inputs: {input: its value in each material}."""
    first = same[0]
    tree = bpy.data.node_groups.new(name, 'ShaderNodeTree')
    source = tree.nodes.new('NodeGroupInput')
    real, columns, inputs = {}, {}, {}
    numbers = itertools.count()
    taken = {(v.node, v.key): i for i, v in enumerate(first.taken)}
    plugs = {}

    def given(socket, value):
        """What a socket gets: another node, one of the material's own nodes, or a number."""
        if isinstance(value, Out):
            if value.node in real:
                return real[value.node].outputs[value.key]
            i = taken[value.node, value.key]
            if i not in plugs:
                kind = 'NodeSocketFloat' if value.key == 'Alpha' else \
                    'NodeSocketColor' if value.node.kind == TEXTURE else SOCKETS[socket.type]
                tree.interface.new_socket(f"In {i + 1}", in_out='INPUT', socket_type=kind)
                plugs[i] = source.outputs[f"In {i + 1}"]
            return plugs[i]
        at = next(numbers)
        column = tuple(m.numbers[at] for m in same)
        if all(v == column[0] for v in column):
            return column[0]
        key = (column, socket.type)
        if key not in columns:
            label = f"Number {len(columns) + 1}"
            tree.interface.new_socket(label, in_out='INPUT', socket_type=SOCKETS[socket.type])
            columns[key] = source.outputs[label]
            inputs[label] = column
        return columns[key]

    for count, note in enumerate(first.shared):    # all of them first: some take what is written after them
        real[note] = note.make(tree, count)
    for note in first.shared:
        for key, value in note.values.items():
            socket = real[note].inputs[key]
            put(tree, socket, given(socket, value))
    for key in first.outputs:
        tree.interface.new_socket(key, in_out='OUTPUT',
                                  socket_type='NodeSocketColor' if key in {"Color", "Normal"} else 'NodeSocketFloat')
    end = tree.nodes.new('NodeGroupOutput')
    source.location, end.location = (-300, 0), (220 * (len(first.shared) // 40 + 1), 0)
    for key, value in first.outputs.items():
        put(tree, end.inputs[key], given(end.inputs[key], value))
    return tree, inputs


def one(material, shared, numbers):
    """A material's own group: its textures, and the shared arithmetic with its numbers."""
    tree = bpy.data.node_groups.new(material.name, 'ShaderNodeTree')
    real = {}
    for count, note in enumerate(material.own):
        real[note] = note.make(tree, count)
    for note in material.own:
        for key, value in note.values.items():
            put(tree, real[note].inputs[key], real[value.node].outputs[value.key] if isinstance(value, Out) else value)
    node = tree.nodes.new('ShaderNodeGroup')
    node.node_tree, node.location = shared, (220 * (len(material.own) // 40 + 1), 0)
    for i, value in enumerate(material.taken):
        put(tree, node.inputs[f"In {i + 1}"], real[value.node].outputs[value.key])
    for label, value in numbers.items():
        put(tree, node.inputs[label], value)
    end = tree.nodes.new('NodeGroupOutput')
    end.location = (node.location.x + 300, 0)
    for key in material.outputs:
        tree.interface.new_socket(key, in_out='OUTPUT',
                                  socket_type='NodeSocketColor' if key in {"Color", "Normal"} else 'NodeSocketFloat')
        tree.links.new(node.outputs[key], end.inputs[key])
    for key, value in material.marks.items():
        tree[key] = value
    return tree
