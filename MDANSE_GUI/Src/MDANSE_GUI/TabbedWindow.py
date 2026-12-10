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

import json
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

from qtpy.QtCore import (
    QEvent,
    QMessageLogger,
    QSettings,
    QSize,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from qtpy.QtGui import QCloseEvent, QDesktopServices, QIcon
from qtpy.QtWidgets import (
    QAction,
    QApplication,
    QCheckBox,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QSystemTrayIcon,
    QToolBar,
)

from MDANSE.Core.Platform import version_summary
from MDANSE.Core.Settings import Setting
from MDANSE.MLogging import LOG
from MDANSE_GUI.ElementsDatabaseEditor import ElementsDatabaseEditor
from MDANSE_GUI.PeriodicTableViewer import PeriodicTableViewer
from MDANSE_GUI.Resources import Resources
from MDANSE_GUI.Session.Session import Session
from MDANSE_GUI.Session.Settings import GUISettings
from MDANSE_GUI.Tabs.ConverterTab import ConverterTab
from MDANSE_GUI.Tabs.InstrumentTab import InstrumentTab
from MDANSE_GUI.Tabs.JobTab import JobTab
from MDANSE_GUI.Tabs.LoggingTab import GuiLogHandler, LoggingTab
from MDANSE_GUI.Tabs.Models.GeneralModel import GeneralModel
from MDANSE_GUI.Tabs.Models.JobHolder import JobHolder
from MDANSE_GUI.Tabs.Models.PlotDataModel import PlotDataModel
from MDANSE_GUI.Tabs.Models.TrajectoryModel import TrajectoryModel
from MDANSE_GUI.Tabs.PlotSelectionTab import PlotSelectionTab
from MDANSE_GUI.Tabs.PlotTab import PlotTab
from MDANSE_GUI.Tabs.RunTab import RunTab
from MDANSE_GUI.Tabs.TrajectoryTab import TrajectoryTab
from MDANSE_GUI.UnitsEditor import UnitsEditor
from MDANSE_GUI.UserSettingsEditor import UserSettingsEditor
from MDANSE_GUI.Widgets.NotificationTabWidget import NotificationTabWidget
from MDANSE_GUI.Widgets.StyleDialog import StyleDatabase, StyleDialog

if TYPE_CHECKING:
    from collections.abc import Callable

MDANSE_CODE_WEBSITE = QUrl("https://github.com/ISISNeutronMuon/MDANSE")
MDANSE_EXAMPLES_WEBSITE = QUrl("https://github.com/ISISNeutronMuon/MDANSE-Examples")
MDANSE_DOCS_WEBSITE = QUrl("https://mdanse.readthedocs.io/en/latest/")

MDANSE_GUI_SHUTDOWN_WARNING = (
    "The GUI is now hidden, but will keep running in the background."
    " Use the MDANSE GUI system tray icon to show the main window again,"
    " or to close the GUI completely.\n"
    "If this is not your preferred behaviour, you can disable the system"
    " tray icon in the GUI settings in the 'startup' group."
)


class RecentFileAction(QAction):
    """A subclass of QAction made for loading recently used files.

    It stores a file name and a reference to a class method to be called
    when the action is clicked. The main reason for using a subclass of
    QAction is to avoid using a lambda function which references a method
    of a class instance, as this used to be known to cause problems with
    object reference count and garbage collection."""

    def __init__(
        self,
        *args,
        file_path: str | None = None,
        external_function: Callable | None = None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.file_path = file_path
        self.external_function = external_function
        self.triggered.connect(self.on_triggered)
        if not Path(file_path).exists():
            self.setEnabled(False)

    @Slot()
    def on_triggered(self):
        """Executes a function on an argument, both given as input in the constructor.

        Here it is meant run a method of one of the data models which will load
        a file with a specific name into the model."""
        self.external_function(str(self.file_path))


class MDANSEMainWindow(QMainWindow):
    """The main window of the MDANSE GUI."""

    warn_about_systray = Setting(
        True,
        group="notifications",
        comment="Show a message when closing the main window if the GUI is still running in the background.",
    )
    notify_via_systray = Setting(
        True,
        group="notifications",
        comment="Pop up a system tray notification every time when closing the main window.",
    )

    # write signal to send a single path to trajectory tab to load recent files
    signal_recent_trajectory_file = Signal(str)
    signal_recent_plot_selection_file = Signal(str)

    def __init__(
        self,
        *args,
        parent=None,
        title="MDANSE",
        mdanse_settings: GUISettings | None = None,
        qt_settings: QSettings | None = None,
        app_instance: QApplication | None = None,
        systray_icon: QIcon | None = None,
        save_settings: bool = False,
        **kwargs,
    ):
        super().__init__(parent, *args, **kwargs)
        self.really_closing = False
        self.system_tray_icon = None
        self.icon_object = systray_icon
        self.will_create_systray_icon = systray_icon is not None
        self.app_instance = None
        self.tabs = NotificationTabWidget(self)
        self.setCentralWidget(self.tabs)
        self._views = defaultdict(list)
        self._actions = []
        self._tabs = {}

        self._settings = mdanse_settings
        self._session = Session(settings=self._settings)

        self._logger = QMessageLogger()
        self._toolbar_buttons: list[
            tuple[QAction, str]
        ] = []  # list of (widget, icon_key:str) pairs
        self._style_database = StyleDatabase(self)
        self.setWindowTitle(title)
        self.resources = Resources()
        self.current_object = None
        self.startSettings(qt_settings)
        self.createCommonModels()
        self.makeBasicLayout()

        self.periodic_table = PeriodicTableViewer(self)
        self.element_editor = ElementsDatabaseEditor(self)
        self.unit_editor = UnitsEditor(self)
        self.style_selector = StyleDialog(self)
        self.style_selector.connectStyleDatabase(self._style_database)
        self.style_selector.new_style.connect(self.setStyleSheet)
        self.style_selector.icon_swap.connect(self.invertToolbar)

        if app_instance is not None:
            self.app_instance = app_instance
            app_instance.aboutToQuit.connect(self._session.save)
            if app_instance.platformName() == "cocoa":
                app_instance.applicationStateChanged.connect(self.show_on_activation)

        self.settings_editor = UserSettingsEditor(self, current_session=self._session)

        self._tabs["Plot Creator"]._visualiser.data_for_plotting.connect(
            self._tabs["Plot Holder"].accept_external_data
        )
        self._tabs["Plot Creator"]._visualiser.create_new_plot.connect(
            self._tabs["Plot Holder"]._visualiser.new_plot
        )
        self._tabs["Plot Creator"]._visualiser.create_new_text.connect(
            self._tabs["Plot Holder"]._visualiser.new_text
        )
        self._tabs["Instruments"]._visualiser.instrument_details_changed.connect(
            self._tabs["Actions"].update_action_after_instrument_change
        )
        self._tabs["Plot Holder"]._visualiser.current_tab_index.connect(
            self._tabs["Plot Creator"]._visualiser.new_target_plot_index
        )
        self._tabs["Plot Holder"]._visualiser.current_tab_name.connect(
            self._tabs["Plot Creator"]._visualiser.new_target_plot_name
        )
        self._tabs["Plot Holder"]._visualiser.current_tab_count.connect(
            self._tabs["Plot Creator"]._visualiser.new_target_plot_count
        )
        self._tabs["Plot Holder"]._visualiser.datasets_in_plot.connect(
            self._tabs["Plot Creator"]._visualiser.new_dataset_count_in_target
        )
        self._tabs["Plot Holder"]._visualiser.plot_widget_type.connect(
            self._tabs["Plot Creator"]._visualiser.new_plot_widget_type
        )
        self._tabs["Plot Holder"].connect_external_view(
            self._tabs["Plot Creator"]._visualiser.preview_table
        )
        # connect signal to the tab
        self.signal_recent_trajectory_file.connect(
            self._tabs["Trajectories"].load_trajectory
        )
        self.signal_recent_plot_selection_file.connect(
            self._tabs["Plot Creator"].load_results
        )

        self.tabs.currentChanged.connect(self.tabs.reset_current_color)
        self.check_dark_mode()

        if self.will_create_systray_icon:
            self.create_systray_icon()

        if self.system_tray_icon is not None:
            self._job_holder.job_finished.connect(self.systray_message_job_finished)

    def block_gui_shutdown(self):
        """Pop up a window to inform a user that MDANSE jobs are still running.

        This is run instead of shutting down the GUI.
        """
        QMessageBox.warning(
            self,
            "Some tasks haven't finished",
            "There are unfinished tasks present in the 'Running jobs' tab, "
            "or trajectories are still being loaded in the 'Trajectories tab. "
            "You will not be able to close MDANSE until they have finished, "
            "or have been terminated by you manually (using the context menu).",
        )

    def create_systray_icon(self):
        """Create a QSystemTrayIcon and redefine the window close mechanism.

        The system tray icon will produce notifications when jobs finish,
        and will only allow the software to exit if the main window is
        closed and no MDANSE jobs are running.
        """
        self.system_tray_icon = QSystemTrayIcon(self.icon_object)
        self.tray_menu = QMenu()
        for label, func_slot in [
            ("Show GUI window", self.show_window_right_size),
            (None, None),
            ("Quit", self.close_from_systray),
        ]:
            if label is None and func_slot is None:
                self.tray_menu.addSeparator()
            else:
                self.tray_menu.addAction(label, func_slot)
        self.system_tray_icon.setContextMenu(self.tray_menu)
        self.system_tray_icon.setVisible(True)
        self.system_tray_icon.activated.connect(self.double_click_system_tray_icon)

    @Slot(QSystemTrayIcon.ActivationReason)
    def double_click_system_tray_icon(self, reason: QSystemTrayIcon.ActivationReason):
        """Show the main window when the system tray icon is double-clicked."""
        if reason != QSystemTrayIcon.ActivationReason.DoubleClick:
            return
        self.show_window_right_size()

    def show_window_right_size(self):
        """Restore, activate and raise the main window.

        If possible, use the saved geometry information to set the window back
        to its shape before it was closed or minimised."""
        if not self.isVisible() or self.isMinimized():
            self.showNormal()
            self.restore_window_geometry()
        self.activateWindow()
        self.raise_()

    @Slot(object)
    def systray_message_job_finished(self, job_details: tuple[str, str]):
        name, status = job_details
        self.system_tray_icon.showMessage("MDANSE run finshed", f"{name} {status}")

    def check_dark_mode(self):
        colour_scheme = QApplication.styleHints().colorScheme()
        self.invertToolbar(dark=colour_scheme == Qt.ColorScheme.Dark)

    def changeEvent(self, a0: QEvent | None = None) -> None:
        assert a0 is not None

        if a0.type() == a0.PaletteChange:
            self.check_dark_mode()
        super().changeEvent(a0)

    @Slot()
    def close_from_systray(self):
        """Close the software if no background tasks are running.

        If any converter, analysis, or trajectory loader thread are still
        running, this method will pop up a warning message and will not
        close the software.
        """
        if self.can_be_closed:
            self.really_closing = True
            self.close()
            self.app_instance.quit()  # This should be ignored if a window is still open
        else:
            self.block_gui_shutdown()
        self.really_closing = False

    @Slot()
    def close_only_if_finished(self):
        """Close the software if no background tasks are running.

        If any converter, analysis, or trajectory loader thread are still
        running, this method will pop up a warning message and will not
        close the software.
        """
        if self.can_be_closed:
            self.close()
            self.app_instance.quit()  # This should be ignored if a window is still open
        else:
            self.block_gui_shutdown()

    def closeEvent(self, event: QCloseEvent):
        if self.will_create_systray_icon:
            self.close_event_for_system_tray_icon(event)
        elif self.can_be_closed:  # If no jobs are running, the GUI will exit.
            return super().closeEvent(event)
        else:  # If jobs are still running, we prevent the shutdown and inform the user.
            event.ignore()
            self.block_gui_shutdown()

    def close_event_for_system_tray_icon(self, event: QCloseEvent):
        """Handle a QCloseEvent if the GUI is using a system tray icon.

        This method makes sure that the main window is not destroyed when
        the user closes it with the top bar button. As long as the
        system tray icon exists, the close button can only hide the main
        window, and the GUI can be stopped only using the context menu
        of the system tray icon.

        Parameters
        ----------
        event : QCloseEvent
            Event triggered by the main window's close button.
        """
        if (
            self.system_tray_icon is None
        ):  # if for any reason the QSystemTrayIcon was not created.
            self.close_only_if_finished()
            return
        if self.system_tray_icon.isVisible():
            if not self.really_closing:
                event.ignore()
                if self.isFullScreen():
                    self.setWindowState(Qt.WindowState.WindowMinimized)
                else:
                    self.hide()
                    self.show_systray_warning()
            else:
                super().closeEvent(event)
        if not event.spontaneous() or not self.isVisible():
            return

    @property
    def can_be_closed(self) -> bool:
        """Return True if no background tasks are still running, False otherwise."""
        return not (
            self._job_holder.jobs_still_running
            or self._trajectory_model.running_loaders
        )

    def show_systray_warning(self):
        """Show a message box telling the user that the GUI is still running in the background."""
        LOG.info(
            "MDANSE GUI is still running in the background."
            " Use the system tray icon to bring the main window back, or to exit."
        )
        if self.notify_via_systray:
            self.system_tray_icon.showMessage(
                "MDANSE_GUI is still running",
                "Use the system tray icon to show the main window or exit.",
                self.app_instance.windowIcon()
                if self.app_instance is not None
                else None,
            )
        if self.warn_about_systray:
            _popup = QMessageBox(
                QMessageBox.Icon.Information,
                "The GUI is still running",
                MDANSE_GUI_SHUTDOWN_WARNING,
                parent=self,
            )
            show_again_checkbox = QCheckBox("Show this warning again", self)
            show_again_checkbox.setChecked(self.warn_about_systray)
            show_again_checkbox.checkStateChanged.connect(self.set_systray_warning_flag)
            _popup.setCheckBox(show_again_checkbox)
            _popup.show()

    @Slot(Qt.CheckState)
    def set_systray_warning_flag(self, show_again: Qt.CheckState):
        self.warn_about_systray = show_again == Qt.CheckState.Checked

    @Slot(Qt.ApplicationState)
    def show_on_activation(self, new_state: Qt.ApplicationState):
        if new_state == Qt.ApplicationState.ApplicationActive:
            self.show_window_right_size()

    def createCommonModels(self):
        self._trajectory_model = TrajectoryModel()
        self._instrument_model = GeneralModel()
        self._job_holder = JobHolder()
        self._gui_log_handler = GuiLogHandler()

    def makeBasicLayout(self):
        self.createConverterViewer()
        self.createTrajectoryViewer()
        self.createActionsViewer()
        self.createJobsViewer()
        self.createPlotSelection()
        self.createPlotHolder()
        self.createInstrumentSelector()
        self.createLogViewer()
        self.setupMenubar()
        self.setupToolbar()

    def startSettings(self, init_settings: QSettings | None):
        self.window_settings = init_settings
        self.restore_window_geometry()
        self.settings_timer = QTimer()
        self.settings_timer.timeout.connect(self.saveSettings)
        self.settings_timer.setInterval(2000)
        self.settings_timer.start()
        self.destroyed.connect(self.settings_timer.stop)

    def restore_window_geometry(self):
        """Set the main window geometry based on the parameters stored in QSettings."""
        if self.window_settings is None:
            return

        self.window_settings.beginGroup("MainWindow")
        geo = self.window_settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        state = self.window_settings.value("state")
        if state:
            self.restoreState(state)
        self.window_settings.endGroup()

    def setupMenubar(self):
        menubar = QMenuBar()
        menubar.setNativeMenuBar(False)  # this works around PyQt problems on MacOS
        menubar.setObjectName("main menubar")
        menubar.setVisible(True)
        file_group = menubar.addMenu("File")
        settings_group = menubar.addMenu("Settings")
        help_group = menubar.addMenu("Help")

        self.recent_trajectory_file_menu = QMenu(
            "Open Recent Trajectories File", parent=menubar
        )
        self.recent_trajectory_file_menu.aboutToShow.connect(
            self.populate_recent_trajectory_menu
        )

        file_group.addMenu(self.recent_trajectory_file_menu)
        self.recent_plot_selection_file_menu = QMenu(
            "Open Recent Results File", parent=menubar
        )
        self.recent_plot_selection_file_menu.aboutToShow.connect(
            self.populate_recent_plot_selection_menu
        )
        file_group.addMenu(self.recent_plot_selection_file_menu)
        file_group.addSeparator()
        if self.will_create_systray_icon:
            self.exitAct = QAction("Hide Window", parent=menubar)
            self.exitAct.triggered.connect(self.hide)
        else:
            self.exitAct = QAction("Exit", parent=menubar)
            self.exitAct.triggered.connect(self.close_only_if_finished)
        file_group.addAction(self.exitAct)

        self.settingsAct = QAction("User Settings", parent=menubar)
        self.settingsAct.triggered.connect(self.launchSettingsEditor)
        settings_group.addAction(self.settingsAct)

        self.aboutAct = QAction("Version information", parent=menubar)
        self.aboutAct.triggered.connect(self.version_information)
        self.aboutQtAct = QAction("About Qt", parent=menubar)
        self.aboutQtAct.triggered.connect(QApplication.aboutQt)
        self.website_actions = []
        for label, function in {
            "source code": self.show_website_code,
            "examples": self.show_website_examples,
            "documentation": self.show_website_docs,
        }.items():
            temp_action = QAction(f"Open MDANSE {label} website", parent=menubar)
            temp_action.triggered.connect(function)
            self.website_actions.append(temp_action)

        help_group.addActions(self.website_actions)
        help_group.addSeparator()
        help_group.addAction(self.aboutAct)
        help_group.addAction(self.aboutQtAct)
        self.setMenuBar(menubar)

    def populate_recent_menu(
        self,
        menu: QMenu,
        recent_filepath: Path,
        open_recent_file_function: Callable,
        placeholder_string: str,
    ):
        """Generic helper for populating 'recent files' menus.

        Parameters
        ----------
        menu : QMenu
            The QMenu to which file loading actions will be added.
        recent_filepath : Path
            Path to the JSON file that stores recent items.
        open_recent_file_function : Callable
            Function to call when an item is clicked.
        placeholder_string : str
            Text to show on an inactive entry if the file list was empty.

        """
        menu.clear()
        filepath = Path(recent_filepath)

        if not filepath.is_file():
            return

        with filepath.open(encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            raise ValueError(f"{filepath} JSON is not a list")

        if len(data) > 1 and placeholder_string in data:
            data.remove(placeholder_string)

        for file in data[::-1]:
            action = RecentFileAction(
                file,
                menu,
                file_path=file,
                external_function=open_recent_file_function,
            )
            menu.addAction(action)

    @Slot()
    def populate_recent_trajectory_menu(self):
        """Populate the recent trajectory files menu in the File menu."""
        self.populate_recent_menu(
            self.recent_trajectory_file_menu,
            self._trajectory_model.recent_files_path,
            self.open_recent_trajectory_file,
            placeholder_string=self._trajectory_model.PLACEHOLDER_STRING,
        )

    @Slot()
    def open_recent_trajectory_file(self, file: str):
        """Emit signal to the trajectory tab to load the file with the file path as the argument."""
        self.signal_recent_trajectory_file.emit(file)

    @Slot()
    def populate_recent_plot_selection_menu(self):
        """Populate the recent plot selection files menu in the File menu."""
        plot_data_model: PlotDataModel = self._tabs["Plot Creator"]._model
        self.populate_recent_menu(
            self.recent_plot_selection_file_menu,
            plot_data_model.recent_files_path,
            self.open_recent_plot_selection_file,
            placeholder_string=plot_data_model.PLACEHOLDER_STRING,
        )

    @Slot()
    def open_recent_plot_selection_file(self, file: str):
        """Emit signal to the plot selection tab to load the file with the file path as the argument."""
        self.signal_recent_plot_selection_file.emit(file)

    def version_information(self):
        _popup = QMessageBox.about(self, "Version Summary", version_summary())

    def show_website_code(self):
        QDesktopServices.openUrl(MDANSE_CODE_WEBSITE)

    def show_website_examples(self):
        QDesktopServices.openUrl(MDANSE_EXAMPLES_WEBSITE)

    def show_website_docs(self):
        QDesktopServices.openUrl(MDANSE_DOCS_WEBSITE)

    def setupToolbar(self):
        self._toolBar = QToolBar("Main MDANSE toolbar", self)
        # self._toolBar.setMovable(True)
        self._toolBar.setObjectName("main toolbar")
        self._toolBar.setIconSize(QSize(32, 32))
        self._toolBar.setMovable(False)
        self._toolBar.setMinimumHeight(24)
        self._toolBar.setMaximumHeight(80)

        actions = {
            "periodic_table": (self.launchPeriodicTable, "Periodic Table of Elements"),
            "element": (self.launchElementsEditor, "Atom property editor"),
            "units": (self.launchUnitsEditor, "Physical units definitions"),
            "user_definitions": (self.launchStyleSelector, "Customise GUI style"),
        }

        for key, (func, tooltip) in actions.items():
            icon = self.resources._icons[key]
            action = QAction(icon, str(key), self._toolBar)
            action.triggered.connect(func)
            action.setToolTip(tooltip)
            self._actions.append(action)
            self._toolbar_buttons.append((action, key))

        for act in self._actions:
            self._toolBar.addAction(act)

        self.addToolBar(self._toolBar)
        LOG.info(f"Icon size is {self._toolBar.iconSize()}")

    @Slot()
    def launchPeriodicTable(self):
        self.launch_dialog(self.periodic_table)

    @Slot()
    def launchUnitsEditor(self):
        self.launch_dialog(self.unit_editor)

    @Slot()
    def launchStyleSelector(self):
        self.launch_dialog(self.style_selector)

    @Slot()
    def launchSettingsEditor(self):
        self.launch_dialog(self.settings_editor)

    @Slot()
    def launchElementsEditor(self):
        self.launch_dialog(self.element_editor)

    def launch_dialog(self, dialog) -> None:
        if dialog.isVisible():
            geometry = dialog.saveGeometry()
            dialog.previous_geometry = geometry
            dialog.close()
        else:
            if hasattr(dialog, "previous_geometry"):
                dialog.restoreGeometry(dialog.previous_geometry)
            dialog.show()

    @Slot(bool)
    def invertToolbar(self, dark: bool = False):
        if dark:
            for obj, key in self._toolbar_buttons:
                obj.setIcon(self.resources._inverted_icons[key])
        else:
            for obj, key in self._toolbar_buttons:
                obj.setIcon(self.resources._icons[key])

    def createTrajectoryViewer(self):
        name = "Trajectories"
        trajectory_tab = TrajectoryTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
            model=self._trajectory_model,
        )
        traj_tab_index = self.tabs.addTab(trajectory_tab._core, name)
        trajectory_tab._visualiser._viewer.tab_index = traj_tab_index
        self._tabs[name] = trajectory_tab
        self.tabs.currentChanged.connect(
            trajectory_tab._visualiser._viewer.change_visibility
        )
        self._job_holder.trajectory_for_loading.connect(trajectory_tab.load_trajectory)
        self._job_holder.trajectory_for_loading.connect(trajectory_tab.tab_notification)

    def createInstrumentSelector(self):
        name = "Instruments"
        instrument_tab = InstrumentTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
            model=self._instrument_model,
        )
        self.tabs.addTab(instrument_tab._core, name)
        self._tabs[name] = instrument_tab

    def createJobsViewer(self):
        name = "Running Jobs"
        run_tab = RunTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
            model=self._job_holder,
        )
        self.tabs.addTab(run_tab._core, name)
        self._tabs[name] = run_tab

    def createConverterViewer(self):
        name = "Converters"
        job_tab = ConverterTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
        )
        job_tab.set_job_starter(self._job_holder)
        self.tabs.addTab(job_tab._core, name)
        self._tabs[name] = job_tab
        self.tabs.tabBar().tabBarClicked.connect(
            job_tab.update_action_on_tab_activation
        )

    def createActionsViewer(self):
        name = "Actions"
        job_tab = JobTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
            combo_model=self._trajectory_model,
            instrument_model=self._instrument_model,
        )
        job_tab.set_job_starter(self._job_holder)
        jobtab_index = self.tabs.addTab(job_tab._core, name)
        job_tab.set_own_index(jobtab_index)
        self._tabs[name] = job_tab
        self.tabs.tabBar().tabBarClicked.connect(
            job_tab.update_action_on_tab_activation
        )

    def createPlotSelection(self):
        name = "Plot Creator"
        plot_tab = PlotSelectionTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
        )
        self.tabs.addTab(plot_tab._core, name)
        self._tabs[name] = plot_tab
        self._job_holder.results_for_loading.connect(plot_tab.load_results)
        self._job_holder.results_for_loading.connect(plot_tab.tab_notification)
        plot_tab._view.fast_plotting_data.connect(self.accept_external_data)
        plot_tab._view.fast_plotting_text.connect(self.accept_external_text)
        plot_tab._view.fast_plotting_vectors.connect(self.accept_and_plot_vectors)
        plot_tab._view.vector_shell_plotting.connect(self.accept_and_plot_vector_shell)

    def accept_external_text(self, model):
        self._tabs["Plot Creator"]._visualiser.new_text()
        self._tabs["Plot Holder"].accept_external_data(model)

    def accept_external_data(self, model):
        self._tabs["Plot Creator"]._visualiser.new_plot()
        self._tabs["Plot Holder"].accept_external_data(model)

    def accept_and_plot_vectors(self, model):
        self._tabs["Plot Creator"]._visualiser.new_plot()
        self._tabs["Plot Holder"]._visualiser.plotter.plot_selector.setCurrentText(
            "Vectors"
        )
        self._tabs["Plot Holder"]._visualiser.plotter.plot_selector.setVisible(False)
        self._tabs["Plot Holder"].accept_external_data(model)

    def accept_and_plot_vector_shell(self, model):
        self._tabs["Plot Creator"]._visualiser.new_plot()
        self._tabs["Plot Holder"]._visualiser.plotter.plot_selector.setCurrentText(
            "Vectors3D"
        )
        self._tabs["Plot Holder"]._visualiser.plotter.plot_selector.setVisible(False)
        self._tabs["Plot Holder"].accept_external_data(model)

    def createPlotHolder(self):
        name = "Plot Holder"
        plot_tab = PlotTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
        )
        plot_tab.connect_units()
        self.tabs.addTab(plot_tab._core, name)
        self._tabs[name] = plot_tab

    def createLogViewer(self):
        name = "Logger"
        LOG.addHandler(self._gui_log_handler)
        log_tab = LoggingTab.gui_instance(
            self.tabs,
            name=name,
            session=self._session,
            qt_settings=self.window_settings,
            logger=self._logger,
        )
        log_tab.add_handler(self._gui_log_handler)
        self.tabs.addTab(log_tab._core, name)
        self._tabs[name] = log_tab

    @Slot()
    def saveSettings(self):
        if not self.isVisible() or self.isMinimized():
            return
        self.window_settings.beginGroup("MainWindow")
        self.window_settings.setValue("geometry", self.saveGeometry())
        self.window_settings.setValue("state", self.saveState())
        self.window_settings.endGroup()

    def reportError(self, text: str):
        LOG.error(text)
