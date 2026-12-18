"""Worker-local static data and request-local routing costs."""
from dataclasses import dataclass
from threading import Lock
from types import MappingProxyType

from . import segment_cache
from .segment_costs import cost, evaluate
from .segment_features import KINDS


class MissingLayer(ValueError):
    pass


@dataclass(frozen=True)
class PreparedLayer:
    router: object
    layer: str
    edges: MappingProxyType

    def costs(self, router, reports, layer, factor):
        if router is not self.router or layer != self.layer:
            raise ValueError("Prepared layer mismatch")
        cost(1, 0, 0, factor)  # Validate even before graph traversal.
        return RequestCosts(self.edges, router.scores(reports), factor)


class RequestCosts(dict):
    """The graph can revisit an edge in multiple searches in one comparison."""
    def __init__(self, edges, scores, factor):
        super().__init__()
        self.edges = edges
        self.scores = scores
        self.factor = factor

    def __missing__(self, edge):
        length, idx, proximity = self.edges[edge]
        result = cost(length, float(self.scores[idx]), proximity, self.factor)
        self[edge] = result
        return result


class SegmentStore:
    def __init__(self, router):
        self.router = router
        self.lock = Lock()
        self.key = None
        self.layers = {}

    def get(self, layer):
        if layer not in KINDS:
            raise ValueError("Unknown layer")
        # Hash source contents outside the lock. Never cache reports or paths.
        loader = segment_cache.load
        key = (loader, segment_cache.fingerprint())
        with self.lock:
            if self.key != key:
                rows, _ = loader()
                if segment_cache.fingerprint() != key[1]:
                    raise ValueError("Inputs changed during load")
                self.rows = rows
                self.layers = {}
                self.key = key
            if layer not in self.layers:
                if any(row[f"{layer}_proximity"] is None for row in self.rows):
                    raise MissingLayer(f"Missing {layer} proximity. Choose another layer.")
                checked = evaluate(self.router, self.rows, [], layer, 0)
                edges = {edge: (data["length_m"], self.router.g.edges[edge]["idx"],
                                data["proximity"]) for edge, data in checked.items()}
                self.layers[layer] = PreparedLayer(self.router, layer, MappingProxyType(edges))
            return self.layers[layer]
