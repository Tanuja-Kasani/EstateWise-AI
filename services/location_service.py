"""Read the verified administrative hierarchy without inventing urban nodes."""

import csv
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HIERARCHY = ROOT / "data/processed/location_hierarchy.csv"
PARENT_KIND = {"district": {"state"}, "mandal": {"district"}, "city": {"district"},
               "village": {"mandal", "city"}, "locality": {"mandal", "city"}}


class LocationService:
    def __init__(self, path=HIERARCHY):
        self._nodes = {}
        self._children = defaultdict(list)
        with Path(path).open(encoding="utf-8-sig", newline="") as source:
            for node in csv.DictReader(source):
                key = node["location_id"]
                if not key or key in self._nodes:
                    raise ValueError(f"Missing or repeated location ID: {key}")
                self._nodes[key] = node
                self._children[node["parent_id"]].append(key)
        for node in self._nodes.values():
            parent = self._nodes.get(node["parent_id"])
            if node["kind"] == "state" and not node["parent_id"]:
                continue
            if not parent or parent["kind"] not in PARENT_KIND.get(node["kind"], set()):
                raise ValueError(f"Invalid location parent: {node['location_id']}")
        for children in self._children.values():
            children.sort(key=lambda key: (self._nodes[key]["name"].casefold(), key))

    def get(self, location_id):
        if not isinstance(location_id, str) or location_id not in self._nodes:
            raise ValueError(f"Unknown location ID: {location_id}")
        return dict(self._nodes[location_id])

    def children(self, parent_id=None):
        if parent_id is not None:
            self.get(parent_id)
        return [self.get(key) for key in self._children.get(parent_id or "", ())]

    def path(self, location_id):
        path = []
        node = self.get(location_id)
        while node:
            path.append(node)
            node = self.get(node["parent_id"]) if node["parent_id"] else None
        return path[::-1]

    def descendant_ids(self, location_id):
        self.get(location_id)
        pending = [location_id]
        result = set()
        while pending:
            key = pending.pop()
            result.add(key)
            pending.extend(self._children.get(key, ()))
        return result

    def search(self, query, parent_id=None, limit=20):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("A nonempty location search query is required")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100")
        keys = self.descendant_ids(parent_id) - {parent_id} if parent_id is not None else self._nodes
        term = query.strip().casefold()
        results = [key for key in keys if term in self._nodes[key]["name"].casefold()]
        results.sort(key=lambda key: (self._nodes[key]["name"].casefold() != term,
                                      self._nodes[key]["name"].casefold(), key))
        return [{**self.get(key), "path": self.path(key)} for key in results[:limit]]
