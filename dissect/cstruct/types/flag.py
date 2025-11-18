from __future__ import annotations

from enum import IntFlag

from dissect.cstruct.types.base import BaseType
from dissect.cstruct.types.enum import PY_311, EnumMetaType


class Flag(BaseType, IntFlag, metaclass=EnumMetaType):
    """Flag type supercharged with cstruct functionality.

    Flags are (mostly) compatible with the Python 3 standard library ``IntFlag`` with some notable differences:
        - Flag members are only considered equal if the flag class is the same

    Flags can be made using any integer type.

    Example:
        When using the default C-style parser, the following syntax is supported::

            flag <name> [: <type>] {
                <values>
            };

        For example, a flag that has A=1, B=4 and C=8 could be written like so::

            flag Test : uint16 {
                A, B=4, C
            };
    """

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}.{self._name_}: {self._value_}>"

    if PY_311:
        def __str__(self) -> str:
            if not self._name_:
                members = list(self.__class__._decompose(self))
                if not members:
                    return f"{self.__class__.__name__}.0"
                return "|".join(str(m) for m in members)
            return f"{self.__class__.__name__}.{self._name_}"
    else:
        def __str__(self) -> str:
            if not self._name_:
                members = list(self.__class__._decompose(self))
                if not members:
                    return f"{self.__class__.__name__}.0"
                return "|".join(str(m) for m in members)
            return f"{self.__class__.__name__}.{self._name_}"

    def __eq__(self, other: (int | Flag)) -> bool:
        if isinstance(other, int):
            return self._value_ == other
        if isinstance(other, Flag):
            return self._value_ == other._value_ and type(self) is type(other)
        return NotImplemented

    def __ne__(self, value: (int | Flag)) -> bool:
        return not (self == value)

    def __hash__(self) -> int:
        return hash(self._value_)
