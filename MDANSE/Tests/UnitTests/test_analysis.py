import numpy as np
import pytest
from MDANSE.MolecularDynamics.Analysis import (AnalysisError,
                                               mean_square_displacement_many,
                                               mean_square_fluctuation,
                                               radius_of_gyration,
                                               scipy_correlate_2D,
                                               scipy_cross_correlate)

COORDS = [
    np.array([[0, 0, 0], [0, 0, 0], [0, 0, 0]], dtype=float),
    np.array([[1, 1, 1], [2, 1, 1], [3, 1, 1]], dtype=float),
    np.array([[1, 1, 1], [2, 1, 1], [8, 1, 1]], dtype=float),
    np.array([[1, 2, 1], [2, 1, 1], [10, 5, 5], [1, 1, 2]], dtype=float),
    np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
              [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], dtype=float),
    np.array([[1, 1, 1], [2, 1, 1], [2, 2, 1], [1, 2, 1],
              [1, 1, 2], [2, 1, 2], [2, 2, 2], [1, 2, 2]], dtype=float),
]


@pytest.mark.parametrize("coords, n_configs, expected", [
    (COORDS[1], 1, [0., 1., 4.])
])
def test_mean_square_displacement(coords, n_configs, expected):
    msd = mean_square_displacement_many(coords.reshape((3, 1, 3)), n_configs)
    assert np.allclose(msd.ravel(), expected)

@pytest.mark.parametrize("coords, root, expected", [
    (COORDS[3], False, 19.625),
    (COORDS[3], True, np.sqrt(19.625)),
    (COORDS[4], False, 0.75),
])
def test_mean_square_fluctuation(coords, root, expected):
    msf = mean_square_fluctuation(coords, root=root)
    assert msf == expected

@pytest.mark.parametrize("coords, masses, root, expected", [
    (COORDS[3], None, False, 19.625),
    (COORDS[3], [1, 1, 5, 1], False, 24.15625),
    (COORDS[3], None, True, np.sqrt(19.625)),
    (COORDS[3], [1, 1, 5, 1], True, np.sqrt(24.15625)),
    (COORDS[4], None, True, np.sqrt(0.75)),
    (COORDS[4], [1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0], True, np.sqrt(0.5))
])
def test_radius_of_gyration(coords, masses, root, expected):
    rog = radius_of_gyration(coords, masses, root=root)
    assert rog == expected


@pytest.mark.parametrize("coords_0, coords_1, n_configs, n_frames, sum_axis, expected", [
    (COORDS[0], COORDS[0], 2, 2, 1, np.array([0.0, 0.0])),
    (COORDS[0], COORDS[1], 2, 2, 1, np.array([0.0, 0.0])),
    (COORDS[1], COORDS[1], 2, 2, 1, np.array([4.5, 6.0])),
    (COORDS[3], COORDS[3], 2, 3, 1, np.array([6.0, 17.5, 15.0])),
])
def test_scipy_correlate_2D(coords_0, coords_1, n_configs, n_frames, sum_axis, expected):
    corr = scipy_correlate_2D(coords_0, coords_1, n_configs, n_frames, sum_axis)
    assert np.allclose(corr, expected)


@pytest.mark.parametrize("coords_0, n_configs, n_frames, expected", [
    (COORDS[0], 2, 2, np.array(
        [[0.0, 0.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0],
         [0.0, 0.0]])),
    (COORDS[1], 2, 2, np.array(
        [[2.5, 4.0], [1.5, 2.5], [1.5, 2.5], [1.0, 1.0], [1.0, 1.0],
         [1.0, 1.0]])),
])
def test_scipy_cross_correlate(coords_0, n_configs, n_frames, expected):
    corr = scipy_cross_correlate(coords_0, n_configs, n_frames)
    assert np.allclose(np.array(corr), expected)
