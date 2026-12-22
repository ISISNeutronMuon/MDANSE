#    This file is part of MDANSE.
#
#    MDANSE is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
from __future__ import annotations

import itertools as it
from typing import TYPE_CHECKING

import numpy as np
from scipy import fft

from MDANSE.Mathematics.Geometry import center_of_mass

if TYPE_CHECKING:
    from MDANSE.util_types import FloatArray


class AnalysisError(Exception):
    pass


def scipy_cross_correlate(
    series: FloatArray, n_configs: int, n_frames: int
) -> list[FloatArray]:
    """Calculates the cross correlation function between different terms
    in the last index of series e.g. if the series has in the last index
    coordinates x, y, and z then the cross correlation function return
    the correlation functions c_xx, c_xy, c_xz, c_yy, c_yz, and c_zz.

    Parameters
    ----------
    series : FloatArray
        The time series.
    n_configs : int
        Size of the window used to correlated positions.
    n_frames : int
        Number of frames the resulting correlation function will have.

    Returns
    -------
    list[FloatArray]
        A list of the cross correlation results.
    """
    fast_len = fft.next_fast_len(series.shape[0])
    v = fft.rfft(series, n=fast_len, axis=0)
    w = fft.rfft(series[:n_configs], n=fast_len, axis=0)
    cfs = []
    for i, j in it.combinations_with_replacement(range(series.shape[-1]), 2):
        cfs.append(
            fft.irfft(v[..., i] * w[..., j].conj(), n=fast_len, axis=0)[:n_frames]
            / n_configs
        )
    return cfs


def msd_cross_terms(
    coords: FloatArray, n_configs: int, n_frames: int
) -> list[FloatArray]:
    """Calculates the means squared displacement between different terms
    in the last index of coords e.g. if coords has in its last index
    coordinates x, y, and z then msd returns the MSD <(x(t)-x(0))(x(t)-x(0))>,
    <(x(t)-x(0))(y(t)-y(0))>, <(x(t)-x(0))(y(t)-y(0))>, and, etc.

    Parameters
    ----------
    coords : FloatArray
        The time series of coordinates.
    n_configs : int
        Size of the window used to correlated positions.
    n_frames : int
        Number of frames the resulting correlation function will have.

    Returns
    -------
    list[FloatArray]
        A list of the MSD cross terms.
    """
    fast_len = fft.next_fast_len(coords.shape[0])

    u = fft.rfft(coords, n=fast_len, axis=0)
    v = fft.rfft(coords[:n_configs], n=fast_len, axis=0)
    w = fft.rfft(np.ones(n_configs), n=fast_len)

    msds = []
    for i, j in it.combinations_with_replacement(range(coords.shape[-1]), 2):
        xty0 = (
            fft.irfft(u[:, i] * v[:, j].conj(), n=fast_len, axis=0)[:n_frames]
            / n_configs
        )
        ytx0 = (
            fft.irfft(u[:, j] * v[:, i].conj(), n=fast_len, axis=0)[:n_frames]
            / n_configs
        )
        uv = fft.rfft(coords[:, i] * coords[:, j], n=fast_len, axis=0)
        xtyt = fft.irfft(uv * w.conj(), n=fast_len, axis=0)[:n_frames] / n_configs
        msds.append(xtyt[0] + xtyt - xty0 - ytx0)

    return msds


def scipy_correlate_2D(
    input_array_1: FloatArray,
    input_array_2: FloatArray,
    n_configs: int,
    n_frames: int,
    sum_axis: int = 1,
) -> FloatArray:
    """Calculates the cross correlation between two time series arrays.

    Parameters
    ----------
    input_array_1 : FloatArray
        A time series array.
    input_array_2 : FloatArray
        A time series array.
    n_configs : int
        Size of the window used to correlated positions.
    n_frames : int
        Number of frames the resulting correlation function will have.
    sum_axis : int
        Sum over a specific indexes prior to the iFFT.

    Returns
    -------
    FloatArray
        The correlation function between two time series arrays.
    """
    fast_len = fft.next_fast_len(input_array_1.shape[0])
    v = fft.rfft(input_array_1, n=fast_len, axis=0)
    w = fft.rfft(input_array_2[:n_configs], n=fast_len, axis=0)
    return (
        fft.irfft(np.sum(v * w.conj(), axis=sum_axis), n=fast_len, axis=0)[:n_frames]
        / n_configs
    )


def mean_square_displacement_many(coords: FloatArray, n_configs: int) -> FloatArray:
    """Computes the mean square displacement of a set of coordinates
    using the MSD algorithm described in Kneller et al., Com. Phys. Com., 1995.

    Parameters
    ----------
    coords : FloatArray
        Atom coordinate array with shape (N_FRAMES, N_ATOMS, 3)
    n_configs : int
        Size of the window used to correlated positions.

    Returns
    -------
    FloatArray
        An array of the MSD.
    """
    n_frames = coords.shape[0]
    n_atoms = coords.shape[1]
    r2 = coords * coords
    window = np.ones((n_configs, n_atoms, 3))
    # correlate the coordinates
    rtr0 = scipy_correlate_2D(coords, coords, n_configs, n_frames, sum_axis=2)
    # correlate the squares
    r2t = scipy_correlate_2D(r2, window, n_configs, n_frames, sum_axis=2)
    return r2t[0, :] + r2t - 2 * rtr0


def mean_square_fluctuation(
    coords: FloatArray, root: bool = False, sum_axis: int = 1
) -> float:
    """Computes the mean-square fluctuation, or the root-mean-square fluctuation if root is set to True. The following
    equation is used:
    .. math:: MSF = \\frac{\\sum\\limits_{i=0} ^{n} \\sum\\limits_{x=1} ^{3}(coords_{i,x} - \\frac{\\sum\\limits_{j=0} ^{n}coords_{j,x}}{n})^2}{n}
    where n is the number of particles in the system and coords are is the array of coordinates.

    Parameters
    ----------
    coords : FloatArray
        the coordinates whose MSF is to be calculated
    root : bool
        boolean value determining whether the result should be a square root or not

    Returns
    -------
    float
        the mean-square fluctuation

    """
    msf = np.average(
        np.sum((coords - np.average(coords, axis=0)) ** 2, axis=sum_axis), axis=0
    )

    if root:
        msf = np.sqrt(msf)

    return msf.astype(float)


def radius_of_gyration(
    coords: FloatArray,
    masses: FloatArray | None = None,
    root: bool = False,
) -> float:
    """Computes the radius of gyration for a set of coordinates and their corresponding masses. If no masses are provided,
    all masses are set to 1, in which case the ROG is equivalent to the centre of gravity. The following equation is
    used:
    .. math:: ROG = \\frac{\\sum\\limits_{i=0} ^{n}((\\sum\\limits_{x=1} ^{3} (coords_{i,x} - com_x)^2) * m_i)}{\\sum\\limits_{i=0} ^{n} m_i}
    where n is the number of particles (i.e. the length of the arrays), x is the axis (x, y, or z), coords is the
    provided coordinate array, com are the coordinates of the centre of mass as calculated by
    :func: `MDANSE.Mathematics.Geometry.center_of_mass`, and m is the provided array of masses.

    Parameters
    ----------
    coords : (n,3) numpy array
        the set of n coordinates.
    masses : (n,) numpy array
        the n input masses. If None the center of gravity is computed.
    root : bool
        if True, return the square root of the radius of gyration.

    Returns
    -------
    float
        the radius of gyration

    """

    if masses is None:
        masses = np.ones((coords.shape[0]), dtype=np.float64)

    com = center_of_mass(coords, masses)

    rog = np.sum(np.sum((coords - com) ** 2, axis=1) * masses) / np.sum(masses)

    if root:
        rog = np.sqrt(rog)

    return rog
