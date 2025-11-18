# Made in Japan

from __future__ import annotations

import io
import logging
from enum import Enum
from textwrap import dedent, indent
from typing import TYPE_CHECKING

from dissect.cstruct.bitbuffer import BitBuffer
from dissect.cstruct.types import (
    Array,
    BaseType,
    Char,
    CharArray,
    Flag,
    Int,
    Packed,
    Pointer,
    Structure,
    Union,
    Void,
    Wchar,
    WcharArray,
)
from dissect.cstruct.types.base import BaseArray
from dissect.cstruct.types.enum import EnumMetaType
from dissect.cstruct.types.packed import _struct

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import MethodType

    from dissect.cstruct.cstruct import cstruct
    from dissect.cstruct.types.structure import Field

SUPPORTED_TYPES = (
    Array,
    Char,
    CharArray,
    Enum,
    Flag,
    Int,
    Packed,
    Pointer,
    Structure,
    Void,
    Wchar,
    WcharArray,
)

log = logging.getLogger(__name__)

python_compile = compile


def compile(structure: type[Structure]) -> type[Structure]:
    return Compiler(structure.cs).compile(structure)


class Compiler:
    def __init__(self, cs: cstruct):
        self.cs = cs

    def compile(self, structure: type[Structure]) -> type[Structure]:
        if issubclass(structure, Union):
            return structure

        try:
            structure._read = self.compile_read(structure.__fields__, structure.__name__, structure.__align__)
            structure.__compiled__ = True
        except Exception as e:
            # Silently ignore, we didn't compile unfortunately
            log.debug("Failed to compile %s", structure, exc_info=e)

        return structure

    def compile_read(self, fields: list[Field], name: str | None = None, align: bool = False) -> MethodType:
        return _ReadSourceGenerator(self.cs, fields, name, align).generate()


class _ReadSourceGenerator:
    def __init__(self, cs: cstruct, fields: list[Field], name: (str | None) = None, align: bool = False):
        self.cs = cs
        self.fields = fields
        self.name = name or "anonymous"
        self.align = align
        self.bitbuffer = None
        self.bitbuffer_name = None

    def _map_field(self, field: Field) -> str:
        if field.name is None:
            return "_"
        return field.name.replace(".", "_")

    def generate(self) -> MethodType:
        source = self.generate_source()
        log.debug("Compiled read source for %s:\n%s", self.name, source)

        # Compile the generated source code
        namespace = {
            "BitBuffer": BitBuffer,
            "struct": _struct,
            "io": io,
            "len": len,
            "int": int,
            "issubclass": issubclass,
            "getattr": getattr,
            "setattr": setattr,
            "isinstance": isinstance,
            "SUPPORTED_TYPES": SUPPORTED_TYPES,
        }
        exec(python_compile(source, f"<compiled {self.name}>", "exec"), namespace)
        return namespace["read"]

    def generate_source(self) -> str:
        lines = [
            "def read(self, data: bytes, offset: int = 0) -> None:",
            "    if not data:",
            "        return",
            "",
            "    buf = io.BytesIO(data)",
            "    buf.seek(offset)",
        ]

        if any(issubclass(field.type, (Flag, Int)) and getattr(field.type, "bits", None) for field in self.fields):
            self.bitbuffer = "bb"
            self.bitbuffer_name = "bitbuffer"
            lines.append(f"    {self.bitbuffer} = BitBuffer(buf)")
        else:
            self.bitbuffer = "buf"
            self.bitbuffer_name = "buffer"

        lines.append("")
        lines.extend(self._generate_fields())
        lines.append("")
        lines.append("    return")

        return "\n".join(lines)

    def _generate_fields(self) -> Iterator[str]:
        packed_fields = []
        for field in self.fields:
            if issubclass(field.type, Packed):
                packed_fields.append(field)
                continue

            if packed_fields:
                yield from self._generate_packed(packed_fields)
                packed_fields = []

            if issubclass(field.type, Structure):
                yield from self._generate_structure(field)
            elif isinstance(field.type, BaseArray):
                yield from self._generate_array(field)
            elif getattr(field.type, "bits", None):
                yield from self._generate_bits(field)
            elif not issubclass(field.type, Void):
                name = self._map_field(field)
                yield f"    self.{name} = {field.type.__name__}({self.bitbuffer})"

        if packed_fields:
            yield from self._generate_packed(packed_fields)

    def _generate_structure(self, field: Field) -> Iterator[str]:
        name = self._map_field(field)
        yield f"    self.{name} = {field.type.__name__}({self.bitbuffer})"

    def _generate_array(self, field: Field) -> Iterator[str]:
        name = self._map_field(field)
        if isinstance(field.type, (CharArray, WcharArray)):
            yield f"    self.{name} = {field.type.__name__}({self.bitbuffer})"
        else:
            yield f"    self.{name} = [{field.type.type.__name__}({self.bitbuffer}) for _ in range({field.type.num_entries})]"

    def _generate_bits(self, field: Field) -> Iterator[str]:
        name = self._map_field(field)
        yield f"    self.{name} = {field.type.__name__}.read_bits({self.bitbuffer}, {field.type.bits})"

    def _generate_packed(self, fields: list[Field]) -> Iterator[str]:
        info = _generate_struct_info(self.cs, fields, self.align)
        fmt = _optimize_struct_fmt(info)
        if not fmt:
            return

        yield f"    data = {self.bitbuffer_name}.read({_struct.calcsize(fmt)})"
        yield "    if len(data) != 0:"
        yield f"        unpacked = _struct.unpack('{fmt}', data)"
        yield "        offset = 0"

        for field, count, char in _generate_struct_info(self.cs, fields, self.align):
            if field is None:
                yield "        offset += 1"
                continue

            name = self._map_field(field)
            if char == "x":
                yield "        offset += 1"
            else:
                if count > 1:
                    yield f"        self.{name} = unpacked[offset:offset+{count}]"
                    yield f"        offset += {count}"
                else:
                    yield f"        self.{name} = unpacked[offset]"
                    yield "        offset += 1"


def _generate_struct_info(cs: cstruct, fields: list[Field], align: bool = False) -> Iterator[tuple[Field, int, str]]:
    if not fields:
        return

    current_offset = fields[0].offset
    imaginary_offset = 0
    for field in fields:
        # We moved -- probably due to alignment
        if field.offset is not None and (drift := field.offset - current_offset) > 0:
            yield None, drift, "x"
            current_offset += drift

        if align and field.offset is None and (drift := -imaginary_offset & (field.alignment - 1)) > 0:
            # Assume we started at a correctly aligned boundary
            yield None, drift, "x"
            imaginary_offset += drift

        count = 1
        read_type = _get_read_type(cs, field.type)

        # Drop voids
        if issubclass(read_type, Void):
            continue

        # Array of more complex types are handled elsewhere
        if issubclass(read_type, (Array, CharArray, WcharArray)):
            count = read_type.num_entries
            read_type = _get_read_type(cs, read_type.type)

        # Take the pack char for Packed
        if issubclass(read_type, Packed):
            yield field, count, read_type.packchar

        # Other types are byte based
        # We don't actually unpack anything here but slice directly out of the buffer
        elif issubclass(read_type, (Char, Wchar, Int)):
            yield field, count * read_type.size, "x"

        size = count * read_type.size
        imaginary_offset += size
        if current_offset is not None:
            current_offset += size


def _optimize_struct_fmt(info: Iterator[tuple[Field, int, str]]) -> str:
    chars = []

    current_count = 0
    current_char = None

    for _, count, char in info:
        if current_char is None:
            current_count = count
            current_char = char
            continue

        if char != current_char:
            if current_count:
                chars.append((current_count, current_char))
            current_count = count
            current_char = char
        else:
            current_count += count

    if current_char is not None and current_count:
        chars.append((current_count, current_char))

    return "".join(f"{count if count > 1 else ''}{char}" for count, char in chars)


def _get_read_type(cs: cstruct, type_: type[BaseType]) -> type[BaseType]:
    if issubclass(type_, (Enum, Flag)):
        type_ = type_.type

    if issubclass(type_, Pointer):
        type_ = cs.pointer

    return cs.resolve(type_)
