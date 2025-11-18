from __future__ import annotations

from typing import TYPE_CHECKING, Any, BinaryIO

from dissect.cstruct.types.base import BaseType
from dissect.cstruct.utils import ENDIANNESS_MAP

if TYPE_CHECKING:
    from typing_extensions import Self


class Int(int, BaseType):
    """Integer type that can span an arbitrary amount of bytes."""
    signed: bool

    @classmethod
    def _read(cls, stream: BinaryIO, context: (dict[str, Any] | None)=None
        ) ->Self:
        """Read an integer from the stream."""
        data = stream.read(cls.size)
        if len(data) != cls.size:
            raise EOFError(f"Expected {cls.size} bytes, got {len(data)}")

        endian = ENDIANNESS_MAP[cls.endian]
        fmt = f"{endian}{'i' if cls.signed else 'I'}{cls.size}"
        return cls.from_bytes(data, byteorder=cls.endian, signed=cls.signed)

    @classmethod
    def _read_0(cls, stream: BinaryIO, context: (dict[str, Any] | None)=None
        ) ->Self:
        """Read an integer from the stream (zero-terminated version)."""
        return cls._read(stream, context)

    @classmethod
    def _write(cls, stream: BinaryIO, data: int) ->int:
        """Write an integer to the stream."""
        stream.write(data.to_bytes(cls.size, byteorder=cls.endian, signed=cls.signed))
        return cls.size
