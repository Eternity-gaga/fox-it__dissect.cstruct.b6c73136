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
    def _read(cls, stream: BinaryIO, context: dict[str, Any] | None = None) -> Self:
        result = 0
        shift = 0
        while True:
            b = stream.read(1)
            if b == b"":
                raise EOFError("EOF reached, while final LEB128 byte was not yet read")

            b = ord(b)
            result |= (b & 0x7F) << shift
            shift += 7
            if (b & 0x80) == 0:
                break

        if cls.signed and b & 0x40 != 0:
            result |= ~0 << shift

        return cls.__new__(cls, result)

    @classmethod
    def _read_0(cls, stream: BinaryIO, context: dict[str, Any] | None = None) -> list[Self]:
        result = []

        while True:
            if (value := cls._read(stream, context)) == 0:
                break

            result.append(value)

        return result

    @classmethod
    def _write(cls, stream: BinaryIO, data: int) -> int:
        """Write a LEB128 encoded integer to the stream."""
        bytes_written = 0
        value = data
    
        if cls.signed:
            while True:
                byte = value & 0x7f
                value >>= 7
                if (value == 0 and byte & 0x40 == 0) or (value == -1 and byte & 0x40 != 0):
                    stream.write(bytes([byte]))
                    bytes_written += 1
                    break
                stream.write(bytes([byte | 0x80]))
                bytes_written += 1
        else:
            while True:
                byte = value & 0x7f
                value >>= 7
                if value == 0:
                    stream.write(bytes([byte]))
                    bytes_written += 1
                    break
                stream.write(bytes([byte | 0x80]))
                bytes_written += 1
    
        return bytes_written
