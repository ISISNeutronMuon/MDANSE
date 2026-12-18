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

from MDANSE.Framework.Configurators.IConfigurator import IConfigurator

from .BooleanConfigurator import BOOL_MAPPING


@IConfigurator.register("AxisFrameSelectionConfigurator")
class AxisFrameSelectionConfigurator(IConfigurator):
    """Defines a local axis frame in a molecule."""

    _default = None
    label = "Axis frame in a molecule"
    tooltip = "Anchors which will define the molecule axis frame."

    def configure(self, values: tuple | None):  # noqa: PLR0911
        """Set the anchors used to generate the molecular axis frame.

        Parameters
        ----------
        values : tuple
            A list of tuples of anchors where the first element can be
            the string COM or an atom index and the other two are
            atom indexes.

        """
        if not self.update_needed(values):
            return

        self._original_input = values
        trajectory_configurator = self.configurable[self.dependencies["trajectory"]]
        chemical_system = trajectory_configurator["instance"].chemical_system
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
            for molecule in molecules:
                self[molecule] = ("COM", 0, 1, True)
            self.error_status = "OK"
            return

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
                    if i == 0 and idx != "COM":
                        self.error_status = "The first anchor should be convertible to a number or the string 'COM'."
                        return
                    elif i != 0:
                        self.error_status = (
                            f"Atom index {i} unable to be converted to an integer."
                        )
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

            self["molecules"][molecule] = vals

        self.error_status = "OK"
