from dataclasses import dataclass


@dataclass(frozen=True)
class ReleasedStop:
    node_id: str
    distance_metres: int
    next_node_id: str | None


def build_released_stops(nodes, leg_metres):
    stops = []
    cumulative = 0
    for index, node in enumerate(nodes):
        next_node = nodes[index + 1] if index + 1 < len(nodes) else None
        stops.append(ReleasedStop(node, cumulative, next_node))
        if next_node is not None:
            cumulative += leg_metres[index]
    return tuple(stops)


def index_released_stops(stops):
    by_node = {}
    for index, stop in enumerate(stops):
        by_node.setdefault(stop.node_id, index)
    by_node[stops[-1].node_id] = len(stops) - 1
    return by_node


def find_released_stop(stops, index, node_id):
    position = index.get(node_id)
    return None if position is None else stops[position]
