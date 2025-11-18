from __future__ import annotations

from typing import Any, BinaryIO

from dissect.cstruct.types.base import BaseType


class Void(BaseType):
    """Void type."""

    def __bool__(self) -> bool:
        """Void is always False."""
        return False

    def __eq__(self, value: object) -> bool:
        """Void is only equal to another Void or None."""
        return isinstance(value, (Void, type(None)))

    @classmethod
    def _read(cls, stream: BinaryIO, context: (dict[str, Any] | None) = None) -> Void:
        """Read a void type (does nothing, returns new Void)."""
        return cls()

    @classmethod
    def _read_0(cls, stream: BinaryIO, context: (dict[str, Any] | None) = None) -> Void:
        """Read a void type (does nothing, returns new Void)."""
        return cls()

    @classmethod
    def _write(cls, stream: BinaryIO, data: Void) -> int:
        """Write a void type (does nothing, returns 0)."""
        return 0
