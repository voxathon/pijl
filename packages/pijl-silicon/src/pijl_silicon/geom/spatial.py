"""Deterministic uniform-grid spatial index over numpy bounding boxes."""

from __future__ import annotations

import numpy as np

from .shapes import boxes


class SpatialIndex:
    """Uniform grid index for ``(N, 4)`` boxes.

    Insertions and query results preserve insertion order; duplicate ids can
    occur when a box covers several cells and are removed deterministically.
    Coordinates may be integers or floats.  This index is intentionally simple
    and exact (it is a broad-phase filter, never an approximate answer).
    """

    def __init__(self, items: np.ndarray | None = None, *, cell_size: float = 10.0):
        if cell_size <= 0:
            raise ValueError("cell_size must be positive")
        self.cell_size = float(cell_size)
        self._boxes = np.empty((0, 4), dtype=float)
        self._grid: dict[tuple[int, int], list[int]] = {}
        if items is not None:
            self._boxes = boxes(items)
            self._rebuild()

    def __len__(self) -> int:
        return int(self._boxes.shape[0])

    @property
    def boxes(self) -> np.ndarray:
        return self._boxes

    def _cells_for(self, box: np.ndarray) -> range:
        return range(4)  # replaced by the generator below; kept out of hot loops

    def _keys(self, box: np.ndarray):
        ix0, iy0 = np.floor(box[:2] / self.cell_size).astype(np.int64)
        ix1, iy1 = np.floor(box[2:] / self.cell_size).astype(np.int64)
        for ix in range(int(ix0), int(ix1) + 1):
            for iy in range(int(iy0), int(iy1) + 1):
                yield (ix, iy)

    def _rebuild(self) -> None:
        self._grid.clear()
        for i in range(self._boxes.shape[0]):
            for key in self._keys(self._boxes[i]):
                self._grid.setdefault(key, []).append(i)

    def insert(self, box) -> int:
        arr = boxes([box])[0]
        index = self._boxes.shape[0]
        self._boxes = np.concatenate((self._boxes, arr.reshape(1, 4)), axis=0)
        for key in self._keys(arr):
            self._grid.setdefault(key, []).append(index)
        return index

    def query(self, box) -> np.ndarray:
        """Indices of all stored boxes overlapping ``box`` (touching included)."""

        q = boxes([box])[0]
        candidates: set[int] = set()
        for key in self._keys(q):
            candidates.update(self._grid.get(key, ()))
        if not candidates:
            return np.empty(0, dtype=np.int64)
        ids = np.fromiter(sorted(candidates), dtype=np.int64)
        b = self._boxes[ids]
        mask = (
            (b[:, 0] <= q[2])
            & (b[:, 2] >= q[0])
            & (b[:, 1] <= q[3])
            & (b[:, 3] >= q[1])
        )
        return ids[mask]
