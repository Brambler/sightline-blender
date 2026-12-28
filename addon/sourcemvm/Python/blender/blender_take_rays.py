"""Short rays through a map of thousands of objects (new in Sightline's copy, see sourcemvm/README.md).

`scene.ray_cast` tries every object for every ray, which took over twenty minutes to light one big map's decals and
props. Here the objects' boxes are kept in one array, and only the few a short ray touches are asked.
"""

import numpy as np


class NearRays:
    """The meshes one evaluated depsgraph shows. Make a new one after anything moved, changed or was hidden."""

    def __init__(self, depsgraph):
        self.things = []
        low, high = [], []
        for shown in depsgraph.object_instances:
            obj = shown.object
            if obj.type != 'MESH' or not shown.show_self or not len(obj.data.polygons):
                continue
            matrix = shown.matrix_world.copy()
            if not matrix.determinant():
                continue
            box = np.asarray(obj.bound_box, dtype=np.float64)
            place = np.asarray(matrix, dtype=np.float64)
            corners = box @ place[:3, :3].T + place[:3, 3]
            low.append(corners.min(axis=0))
            high.append(corners.max(axis=0))
            self.things.append((obj.original.evaluated_get(depsgraph), matrix, matrix.inverted()))
        # Boxes are kept in single precision by Blender: a millimetre more never misses a surface on the edge.
        self.low = np.asarray(low).reshape((-1, 3)) - 0.001
        self.high = np.asarray(high).reshape((-1, 3)) + 0.001

    def around(self, obj, reach):
        """The same for rays that stay within `reach` of an object: only what is near its box is looked through."""
        corners = np.asarray(obj.bound_box, dtype=np.float64) @ np.asarray(obj.matrix_world.to_3x3()).T + np.asarray(obj.matrix_world.translation)
        close = np.flatnonzero(np.all((self.low <= corners.max(axis=0) + reach) & (self.high >= corners.min(axis=0) - reach), axis=1))
        near = object.__new__(NearRays)
        near.things = [self.things[i] for i in close]
        near.low, near.high = self.low[close], self.high[close]
        return near

    def ray_cast(self, start, direction, distance):
        """The nearest surface, like `scene.ray_cast`: (found, place, normal, face, object, matrix)."""
        direction = direction.normalized()
        end = start + direction * distance
        a, b = np.asarray(start), np.asarray(end)
        close = np.flatnonzero(np.all((self.low <= np.maximum(a, b)) & (self.high >= np.minimum(a, b)), axis=1))
        best = (False, None, None, -1, None, None)
        for i in close:
            obj, matrix, inverse = self.things[i]
            local = inverse @ start
            way = inverse @ end - local
            if not way.length:
                continue
            found, place, normal, face = obj.ray_cast(local, way.normalized(), distance=way.length)
            if not found:
                continue
            place = matrix @ place
            away = (place - start).length
            if away <= distance:
                distance = away
                best = (True, place, (inverse.to_3x3().transposed() @ normal).normalized(), face, obj, matrix)
        return best
