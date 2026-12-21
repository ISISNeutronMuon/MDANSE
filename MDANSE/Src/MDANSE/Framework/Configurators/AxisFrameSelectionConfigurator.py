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

import numpy as np

from MDANSE.Framework.Configurators.IConfigurator import IConfigurator
from MDANSE.Mathematics.Geometry import center_of_mass, points_collinear
from MDANSE.MolecularDynamics.Trajectory import Trajectory

from .BooleanConfigurator import BOOL_MAPPING

# Tolerances, in nm, on the RMS distance of points from the straight
# line which fits them best, below which the points are collinear.
# LINEAR_TOLERANCE is larger than the bending of linear molecules by
# thermal vibrations (typically below 0.007 nm for CO2) and smaller
# than the off-axis spread of non-linear molecules (e.g. 0.03 nm for
# water and 0.1 nm for long chain alkanes).
LINEAR_TOLERANCE = 0.01
# ANCHOR_TOLERANCE is larger than the numerical noise in the positions
# of collinear anchors and smaller than the off-axis spread of anchors
# which form a narrow but usable triangle (e.g. about 0.001 nm for the
# COM, C and O atoms of methanol).
ANCHOR_TOLERANCE = 1e-4


@IConfigurator.register("AxisFrameSelectionConfigurator")
class AxisFrameSelectionConfigurator(IConfigurator):
    """Defines a local axis frame in a molecule."""

    _default = None
    label = "Axis frame in a molecule"
    tooltip = "Anchors which will define the molecule axis frame."

    def configure(self, values: tuple | None):  # noqa: PLR0911
        """Set the anchors used to generate the molecular axis frame.

        The input is rejected if a selected molecule is linear or if
        its anchors are collinear, since the anchors would then not
        define a plane and the axis frame would be undefined.

        Parameters
        ----------
        values : tuple
            A list of tuples, one for each selected molecule, of the
            molecule name, three anchors and a flag stating whether
            the axis frame is aligned with the principal axes of
            inertia. An anchor can be the string COM or an atom index.
            If None, all the molecules are selected with the COM and
            atoms 0 and 1 as anchors and the alignment enabled.

        """
        if not self.update_needed(values):
            return

        self._original_input = values
        trajectory_configurator = self.configurable[self.dependencies["trajectory"]]
        trajectory = trajectory_configurator["instance"]
        chemical_system = trajectory.chemical_system
        if not trajectory_configurator.valid:
            self.error_status = "Input file not selected."
            return

        molecules = chemical_system.unique_molecules()
        if not len(molecules):
            self.error_status = (
                "The trajectory does not contain molecule definitions."
                " You can find molecules using TrajectoryEditor."
            )
            return

        self["molecules"] = {}

        if values is None:
            # default is to set the molecular axis to have axis frame
            # defined using the COM and atoms 0 and 1 as anchors
            values = [(molecule, "COM", 0, 1, True) for molecule in molecules]

        if not isinstance(values, list | tuple):
            self.error_status = "Invalid input type."
            return

        if len(values) == 0:
            self.error_status = "No molecules selected."
            return

        for value in values:
            if len(value) != 5:
                self.error_status = (
                    "Unexpected number of elements. Requires three atom indexes "
                    "or the COM and two indexes to define molecular axis frame. "
                    "A true or false flag required to state whether axis will be"
                    "aligned to MOI axes."
                )
                return

            molecule = value[0]
            n_atms = len(chemical_system.clusters[molecule][0])

            vals = []
            for i, idx in enumerate(value[1:4]):
                try:
                    j = int(idx)
                    if j < 0 or j >= n_atms:
                        self.error_status = f"Atom index {i} is out of range. Molecule {molecule} has {n_atms} atoms."
                        return
                except ValueError:
                    if idx != "COM":
                        self.error_status = "The anchor should be convertible to a number or the string 'COM'."
                        return
                    j = "COM"
                vals.append(j)

            if len(set(vals)) != 3:
                self.error_status = f"Anchors for molecule {molecule} are not unique."
                return

            flag = value[4].lower() if isinstance(value[4], str) else value[4]
            if flag not in BOOL_MAPPING:
                self.error_status = (
                    "MOI alignment flag not recognised as a true/false value."
                )
                return
            else:
                vals.append(BOOL_MAPPING[flag])

            error = self.check_geometry(trajectory, molecule, vals[:3])
            if error is not None:
                self.error_status = error
                return

            self["molecules"][molecule] = vals

        self.error_status = "OK"

    @staticmethod
    def check_geometry(
        trajectory: Trajectory, molecule: str, anchors: list[int | str]
    ) -> str | None:
        """Check that the anchors of a molecule define an axis frame.

        Parameters
        ----------
        trajectory : Trajectory
            The trajectory containing the molecule.
        molecule : str
            The name of the molecule.
        anchors : list[int | str]
            The three anchors, each of which is an atom index within
            the molecule or the string COM.

        Returns
        -------
        str | None
            The reason why the anchors do not define an axis frame,
            or None if they do.

        """
        chemical_system = trajectory.chemical_system
        indices = chemical_system.clusters[molecule][0]
        coords = trajectory.read_atomic_trajectory_many(
            indices, first=0, last=1, fractional_coordinates=True
        )
        if trajectory.unit_cell(0) is not None:
            # read_atomic_trajectory_many only removes the jumps of each
            # atom in time, so a molecule that is split across the
            # periodic boundary in the first frame would stay split in
            # every frame. Make the molecule whole in the first frame
            # and shift all frames of each atom by the same lattice vector.
            coords -= np.round(coords[0] - coords[0, 0])
            coords = trajectory.to_absolute_coordinates(coords, 0, 1)
        coords = coords[0]

        if points_collinear(coords, LINEAR_TOLERANCE):
            return (
                f"Molecule {molecule} is linear, so a molecular axis frame "
                "cannot be defined for it. Remove it from the selection."
            )

        masses = [
            trajectory.get_atom_property(
                chemical_system.atom_list[index], "atomic_weight"
            )
            for index in indices
        ]
        com = center_of_mass(coords, masses)
        anchor_coords = [
            com if anchor == "COM" else coords[anchor] for anchor in anchors
        ]
        if points_collinear(anchor_coords, ANCHOR_TOLERANCE):
            return (
                f"Anchors for molecule {molecule} are collinear, so they "
                "cannot define a molecular axis frame. Select different anchors."
            )
        return None
