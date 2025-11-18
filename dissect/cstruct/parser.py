from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING, Any

from dissect.cstruct import compiler
from dissect.cstruct.exceptions import (
    ExpressionParserError,
    ExpressionTokenizerError,
    ParserError,
)
from dissect.cstruct.expression import Expression
from dissect.cstruct.types import BaseArray, BaseType, Field, Structure

if TYPE_CHECKING:
    from dissect.cstruct import cstruct


class Parser:
    """Base class for definition parsers.

    Args:
        cs: An instance of cstruct.
    """

    def __init__(self, cs: cstruct):
        self.cstruct = cs

    def parse(self, data: str) -> None:
        """This function should parse definitions to cstruct types.

        Args:
            data: Data to parse definitions from, usually a string.
        """
        raise NotImplementedError


class TokenParser(Parser):
    """
    Args:
        cs: An instance of cstruct.
        compiled: Whether structs should be compiled or not.
    """

    def __init__(self, cs: cstruct, compiled: bool=True, align: bool=False):
        super().__init__(cs)
        self.compiled = compiled
        self.align = align

    @staticmethod
    def _tokencollection() -> TokenCollection:
        tc = TokenCollection()
        tc.add(r"//.*?$", "COMMENT")
        tc.add(r"/\*.*?\*/", "MULTILINE_COMMENT")
        tc.add(r"#\w+", "CONFIG_FLAG")
        tc.add(r"\b(enum|flag|struct|typedef|union)\b", "TYPE")
        tc.add(r"\b[a-zA-Z_]\w*\b", "IDENTIFIER")
        tc.add(r"\$[a-zA-Z_]\w*\b", "LOOKUP")
        tc.add(r"\d+", "NUMBER")
        tc.add(r"0x[0-9a-fA-F]+", "HEXNUMBER")
        tc.add(r'".*?"', "STRING")
        tc.add(r"\{", "LBRACE")
        tc.add(r"\}", "RBRACE")
        tc.add(r"\[", "LBRACKET")
        tc.add(r"\]", "RBRACKET")
        tc.add(r"\(", "LPAREN")
        tc.add(r"\)", "RPAREN")
        tc.add(r":", "COLON")
        tc.add(r";", "SEMICOLON")
        tc.add(r",", "COMMA")
        tc.add(r"=", "EQUALS")
        tc.add(r"\*", "STAR")
        tc.add(r"\s+", None)
        tc.add(r"\n", "EOL")
        return tc

    def _identifier(self, tokens: TokenConsumer) -> str:
        token = tokens.consume()
        if token.token != "IDENTIFIER":
            raise ParserError(f"Expected identifier, got {token.token}")
        return token.value

    def _constant(self, tokens: TokenConsumer) -> None:
        name = self._identifier(tokens)
        tokens.consume("EQUALS")
        value = tokens.consume()
        
        if value.token not in ("NUMBER", "HEXNUMBER", "STRING"):
            raise ParserError(f"Expected constant value, got {value.token}")
            
        self.cstruct.consts[name] = value.value

    def _enum(self, tokens: TokenConsumer) -> None:
        enum_type = tokens.consume().value
        name = self._identifier(tokens)
        
        if tokens.next == "COLON":
            tokens.consume()
            type_name = self._identifier(tokens)
            type_ = self.cstruct.resolve(type_name)
        else:
            type_ = self.cstruct.resolve("uint32")
        
        tokens.consume("LBRACE")
        
        values = {}
        next_val = 0
        if enum_type == "flag":
            next_val = 1
            
        while tokens.next != "RBRACE":
            key = self._identifier(tokens)
            if tokens.next == "EQUALS":
                tokens.consume()
                value = tokens.consume()
                if value.token not in ("NUMBER", "HEXNUMBER"):
                    raise ParserError(f"Expected number, got {value.token}")
                next_val = int(value.value, 0)
            
            values[key] = next_val
            
            if enum_type == "flag":
                high_bit = next_val.bit_length() - 1
                next_val = 2 ** (high_bit + 1)
            else:
                next_val += 1
                
            if tokens.next == "COMMA":
                tokens.consume()
                
        tokens.consume("RBRACE")
        tokens.consume("SEMICOLON")
        
        factory = self.cstruct._make_enum
        if enum_type == "flag":
            factory = self.cstruct._make_flag
            
        enum = factory(name, type_, values)
        self.cstruct.add_type(name, enum)

    def _typedef(self, tokens: TokenConsumer) -> None:
        type_name = self._identifier(tokens)
        alias = self._identifier(tokens)
        tokens.consume("SEMICOLON")
        
        type_ = self.cstruct.resolve(type_name)
        self.cstruct.add_type(alias, type_)

    def _struct(self, tokens: TokenConsumer, register: bool=False) -> type[Structure]:
        struct_type = tokens.consume().value
        name = self._identifier(tokens)
        
        tokens.consume("LBRACE")
        fields = []
        
        while tokens.next != "RBRACE":
            field = self._parse_field(tokens)
            fields.append(field)
            
        tokens.consume("RBRACE")
        
        if register:
            struct = self.cstruct._make_struct(name, fields)
            if self.compiled:
                struct = compiler.compile(struct)
            self.cstruct.add_type(name, struct)
            return struct
        return None

    def _lookup(self, tokens: TokenConsumer) -> None:
        name = tokens.consume().value[1:]  # Remove $
        tokens.consume("EQUALS")
        tokens.consume("LBRACE")
        
        lookup = {}
        while tokens.next != "RBRACE":
            key = tokens.consume()
            if key.token != "STRING":
                raise ParserError(f"Expected string key, got {key.token}")
            tokens.consume("COLON")
            value = tokens.consume()
            if value.token != "STRING":
                raise ParserError(f"Expected string value, got {value.token}")
            lookup[key.value.strip('"')] = value.value.strip('"')
            
            if tokens.next == "COMMA":
                tokens.consume()
                
        tokens.consume("RBRACE")
        tokens.consume("SEMICOLON")
        
        self.cstruct.lookups[name] = {self.cstruct.consts[k]: v for k, v in lookup.items()}

    def _parse_field(self, tokens: TokenConsumer) -> Field:
        type_name = self._identifier(tokens)
        name = self._identifier(tokens)
        
        bits = None
        if tokens.next == "COLON":
            tokens.consume()
            bits_token = tokens.consume()
            if bits_token.token != "NUMBER":
                raise ParserError(f"Expected bit count, got {bits_token.token}")
            bits = int(bits_token.value)
            
        count = None
        if tokens.next == "LBRACKET":
            tokens.consume()
            if tokens.next != "RBRACKET":
                count_token = tokens.consume()
                if count_token.token not in ("NUMBER", "IDENTIFIER"):
                    raise ParserError(f"Expected array size, got {count_token.token}")
                count = count_token.value
            tokens.consume("RBRACKET")
            
        tokens.consume("SEMICOLON")
        
        type_ = self.cstruct.resolve(type_name)
        if count is not None:
            type_ = self.cstruct._make_array(type_, count)
            
        if name.startswith("*"):
            name = name[1:]
            type_ = self.cstruct._make_pointer(type_)
            
        return Field(name, type_, bits)

    def _parse_field_type(self, type_: type[BaseType], name: str) -> tuple[type[BaseType], str, int | None]:
        bits = None
        if ":" in name:
            name, bits_str = name.split(":")
            bits = int(bits_str)
            
        if name.startswith("*"):
            name = name[1:]
            type_ = self.cstruct._make_pointer(type_)
            
        return type_, name, bits

    def _names(self, tokens: TokenConsumer) -> list[str]:
        names = []
        while True:
            names.append(self._identifier(tokens))
            if tokens.next != "COMMA":
                break
            tokens.consume()
        return names

    @staticmethod
    def _remove_comments(string: str) -> str:
        string = re.sub(r"//.*?$", "", string, flags=re.MULTILINE)
        string = re.sub(r"/\*.*?\*/", "", string, flags=re.DOTALL)
        return string.strip()

    @staticmethod
    def _lineno(tok: Token) -> int:
        if not tok.match:
            return 0
        return tok.match.string.count("\n", 0, tok.match.start()) + 1

    def _config_flag(self, tokens: TokenConsumer) -> None:
        flag = tokens.consume().value[1:]  # Remove #
        if flag == "compile":
            self.compiled = True
        elif flag == "nocompile":
            self.compiled = False
        elif flag == "align":
            self.align = True
        elif flag == "noalign":
            self.align = False

    def parse(self, data: str) -> None:
        data = self._remove_comments(data)
        tc = self._tokencollection()
        tokens = []
        
        while data:
            for pattern, callback in tc.tokens:
                match = re.match(pattern, data, re.MULTILINE)
                if match:
                    if callback:
                        token = callback(match, match.group(0))
                        tokens.append(token)
                    data = data[match.end():]
                    break
            else:
                raise ParserError(f"Unexpected token at: {data[:20]}")
                
        consumer = TokenConsumer(tokens)
        while consumer:
            token = consumer.next
            if not token:
                break
                
            if token.token == "CONFIG_FLAG":
                self._config_flag(consumer)
            elif token.token == "TYPE":
                if token.value in ("enum", "flag"):
                    self._enum(consumer)
                elif token.value == "typedef":
                    self._typedef(consumer)
                elif token.value in ("struct", "union"):
                    self._struct(consumer, register=True)
            elif token.token == "LOOKUP":
                self._lookup(consumer)
            elif token.token == "IDENTIFIER":
                self._constant(consumer)
            else:
                raise ParserError(f"Unexpected token: {token.token}")


class CStyleParser(Parser):
    """Definition parser for C-like structure syntax.

    Args:
        cs: An instance of cstruct
        compiled: Whether structs should be compiled or not.
    """

    def __init__(self, cs: cstruct, compiled: bool = True):
        self.compiled = compiled
        super().__init__(cs)

    def _constants(self, data: str) -> None:
        r = re.finditer(r"#define\s+(?P<name>[^\s]+)\s+(?P<value>[^\r\n]+)\s*\n", data)
        for t in r:
            d = t.groupdict()
            v = d["value"].rsplit("//")[0]

            try:
                v = ast.literal_eval(v)
            except (ValueError, SyntaxError):
                pass

            self.cstruct.consts[d["name"]] = v

    def _enums(self, data: str) -> None:
        r = re.finditer(
            r"(?P<enumtype>enum|flag)\s+(?P<name>[^\s:{]+)\s*(:\s*(?P<type>[^\s]+)\s*)?\{(?P<values>[^}]+)\}\s*;",
            data,
        )
        for t in r:
            d = t.groupdict()
            enumtype = d["enumtype"]

            nextval = 0
            if enumtype == "flag":
                nextval = 1

            values = {}
            for line in d["values"].split("\n"):
                line, _, _ = line.partition("//")
                for v in line.split(","):
                    key, _, val = v.partition("=")
                    key = key.strip()
                    val = val.strip()
                    if not key:
                        continue

                    val = nextval if not val else Expression(self.cstruct, val).evaluate()

                    if enumtype == "flag":
                        high_bit = val.bit_length() - 1
                        nextval = 2 ** (high_bit + 1)
                    else:
                        nextval = val + 1

                    values[key] = val

            if not d["type"]:
                d["type"] = "uint32"

            factory = self.cstruct._make_enum
            if enumtype == "flag":
                factory = self.cstruct._make_flag

            enum = factory(d["name"], self.cstruct.resolve(d["type"]), values)
            self.cstruct.add_type(enum.__name__, enum)

    def _structs(self, data: str) -> None:
        r = re.finditer(
            r"(#(?P<flags>(?:compile))\s+)?"
            r"((?P<typedef>typedef)\s+)?"
            r"(?P<type>[^\s]+)\s+"
            r"(?P<name>[^\s]+)?"
            r"(?P<fields>"
            r"\s*{[^}]+\}(?P<defs>\s+[^;\n]+)?"
            r")?\s*;",
            data,
        )
        for t in r:
            d = t.groupdict()

            if d["name"]:
                name = d["name"]
            elif d["defs"]:
                name = d["defs"].strip().split(",")[0].strip()
            else:
                raise ParserError("No name for struct")

            if d["type"] == "struct":
                data = self._parse_fields(d["fields"][1:-1].strip())
                st = self.cstruct._make_struct(name, data)
                if d["flags"] == "compile" or self.compiled:
                    st = compiler.compile(st)
            elif d["typedef"] == "typedef":
                st = d["type"]
            else:
                continue

            if d["name"]:
                self.cstruct.add_type(d["name"], st)

            if d["defs"]:
                for td in d["defs"].strip().split(","):
                    td = td.strip()
                    self.cstruct.add_type(td, st)

    def _parse_fields(self, data: str) -> None:
        fields = re.finditer(
            r"(?P<type>[^\s]+)\s+(?P<name>[^\s\[:]+)(:(?P<bits>\d+))?(\[(?P<count>[^;\n]*)\])?;",
            data,
        )

        result = []
        for f in fields:
            d = f.groupdict()
            if d["type"].startswith("//"):
                continue

            type_ = self.cstruct.resolve(d["type"])

            d["name"] = d["name"].replace("(", "").replace(")", "")

            # Maybe reimplement lazy type references later
            # _type = TypeReference(self, d['type'])
            if d["count"] is not None:
                if d["count"] == "":
                    count = None
                else:
                    count = Expression(self.cstruct, d["count"])
                    try:
                        count = count.evaluate()
                    except Exception:
                        pass

                type_ = self.cstruct._make_array(type_, count)

            if d["name"].startswith("*"):
                d["name"] = d["name"][1:]
                type_ = self.cstruct._make_pointer(type_)

            field = Field(d["name"], type_, int(d["bits"]) if d["bits"] else None)
            result.append(field)

        return result

    def _lookups(self, data: str, consts: dict[str, int]) -> None:
        r = re.finditer(r"\$(?P<name>[^\s]+) = ({[^}]+})\w*\n", data)

        for t in r:
            d = ast.literal_eval(t.group(2))
            self.cstruct.lookups[t.group(1)] = {self.cstruct.consts[k]: v for k, v in d.items()}

    def parse(self, data: str) -> None:
        self._constants(data)
        self._enums(data)
        self._structs(data)
        self._lookups(data, self.cstruct.consts)


class Token:
    __slots__ = ("match", "token", "value")

    def __init__(self, token: str, value: str, match: re.Match):
        self.token = token
        self.value = value
        self.match = match

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Token):
            other = other.token

        return self.token == other

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __repr__(self) -> str:
        return f"<Token.{self.token} value={self.value!r}>"


class TokenCollection:
    def __init__(self):
        self.tokens: list[Token] = []
        self.lookup: dict[str, str] = {}
        self.patterns: dict[str, re.Pattern] = {}

    def __getattr__(self, attr: str) -> str | Any:
        try:
            return self.lookup[attr]
        except AttributeError:
            pass

        return object.__getattribute__(self, attr)

    def add(self, regex: str, name: str | None) -> None:
        if name is None:
            self.tokens.append((regex, None))
        else:
            self.lookup[name] = name
            self.patterns[name] = re.compile(regex)
            self.tokens.append((regex, lambda s, t: Token(name, t, s.match)))


class TokenConsumer:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.flags = []
        self.previous = None

    def __contains__(self, token: Token) -> bool:
        return token in self.tokens

    def __len__(self) -> int:
        return len(self.tokens)

    def __repr__(self) -> str:
        return f"<TokenConsumer next={self.next!r}>"

    @property
    def next(self) -> Token:
        try:
            return self.tokens[0]
        except IndexError:
            return None

    def consume(self) -> Token:
        self.previous = self.tokens.pop(0)
        return self.previous

    def reset_flags(self) -> None:
        self.flags = []

    def eol(self) -> None:
        token = self.consume()
        if token.token != "EOL":
            raise ParserError(f"line {self._lineno(token)}: expected EOL")
