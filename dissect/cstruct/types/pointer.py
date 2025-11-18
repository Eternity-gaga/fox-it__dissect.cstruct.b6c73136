from __future__ import annotations

from typing import TYPE_CHECKING, Any, BinaryIO, Generic, TypeVar

from dissect.cstruct.exceptions import NullPointerDereference
from dissect.cstruct.types.base import BaseType
from dissect.cstruct.types.char import Char
from dissect.cstruct.types.void import Void

if TYPE_CHECKING:
    from typing_extensions import Self

T = TypeVar("T", bound=BaseType)


class Pointer(int, BaseType, Generic[T]):
    """Pointer to some other type."""
    type: type[T]
    _stream: BinaryIO | None
    _context: dict[str, Any] | None
    _value: T | None

    def __new__(cls, value: int, stream: (BinaryIO | None), context: (dict[
        str, Any] | None)=None) -> Self:
        instance = super().__new__(cls, value)
        instance._stream = stream
        instance._context = context
        instance._value = None
        return instance

    def __repr__(self) -> str:
        return f"<Pointer {int(self):#x} to {self.type.__name__}>"

    def __str__(self) -> str:
        return f"{int(self):#x}"

    def __getattr__(self, attr: str) -> Any:
        if self._value is None:
            self._value = self.dereference()
        return getattr(self._value, attr)

    def __add__(self, other: int) -> Self:
        return self.__class__(int(self) + other, self._stream, self._context)

    def __sub__(self, other: int) -> Self:
        return self.__class__(int(self) - other, self._stream, self._context)

    def __mul__(self, other: int) -> Self:
        return self.__class__(int(self) * other, self._stream, self._context)

    def __floordiv__(self, other: int) -> Self:
        return self.__class__(int(self) // other, self._stream, self._context)

    def __mod__(self, other: int) -> Self:
        return self.__class__(int(self) % other, self._stream, self._context)

    def __pow__(self, other: int) -> Self:
        return self.__class__(int(self) ** other, self._stream, self._context)

    def __lshift__(self, other: int) -> Self:
        return self.__class__(int(self) << other, self._stream, self._context)

    def __rshift__(self, other: int) -> Self:
        return self.__class__(int(self) >> other, self._stream, self._context)

    def __and__(self, other: int) -> Self:
        return self.__class__(int(self) & other, self._stream, self._context)

    def __xor__(self, other: int) -> Self:
        return self.__class__(int(self) ^ other, self._stream, self._context)

    def __or__(self, other: int) -> Self:
        return self.__class__(int(self) | other, self._stream, self._context)

    @classmethod
    def __default__(cls) -> Self:
        return cls(0, None)

    @classmethod
    def _read(cls, stream: BinaryIO, context: (dict[str, Any] | None)=None) -> Self:
        address = cls.type.sizeof()
        return cls(address, stream, context)

    @classmethod
    def _write(cls, stream: BinaryIO, data: int) -> int:
        return stream.write(data.to_bytes(cls.type.sizeof(), byteorder='little', signed=False))

    def dereference(self) -> T:
        if not self:
            raise NullPointerDereference("Dereferencing null pointer")
        
        if self._stream is None:
            raise ValueError("No stream available for dereferencing")
            
        self._stream.seek(int(self))
        return self.type._read(self._stream, self._context)
