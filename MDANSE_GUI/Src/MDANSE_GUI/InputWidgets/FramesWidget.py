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

from collections.abc import Iterable

from qtpy.QtGui import QIntValidator
from qtpy.QtWidgets import QLabel, QLineEdit

from MDANSE.Framework.Configurators import HDFTrajectoryConfigurator
from MDANSE.MLogging import LOG
from MDANSE_GUI.InputWidgets.WidgetBase import WidgetBase


class FramesWidget(WidgetBase):
    def __init__(
        self,
        *args,
        trajectory_configurator: HDFTrajectoryConfigurator | None = None,
        **kwargs,
    ):
        super().__init__(*args, layout_type="QGridLayout", **kwargs)

        if trajectory_configurator is not None:
            try:
                self._last_frame = trajectory_configurator["length"]
            except Exception:
                self._last_frame = -1
        else:
            self._last_frame = -1

        self.build_fields()
        self.default_labels()
        for field in self._fields:
            field.setToolTip(self._tooltip)
        self.update_labels()
        self.updateValue()

    def build_fields(self):
        labels = [
            QLabel("First frame", self._base),
            QLabel("Last frame", self._base),
            QLabel("in steps of", self._base),
        ]
        fields = [
            QLineEdit("0", self._base),
            QLineEdit(str(self._last_frame), self._base),
            QLineEdit("1", self._base),
        ]
        placeholders = ["0", str(self._last_frame), "1"]
        validators = [QIntValidator(parent_field) for parent_field in fields]
        for field_num in range(3):
            self._layout.addWidget(labels[field_num], 0, 2 * field_num)
            self._layout.addWidget(fields[field_num], 0, 2 * field_num + 1)
            fields[field_num].setValidator(validators[field_num])
            fields[field_num].textChanged.connect(self.updateValue)
            fields[field_num].setPlaceholderText(placeholders[field_num])
        self._fields = fields
        self._validators = validators
        self._default_values = placeholders

    def default_labels(self):
        """Each Widget should have a default tooltip and label,
        which will be set in this method, unless specific
        values are provided in the settings of the job that
        is being configured."""
        if self._label_text == "":
            self._label_text = "FramesWidget"
        if self._tooltip == "":
            self._tooltip = (
                "Trajectory frames to be used, given as (First, Last, StepSize)"
            )

    def value_from_configurator(self):
        if self._last_frame > 0:
            for val in self._validators:
                val.setBottom(-abs(self._last_frame))
                val.setTop(abs(self._last_frame))
        elif self._configurator.check_dependencies():
            minval, maxval = self._configurator.mini, self._configurator.maxi
            LOG.info(f"Configurator min/max: {minval}, {maxval}")
            for val in self._validators:
                val.setBottom(-abs(maxval))
                val.setTop(abs(maxval))

    def get_widget_value(self):
        result = []
        for n, field in enumerate(self._fields):
            strval = field.text()
            try:
                val = int(strval)
            except Exception:
                val = int(self._default_values[n])
            result.append(val)
        return result

    def set_value_manually(self, new_input: Iterable[int]):
        for val, field in zip(new_input, self._fields, strict=False):
            field.setText(str(val))
