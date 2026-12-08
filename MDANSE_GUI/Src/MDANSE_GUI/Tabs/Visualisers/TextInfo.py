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

from qtpy.QtCore import Signal, Slot
from qtpy.QtGui import QFont, QTextBlockFormat, QTextCharFormat, QTextCursor
from qtpy.QtWidgets import QTextBrowser


class TextInfo(QTextBrowser):
    error = Signal(str)
    default_header = ""
    default_footer = (
        'Look up our <a href="https://mdanse.readthedocs.io/">Read The Docs</a> page.'
    )

    def __init__(
        self,
        *args,
        header: str | None = None,
        footer: str | None = None,
        font: str | None = None,
        **kwargs,
    ):
        self._header = header if header is not None else self.default_header
        self._footer = footer if footer is not None else self.default_footer
        self._font = font
        super().__init__(*args, **kwargs)
        if self._font is not None:
            self.setFont(QFont(self._font))
        self.setOpenExternalLinks(True)
        self.setHtml(self.filter(""))

    @Slot(object)
    def update_panel(self, incoming: object):
        filtered = self.filter(incoming)
        self.setHtml(filtered)

    @Slot(str)
    def append_text(self, new_text: str):
        document = self.document()
        cursor = QTextCursor(document)
        cursor.movePosition(QTextCursor.End)
        if not document.isEmpty():
            cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        else:
            cursor.setCharFormat(QTextCharFormat())
        cursor.insertHtml(new_text)

    def filter(self, some_text: str, line_break="<br />"):
        new_text = ""
        if self._header:
            new_text += self._header + line_break
        if some_text is not None:
            new_text += line_break.join([x.strip() for x in some_text.split("\n")])
        if self._footer:
            new_text += line_break + self._footer
        return new_text
