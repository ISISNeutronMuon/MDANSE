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
from qtpy.QtCore import Qt, Slot
from qtpy.QtWidgets import QButtonGroup, QCheckBox, QComboBox, QLabel, QPushButton

from MDANSE_GUI.InputWidgets.MoleculePreviewWidget import MoleculePreviewWidget
from MDANSE_GUI.InputWidgets.WidgetBase import WidgetBase


class MoleculesAndAxisFrameWidget(WidgetBase):
    """Widget for selecting a molecular axis frame for each molecule."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, layout_type="QGridLayout", **kwargs)

        traj_config = kwargs.get("trajectory_configurator")
        trajectory = traj_config["instance"]
        unique_molecules = trajectory.chemical_system.unique_molecules()
        traj_bond_list = trajectory.chemical_system._bonds
        self.atom_database = trajectory

        self.default_labels()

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

        self._layout.addWidget(QLabel("Molecule name"), 0, 0)
        self._layout.addWidget(
            QLabel("Anchor 0", alignment=Qt.AlignmentFlag.AlignCenter), 0, 1
        )
        self._layout.addWidget(
            QLabel("Anchor 1", alignment=Qt.AlignmentFlag.AlignCenter), 0, 2
        )
        self._layout.addWidget(
            QLabel("Anchor 2", alignment=Qt.AlignmentFlag.AlignCenter), 0, 3
        )
        self._layout.addWidget(
            QLabel("Align to MOI", alignment=Qt.AlignmentFlag.AlignCenter), 0, 4
        )
        self._layout.addWidget(
            QLabel("Select molecule", alignment=Qt.AlignmentFlag.AlignCenter), 0, 5
        )

        self.button_group = QButtonGroup(self._base)
        self._fields = []
        for i, mol_name in enumerate(unique_molecules):
            self._layout.addWidget(QLabel(mol_name), i + 1, 0)
            index_elements = ["COM"] + [
                str(x) for x in range(len(self.mol_dict[mol_name]["atom_indices"]))
            ]

            box_0 = QComboBox(self._base)
            box_0.setEditable(False)
            box_0.addItems(index_elements)
            box_0.setCurrentText("COM")
            box_0.setToolTip(self._anchor_tooltip)
            box_0.currentTextChanged.connect(self.updateValue)
            self._layout.addWidget(box_0, i + 1, 1)

            box_1 = QComboBox(self._base)
            box_1.setEditable(False)
            box_1.addItems(index_elements)
            box_1.setCurrentText("0")
            box_1.setToolTip(self._anchor_tooltip)
            box_1.currentTextChanged.connect(self.updateValue)
            self._layout.addWidget(box_1, i + 1, 2)

            box_2 = QComboBox(self._base)
            box_2.setEditable(False)
            box_2.addItems(index_elements)
            box_2.setCurrentText("1")
            box_2.setToolTip(self._anchor_tooltip)
            box_2.currentTextChanged.connect(self.updateValue)
            self._layout.addWidget(box_2, i + 1, 3)

            check_0 = QCheckBox(self._base)
            check_0.setChecked(True)
            check_0.setToolTip(self._moi_tooltip)
            check_0.stateChanged.connect(self.updateValue)
            self._layout.addWidget(
                check_0, i + 1, 4, alignment=Qt.AlignmentFlag.AlignCenter
            )

            check_1 = QCheckBox(self._base)
            check_1.setChecked(True)
            check_1.setToolTip(self._selection_tooltip)
            check_1.stateChanged.connect(self.updateValue)
            self._layout.addWidget(
                check_1, i + 1, 5, alignment=Qt.AlignmentFlag.AlignCenter
            )

            button = QPushButton(self._base)
            self.button_group.addButton(button, id=i)
            button.setText("Preview molecule")
            self._layout.addWidget(button, i + 1, 6)

            self._fields.append([mol_name, box_0, box_1, box_2, check_0, check_1])

        self.button_group.idClicked.connect(self.button_clicked)
        self.updateValue()
        self.window = None
        self.selected_name = None
        self.selected_mol = None

    def default_labels(self):
        """Each Widget should have a default tooltip and label,
        which will be set in this method, unless specific
        values are provided in the settings of the job that
        is being configured."""
        if self._label_text == "":
            self._label_text = "MoleculesAndAxisFrameWidget"
        self._anchor_tooltip = (
            "Sets one of the positions the axis frame "
            "for each molecule will be generated from."
        )
        self._moi_tooltip = (
            "After molecular axis frame is generated, "
            "rotate it so its is aligned with the MOI axes. "
            "The first and last axis will be aligned to the "
            "MOI axes with the largest and smallest MOI."
        )
        self._selection_tooltip = "Run calculation with this molecule."

    @Slot(int)
    def button_clicked(self, button_id: int):
        """Open a window that shows a preview of molecule."""
        selected_name = self._fields[button_id][0]
        molecule_changed = self.selected_name != selected_name

        if self.window is None:
            self.selected_name = selected_name
            self.selected_mol = self.mol_dict[self.selected_name]
            self.window = MoleculePreviewWidget(
                self._base,
                self.selected_mol,
                self.selected_name,
                self.atom_database,
            )

        if molecule_changed:
            self.selected_name = selected_name
            self.selected_mol = self.mol_dict[selected_name]
            self.window.set_molecule(self.selected_mol, selected_name)

        if not molecule_changed and self.window.isVisible():
            self.window.close()
        elif molecule_changed and self.window.isVisible():
            self.window.raise_()
        else:
            self.window.show()

    def configure_using_default(self):
        """Do nothing in the case of this widget."""

    def get_widget_value(self):
        results = []
        for field in self._fields:
            mol_name, box_0, box_1, box_2, check_0, check_1 = field
            if check_1.isChecked():
                results.append(
                    (
                        mol_name,
                        box_0.currentText(),
                        box_1.currentText(),
                        box_2.currentText(),
                        check_0.isChecked(),
                    )
                )
        return results
