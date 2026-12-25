"""Focused tests for numpy geometry and the deterministic spatial index."""

import numpy as np
import pytest

from pijl_silicon.geom import (
    SpatialIndex, bbox_of, boxes, polygon_area, polygon_bbox,
    polygon_centroid, rect_to_polygon, translate, validate_polygon,
)


def test_rectangle_area_centroid_and_bounds():
    polygon = rect_to_polygon([2, 3, 8, 11])
    assert polygon.shape == (5, 2)
    np.testing.assert_array_equal(polygon[0], polygon[-1])
    assert polygon_area(polygon, signed=True) == pytest.approx(48.0)
    np.testing.assert_allclose(polygon_centroid(polygon), [5, 7])
    np.testing.assert_allclose(polygon_bbox(polygon), [[2, 3, 8, 11]])
    np.testing.assert_allclose(bbox_of(boxes([[0, 4, 2, 8], [-1, 0, 3, 2]])),
                               [[-1, 0, 3, 8]])


def test_geometry_handles_empty_and_validates_gds_rings():
    assert boxes([]).shape == (0, 4)
    assert polygon_bbox(np.empty((0, 2))).shape == (0, 4)
    with pytest.raises(ValueError, match="repeat"):
        validate_polygon(np.array([[0, 0], [1, 0], [1, 1], [0, 1]]))
    with pytest.raises(ValueError, match="finite"):
        validate_polygon(np.array([[0, 0], [1, 0], [np.nan, 1], [0, 0]]))


def test_translation_does_not_mutate_input():
    points = np.array([[0, 0], [2, 0], [0, 2]], dtype=np.int64)
    moved = translate(points, 3, -4)
    np.testing.assert_array_equal(points, [[0, 0], [2, 0], [0, 2]])
    np.testing.assert_array_equal(moved, [[3, -4], [5, -4], [3, -2]])


def test_spatial_index_is_exact_and_insertion_ordered():
    index = SpatialIndex([[0, 0, 2, 2], [20, 20, 21, 21], [1, 1, 3, 3]], cell_size=10)
    np.testing.assert_array_equal(index.query([2, 0, 4, 1]), [0, 2])
    np.testing.assert_array_equal(index.query([100, 100, 101, 101]), [])
    assert index.insert([-2, -2, -1, -1]) == 3
    np.testing.assert_array_equal(index.query([-3, -3, 0, 0]), [0, 3])
    assert len(index) == 4
