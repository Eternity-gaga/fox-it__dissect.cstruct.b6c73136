from __future__ import annotations

from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from dissect.cstruct.types import BaseType


class BitBuffer:
    """Implements a bit buffer that can read and write bit fields."""

    def __init__(self, stream: BinaryIO, endian: str):
        self.stream = stream
        self.endian = endian

        self._type: type[BaseType] | None = None
        self._buffer = 0
        self._remaining = 0

    def read(self, field_type: type[BaseType], bits: int) -> int:
        """TODO: Implement this function"""
        if self._remaining == 0 or self._type != field_type:
            if field_type.size is None:
                raise ValueError("Reading variable-length fields is unsupported")
        
            self._buffer = field_type._read(self.stream)
            self._remaining = field_type.size * 8
            self._type = field_type

        if self._type is None or self._type.size is None:
            raise ValueError("Invalid state")

        if self.endian == "<":
            mask = (1 << bits) - 1
            result = self._buffer & mask
            self._buffer >>= bits
        else:
            shift = self._remaining - bits
            mask = ((1 << bits) - 1) << shift
            result = (self._buffer & mask) >> shift
            self._buffer &= ~mask

        self._remaining -= bits
        return result

    def write(self, field_type: type[BaseType], data: int, bits: int) -> None:
        if self._remaining == 0 or self._type != field_type:
            if self._type:
                self.flush()

            if field_type.size is None:
                raise ValueError("Writing variable-length fields is unsupported")

            self._remaining = field_type.size * 8
            self._type = field_type

        if self._type is None or self._type.size is None:
            raise ValueError("Invalid state")

        if self.endian == "<":
            self._buffer |= data << (self._type.size * 8 - self._remaining)
        else:
            self._buffer |= data << (self._remaining - bits)

        self._remaining -= bits
        if self._remaining == 0:
            self.flush()

    def flush(self) -> None:
        if self._type is not None:
            self._type._write(self.stream, self._buffer)
        self._type = None
        self._remaining = 0
        self._buffer = 0

    def reset(self) -> None:
        self._type = None
        self._buffer = 0
        self._remaining = 0
