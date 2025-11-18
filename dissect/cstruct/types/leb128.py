from __future__ import annotations

from typing import TYPE_CHECKING, Any, BinaryIO

from dissect.cstruct.types.base import BaseType

if TYPE_CHECKING:
    from typing_extensions import Self


class LEB128(int, BaseType):
    """Variable-length code compression to store an arbitrarily large integer in a small number of bytes.

    See https://en.wikipedia.org/wiki/LEB128 for more information and an explanation of the algorithm.
    """
    signed: bool

    @classmethod
    def _read(cls, stream: BinaryIO, context: (dict[str, Any] | None)=None
        ) -> Self:
        """Read a LEB128 encoded number from a binary stream."""
        result = 0
        shift = 0
        while True:
            byte = stream.read(1)
            if not byte:
                raise EOFError("Unexpected EOF while reading LEB128")
            byte = ord(byte)
            result |= (byte & 0x7f) << shift
            shift += 7
            if not (byte & 0x80):
                break

        if cls.signed and (byte & 0x40):
            result |= -(1 << shift)

        return cls(result)

    @classmethod
    def _read_0(cls, stream: BinaryIO, context: (dict[str, Any] | None)=None
        ) -> list[Self]:
        """Read a null-terminated list of LEB128 numbers."""
        result = []
        while True:
            num = cls._read(stream, context)
            if num == 0:
                break
            result.append(num)
        return result

    @classmethod
    def _write(cls, stream: BinaryIO, data: int) -> int:
        """Write a number in LEB128 format to a binary stream."""
        value = data
        bytes_written = 0
        more = True

        if cls.signed:
            while more:
                byte = value & 0x7f
                value >>= 7
                if (value == 0 and (byte & 0x40) == 0) or (value == -1 and (byte & 0x40) != 0):
                    more = False
                else:
                    byte |= 0x80
                stream.write(bytes([byte]))
                bytes_written += 1
        else:
            while more:
                byte = value & 0x7f
                value >>= 7
                if value == 0:
                    more = False
                else:
                    byte |= 0x80
                stream.write(bytes([byte]))
                bytes_written += 1

        return bytes_written
