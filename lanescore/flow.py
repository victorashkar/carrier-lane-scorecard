"""Cheapest way to send whole units through a network with limited arcs.

Shipments are sent one cheapest path at a time ("successive shortest paths").
A path may undo part of an earlier choice by going backwards along an arc that
already carries units; that is how the method corrects a greedy start and why
the end result is the cheapest possible, not just a good one. Costs must be
whole numbers so that the comparisons are exact.
"""
from collections import defaultdict, deque


class FlowNetwork:
    def __init__(self):
        self._arcs = []  # [tail, head, room left, cost per unit]; arc i ^ 1 is its reverse
        self._leaving = defaultdict(list)

    def add_arc(self, tail, head, capacity, cost):
        """Returns a handle for flow_on()."""
        if capacity < 0:
            raise ValueError("capacity cannot be negative")
        handle = len(self._arcs)
        self._arcs += [[tail, head, capacity, cost], [head, tail, 0, -cost]]
        self._leaving[tail].append(handle)
        self._leaving[head].append(handle + 1)
        return handle

    def flow_on(self, handle):
        """Units on an arc: the room its reverse arc has gained."""
        return self._arcs[handle + 1][2]

    def _cheapest_path(self, source, sink):
        """Arcs from source to sink with room left, or None (Bellman-Ford with a queue,
        because reverse arcs have negative costs)."""
        cost, via = {source: 0}, {}
        queue, queued = deque([source]), {source}
        while queue:
            node = queue.popleft()
            queued.discard(node)
            for index in self._leaving[node]:
                _, head, room, unit = self._arcs[index]
                if room > 0 and cost[node] + unit < cost.get(head, float("inf")):
                    cost[head], via[head] = cost[node] + unit, index
                    if head not in queued:
                        queue.append(head)
                        queued.add(head)
        if sink not in cost:
            return None
        path, node = [], sink
        while node != source:
            path.append(via[node])
            node = self._arcs[via[node]][0]
        return path

    def send(self, source, sink, units):
        """Send up to `units` as cheaply as possible. Returns (units sent, total cost)."""
        sent = total = 0
        while sent < units:
            path = self._cheapest_path(source, sink)
            if path is None:
                break
            step = min([units - sent] + [self._arcs[i][2] for i in path])
            for index in path:
                self._arcs[index][2] -= step
                self._arcs[index ^ 1][2] += step
                total += step * self._arcs[index][3]
            sent += step
        return sent, total
