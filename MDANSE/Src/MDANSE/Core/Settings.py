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

import copy
from collections import ChainMap, defaultdict
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path, PosixPath, WindowsPath
from typing import (
    Any,
    ClassVar,
    Generic,
    NamedTuple,
    Self,
    TypeAlias,
    TypeVar,
    overload,
)

import tomlkit
from more_itertools import first
from tomlkit.items import Item
from tomlkit.parser import ParseError
from tomlkit.toml_file import TOMLFile

from MDANSE.MLogging import LOG

T = TypeVar("T")
X = TypeVar("X", bound=type)

In = TypeVar("In")
Out = TypeVar("Out")
TypeMap: TypeAlias = Mapping[type[In], Callable[[In], Out]]


class Option(NamedTuple, Generic[T]):
    """Tuple defining a specialised option."""

    value: T
    name: str = ""
    group: str = ""
    comment: str | None = None
    visible: bool = True


NULLOPTION = Option(None)


SettingsDict: TypeAlias = dict[str, dict[str, Option]]
SettingsRaw: TypeAlias = Mapping[str, Mapping[str, Any]]


class Settings:
    """Singleton class which settings.

    It contains two paired dictionaries (_settings, _defaults), in which
    the settings are defined.

    :attr:`_defaults` is the static underlying set of definitions.
    :attr:`_settings` is the dynamic set of user-specified definitions.

    Parameters
    ----------
    settings : Path, optional
        Path to initial settings/defaults.
    save : bool
        Whether updates should be saved by default.

    Attributes
    ----------
    settings : The public interface; defines a Mapping[str, ChainMap(_settings, _defaults)]
        style interface so updates to settings are
        recorded in _settings and _defaults is left untouched.
    _settings : dynamic and contains the custom settings which are saved
    _defaults : should mostly be static and values in _defaults are not saved (they are assumed to be inferred).
    """

    class _SettingsDict(dict[str, ChainMap[str, Option]]):
        """Settings dict to create mappings if not defined."""

        def __missing__(self, key: str):
            self[key] = ChainMap(Settings._settings[key], Settings._defaults[key])
            return self[key]

        def __contains__(self, key) -> bool:
            self._reup()
            return super().__contains__(key)

        def _reup(self) -> None:
            for key in Settings._settings.keys() | Settings._defaults.keys():
                self[key]

        def __repr__(self) -> str:
            self._reup()
            return super().__repr__()

    initialised: ClassVar[bool] = False
    auto_save: ClassVar[bool] = False
    settings: ClassVar[_SettingsDict] = _SettingsDict()
    _defaults: ClassVar[SettingsDict] = defaultdict(dict)
    _settings: ClassVar[SettingsDict] = defaultdict(dict)
    _filename: ClassVar[Path | None] = None
    _parameters: ClassVar[set[Option]] = {
        Option(str(Path.home()), "path", "path", "Default path for search start."),
        Option("meV", "energy", "units", "The unit of energy preferred by the user."),
        Option("fs", "time", "units", "The unit of time preferred by the user."),
        Option(
            "ang", "distance", "units", "The unit of distance preferred by the user"
        ),
        Option(
            "1/ang",
            "reciprocal",
            "units",
            "The momentum (transfer) unit preferred by the user",
        ),
    }

    SAVE_TYPE_MAPPING: TypeMap = {Path: str, PosixPath: str, WindowsPath: str}

    @classmethod
    def __call__(cls):
        return cls

    def __init__(self, *_, **__):
        raise NotImplementedError("Cannot instantiate Settings")

    def __init_subclass__(cls, *_, **__):
        raise NotImplementedError("Cannot subclass Settings")

    @classmethod
    def change_settings_directory(
        cls,
        path: Path | str,
        /,
        *,
        reload_settings: bool = True,
        reload_atoms: bool = True,
        reload_units: bool = True,
    ) -> None:
        """Change the settings directory and update.

        FIXME: Long description.

        Parameters
        ----------
        new_path : Path
            New settings directory.
        reload_settings : bool
            Clear and reload settings.
        reload_atoms : bool
            Clear and reload atoms database.
        reload_units : bool
            Clear and reload units database.
        """

        path = Path(path)
        from MDANSE.Core.Platform import PLATFORM

        PLATFORM._application_directory = path
        if reload_atoms:
            from MDANSE.Chemistry import ATOMS_DATABASE

            ATOMS_DATABASE._load()
        if reload_units:
            from MDANSE.Framework.Units import UNITS_MANAGER

            UNITS_MANAGER._load()

        if reload_settings:
            Settings.init(PLATFORM.main_settings, save=cls.auto_save)

    @classmethod
    def init(
        cls,
        settings: Path | SettingsRaw | None = None,
        *,
        save: bool = True,
        clear: bool = True,
    ) -> None:
        if clear:
            cls.clear()
        cls.auto_save = save

        # Global settings
        for default in cls._parameters:
            cls.set_item(default, __ignore_init__=True)

        cls.load(settings)
        cls._init_dicts(cls._defaults, cls._settings)
        cls.initialised = True

    @classmethod
    def _init_dicts(cls, defaults: SettingsDict, settings: SettingsDict):
        cls._defaults = defaults
        cls._settings = settings
        cls.settings = cls._SettingsDict(
            {
                key: ChainMap(settings[key], defaults[key])
                for key in settings.keys() | defaults.keys()
            },
        )

    @classmethod
    def save(cls, filename: Path | None = None) -> None:
        """Save data to file.

        Parameters
        ----------
        filename : Path, optional
            Path to save, if not given overwrite place
            data loaded from.

        Raises
        ------
        ValueError
            If invalid filename provided.

        Notes
        -----
        If no filename given will save to place data loaded
        from. If not auto_save, this will not save.

        If a filename is given, it will always save, but not
        reload from this path.
        """
        if not cls.auto_save and filename is None:
            return

        filename = filename or cls._filename
        if not filename:
            raise ValueError(f"Cannot save to {filename}.")

        LOG.debug("Saving settings to %s", filename)
        cls.save_toml(filename)

    @classmethod
    def as_toml(cls) -> tomlkit.TOMLDocument:
        """Build a toml file and save to file.

        Returns
        -------
        tomlkit.TOMLDocument
            TOML document of settings.
        """
        newdoc = tomlkit.document()

        LOG.debug("Building TOML")

        for grp_key, grp in cls._settings.items():
            if not grp:
                continue

            table = tomlkit.table()

            LOG.debug("Group: %s", grp_key)
            for key, val in grp.items():
                if new_type := first(
                    (
                        new
                        for old, new in cls.SAVE_TYPE_MAPPING.items()
                        if isinstance(val.value, old)
                    ),
                    default=None,
                ):
                    to_write = new_type(val.value)
                else:
                    to_write = val.value

                item = tomlkit.item(to_write)
                if val.comment is not None:
                    item.comment(val.comment)

                t_key = "_" + key if not val.visible else key

                table[t_key] = item
                LOG.debug("Elem (%s) = %s  # %s", key, val.value, val.comment)

            newdoc.add(grp_key, table)

        return newdoc

    @classmethod
    def save_toml(cls, filename: Path) -> None:
        """Save settings as TOML.

        Parameters
        ----------
        filename : Path
            Path to save to.
        """
        newdoc = cls.as_toml()
        file = TOMLFile(filename)
        file.write(newdoc)

    @classmethod
    def load(cls, settings: Path | SettingsRaw | None) -> None:
        """Load data from file or dict (and assign _filename).

        Parameters
        ----------
        settings : Path | SettingsRaw, optional
            Place to load data from.
        """
        match settings:
            case None | Mapping():
                cls._filename = None
            case Path():
                cls._filename = settings

        cls._settings = cls._process(settings)

    @classmethod
    def _process(cls, settings: Path | SettingsRaw | None) -> SettingsDict:
        out = defaultdict(dict)

        match settings:
            case None:
                return out
            case Path():
                try:
                    data = TOMLFile(settings).read()
                except FileNotFoundError:
                    LOG.warning(f"File {settings} does not exist.")
                    return out
                except ParseError:
                    LOG.warning(f"File {settings} could not be parsed.")
                    return out
            case Mapping():
                data = settings
            case _:
                LOG.warning(f"Cannot parse {settings!r} as settings.")
                return out

        for grp_key, grp in data.items():
            for val_key, val in grp.items():
                LOG.debug("Init %s.%s=%s", grp_key, val_key, val)

                if hasattr(val, "trivia"):
                    comment = val.trivia.comment.removeprefix("# ")
                else:  # Take from defaults.
                    comment = (
                        cls._defaults.get(grp_key, {}).get(val_key, NULLOPTION).comment
                    )

                visible = not val_key.startswith("_")
                key = val_key.removeprefix("_")
                out[grp_key][key] = cls._process_val(
                    key, grp_key, val, add_comment=comment, visible=visible
                )

        return out

    @staticmethod
    def _process_val(
        key: str,
        grp_key: str,
        val: Option[T] | T,
        *,
        add_comment: str | None = None,
        visible: bool = True,
    ) -> Option[T]:
        """Return Option from either value or Option."""
        match val:
            case Option(value, name, group, comment, visible):
                return Option(
                    value,
                    name or key,
                    group=group or grp_key,
                    comment=comment or add_comment,
                    visible=visible,
                )
            case Item():
                return Option(
                    val.unwrap(), key, grp_key, comment=add_comment, visible=visible
                )
            case _:
                return Option(val, key, grp_key, comment=add_comment, visible=visible)

    @classmethod
    def _check_init(cls) -> None:
        if not cls.initialised:
            LOG.warning(
                "Settings not initialised. "
                "Initialising without loading settings file.\n\n"
                "Use `Settings.init(path)`."
            )
            Settings.init()

    @classmethod
    def _get_opt(cls, _, grp: str, key: str) -> T:
        cls._check_init()
        return cls.settings[grp][key].value

    @classmethod
    def _del_opt(cls, _, grp: str, key: str) -> None:
        cls._check_init()
        del cls.settings[grp][key]

    @classmethod
    def _set_opt(cls, _, value: T, grp: str, key: str) -> None:
        cls._check_init()
        cls.settings[grp].setdefault(key, Option(value, key, grp))
        LOG.debug("Setting %s.%s=%s", grp, key, value)

        cls.settings[grp][key] = cls.settings[grp][key]._replace(value=value)

    @classmethod
    def get_default(cls, grp: str, key: str) -> T:
        cls._check_init()
        return cls._defaults[grp][key].value

    @classmethod
    def get_opt_w_default(
        cls,
        grp: str,
        key: str,
        default: T,
        comment: str | None = None,
        visible: bool = True,
    ) -> Any:
        """Get value and if not present create one in "_defaults".

        Parameters
        ----------
        grp : str
            Group containing setting.
        key : str
            Setting key.
        default : T
            Default value to use.
        comment : str, optional
            Comment to apply to default.

        Returns
        -------
        T
            Value of setting.
        """
        cls._check_init()
        if key not in cls.settings[grp]:
            cls.set_item(Option(default, key, grp, comment=comment, visible=visible))
        return cls.get_opt(grp, key)

    @classmethod
    def get_opt(cls, grp: str, key: str) -> T:
        """Get the value of a setting.

        Parameters
        ----------
        grp : str
            Group containing setting.
        key : str
            Setting key.

        Returns
        -------
        T
            Value of parameter.
        """
        return cls._get_opt(None, grp, key)

    @classmethod
    def del_opt(cls, grp: str, key: str) -> None:
        """Delete a setting.

        Parameters
        ----------
        grp : str
            Group containing setting.
        key : str
            Setting key.
        """
        cls._del_opt(None, grp, key)

    @classmethod
    def set_opt(cls, grp: str, key: str, value: T) -> None:
        """Set the value of a setting, creating it if not defined.

        Parameters
        ----------
        grp : str
            Group containing setting.
        key : str
            Setting key.
        value : T
            Value to assign.
        """
        cls._set_opt(None, value, grp, key)

    @classmethod
    def set_item(cls, item: Option[T], *, __ignore_init__: bool = False) -> None:
        """Dynamically create a new default from an :ref:`Option`.

        Parameters
        ----------
        item : Option[T]
            Default to create.
        """
        if not __ignore_init__:
            cls._check_init()
        cls._defaults.setdefault(item.group, {})
        cls._defaults[item.group][item.name] = item
        LOG.debug("Default %s.%s=%s", item.group, item.name, item.value)

    @classmethod
    def contains(cls, grp: str, key: str | None = None) -> bool:
        cls._check_init()

        if key is None:
            return grp in cls.settings

        return grp in cls.settings and key in cls.settings[grp]

    @classmethod
    def clear(cls, *, clear_all: bool = False) -> None:
        """Clear all stored parameters.

        Parameters
        ----------
        all : bool
            Clear everything, including parameters.

        """
        cls._filename = None
        for key in cls._defaults.keys() | cls._settings.keys():
            cls._defaults[key].clear()
            cls._settings[key].clear()

        cls._defaults.clear()
        cls._settings.clear()
        cls.settings.clear()

        if clear_all:
            cls._parameters.clear()
        cls.initialised = False

    @staticmethod
    @contextmanager
    def temporary(**kwargs: Option[T] | T):
        with temp_settings(**kwargs):
            yield

    @classmethod
    def show(cls) -> str:
        return cls.as_toml().as_string()


@contextmanager
def temp_settings(**kwargs: Option[T] | T) -> Generator[None]:
    """Context manager for temporarily configuring settings.

    Upon exiting the `with` block, settings will be reverted.

    Auto-saving will not take place while in the block.
    """
    defaults = defaultdict(
        dict, **{key: copy.copy(val) for key, val in Settings._defaults.items()}
    )
    settings = defaultdict(
        dict, {key: copy.copy(val) for key, val in Settings._settings.items()}
    )
    filename = Settings._filename
    save = Settings.auto_save

    try:
        Settings.auto_save = False

        for key, val in kwargs.items():
            itm = Settings._process_val(key, "temp", val)
            Settings.set_item(itm)
            Settings.set_opt(itm.group, itm.name, itm.value)

        yield
    finally:
        Settings.auto_save = save
        Settings._init_dicts(defaults, settings)
        Settings._filename = filename


class Setting(Generic[T]):
    """Descriptor managing settings."""

    def __init__(
        self,
        default: T,
        name: str = "",
        group: str = "",
        comment: str | None = None,
        visible: bool = True,
    ):
        self._default = default
        self._name = name
        self._group = group
        self._comment = comment
        self._visible = visible

    def __set_name__(self, owner: type, name: str):
        if not self._name:
            self._name = name
        if not self._group:
            self._group = owner.__name__
        value = Option(
            self._default, self._name, self._group, self._comment, self._visible
        )
        Settings._parameters.add(value)

    @overload
    def __get__(self, obj: object, _objtype: type | None = None) -> T: ...
    @overload
    def __get__(self, obj: None, _objtype: type | None = None) -> Self: ...
    def __get__(self, obj: object | None, _objtype: type | None = None) -> T | Self:
        if obj is None:
            return self
        return Settings.get_opt_w_default(
            self._group, self._name, self._default, self._comment, self._visible
        )

    def __set__(self, obj: object, value: T) -> None:
        Settings.set_opt(self._group, self._name, value)

    def __delete__(self, _obj: object) -> None:
        Settings.del_opt(self._group, self._name)


class RecentData(Setting[tuple[T, ...]]):
    def __init__(self, group: str, comment: str, max_store: int = 10, **kwargs):
        self._max_store = max_store
        super().__init__(
            (),
            group=group,
            comment=comment,
            visible=False,
            **kwargs,
        )

    def __set_name__(self, owner: type, name: str):
        self._name = owner.__name__
        value = Option(
            self._default, self._name, self._group, self._comment, self._visible
        )
        Settings._parameters.add(value)

    def __set__(self, obj: object, value: Sequence[T] | T) -> None:
        if not isinstance(value, str) and isinstance(value, Sequence):
            new_val = tuple(value)
        else:
            lc = list(self.__get__(obj))
            if value in lc:
                lc.remove(value)

            new_val = (value, *lc)

        Settings.set_opt(self._group, self._name, new_val[: self._max_store])


class RecentFiles(RecentData[str]):
    def __init__(
        self,
        placeholder: str = "Recently used files...",
        **kwargs,
    ):
        self._placeholder = placeholder
        super().__init__(
            group="recent_files",
            comment="Recently used files.",
            **kwargs,
        )

    @property
    def placeholder(self) -> str:
        return self._placeholder
