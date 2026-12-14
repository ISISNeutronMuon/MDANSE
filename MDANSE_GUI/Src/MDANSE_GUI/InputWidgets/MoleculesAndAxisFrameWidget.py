#    This file is part of MDANSE_GUI.
#
#    MDANSE_GUI is free software: you can redistribute it and/or modify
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
from qtpy.QtCore import Qt
from qtpy.QtWidgets import QComboBox, QLabel

from MDANSE_GUI.InputWidgets.WidgetBase import WidgetBase
from MDANSE_GUI.InputWidgets.MoleculePreviewWidget import MoleculePreviewWidget



class MoleculesAndAxisFrameWidget(WidgetBase):
    """Widget for selecting a molecular axis frame for each molecule."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, layout_type="QGridLayout", **kwargs)
        default_option = self._configurator.default

        traj_config = kwargs.get("trajectory_configurator")
        trajectory = traj_config["instance"]
        unique_molecules = trajectory.chemical_system.unique_molecules()
        traj_bond_list = trajectory.chemical_system._bonds

        self.mol_dict = {}
        for mol_name in unique_molecules:
            no_of_molecules = len(trajectory.chemical_system.clusters[mol_name])
            atom_indices = trajectory.chemical_system.clusters[mol_name][0]
            atom_symbols = [
                trajectory.chemical_system.atom_list[index] for index in atom_indices
            ]
            unique_atoms, atom_counts = np.unique(atom_symbols, return_counts=True)
            atom_counts = {
                unique_atoms[n]: atom_counts[n] for n in range(len(unique_atoms))
            }
            bonds = [
                (bond[0], bond[1])
                for bond in traj_bond_list
                if bond[0] in atom_indices and bond[1] in atom_indices
            ]
            self.mol_dict[mol_name] = {
                "no_of_molecules": no_of_molecules,
                "atom_number": atom_counts,
                "atom_indices": atom_indices,
                "atom_symbols": atom_symbols,
                "bond_list": bonds,
            }

        for i, mol_name in enumerate(unique_molecules):
            self._layout.addWidget(QLabel(mol_name), i, 0)
            index_elements = ["COM"]
            index_elements.extend(str(x) for x in range(len(self.mol_dict[mol_name]["atom_indices"])))

            label = QLabel("Anchor 0:")
            label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._layout.addWidget(label, i, 1)
            box_0 = QComboBox(self._base)
            box_0.setEditable(False)
            box_0.addItems(index_elements)
            box_0.setCurrentText("COM")
            self._layout.addWidget(box_0, i, 2)

            label = QLabel("Anchor 1:")
            label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._layout.addWidget(label, i, 3)
            box_1 = QComboBox(self._base)
            box_1.setEditable(False)
            box_1.addItems(index_elements)
            box_1.setCurrentText("0")
            self._layout.addWidget(box_1, i, 4)

            label = QLabel("Anchor 2:")
            label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._layout.addWidget(label, i, 5)
            box_2 = QComboBox(self._base)
            box_2.setEditable(False)
            box_2.addItems(index_elements)
            box_2.setCurrentText("1")
            self._layout.addWidget(box_2, i, 6)


    def default_labels(self):
        """Each Widget should have a default tooltip and label,
        which will be set in this method, unless specific
        values are provided in the settings of the job that
        is being configured."""
        if self._label_text == "":
            self._label_text = "MoleculesAndAxisFrameWidget"
        if self._tooltip == "":
            self._tooltip = "Sets the axis frame for each molecule."
        self._field.setToolTip(self._tooltip)

    def configure_using_default(self):
        """Do nothing in the case of this widget."""

    def get_widget_value(self):
        return None