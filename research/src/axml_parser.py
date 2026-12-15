#!/usr/bin/env python3
"""Decode a binary Android XML (AXML) file into readable XML. Stdlib only.

Node layout (offsets relative to node start; header is 8 bytes):
  all nodes: u16 type, u16 headerSize, u32 size
  +8  u32 lineNumber
  +12 u32 comment (string index or -1)
  START_ELEMENT (0x0102):
  +16 u32 ns (string index or -1)
  +20 u32 name (string index)
  +24 u16 attributeStart (offset from node start to first attribute)
  +26 u16 attributeSize (extent of one attribute, 20)
  +28 u16 attributeCount
  +30 u16 idIndex, +32 classIndex, +34 styleIndex
  attribute record (20 B): ns(4) name(4) rawValue(4) Res_value{size(2) res0(1)
      dataType(1) data(4)}; for dataType 0x03 the value is strings[data]
  END_ELEMENT (0x0103): ns(+16), name(+20)
  TEXT (0x0104): ns(+16), name(+20), data(+24) string index
  NAMESPACE_START/END (0x0100/0x0101): ns(+16) prefix, name(+20) uri
  0x0180 = resource-map chunk that precedes the nodes; skipped by size.
"""
import struct
import sys

RES_STRING_POOL_TYPE = 0x0001
RES_XML_TYPE = 0x0003
RES_XML_RESOURCE_MAP_TYPE = 0x0180
RES_XML_START_NAMESPACE_TYPE = 0x0100
RES_XML_END_NAMESPACE_TYPE = 0x0101
RES_XML_START_ELEMENT_TYPE = 0x0102
RES_XML_END_ELEMENT_TYPE = 0x0103
RES_XML_TEXT_TYPE = 0x0104

TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_HEX = 0x11
TYPE_INT_BOOLEAN = 0x12


def u16(data, off):
    return struct.unpack_from('<H', data, off)[0]


def u32(data, off):
    return struct.unpack_from('<I', data, off)[0]


class AxmlDecoder:
    def __init__(self, data: bytes):
        self.data = data

    def decode(self) -> str:
        if len(self.data) < 8 or u16(self.data, 0) != RES_XML_TYPE:
            raise ValueError('not an AXML file (bad magic)')
        pool_off = self._find_string_pool()
        self.strings = self._parse_string_pool(pool_off)
        tree_off = pool_off + u32(self.data, pool_off + 4)
        lines = []
        self._walk(tree_off, lines)
        return '\n'.join(lines)

    def _find_string_pool(self):
        data = self.data
        for off in range(0, len(data) - 4, 4):
            if u16(data, off) == RES_STRING_POOL_TYPE:
                hdr = u16(data, off + 2)
                sz = u32(data, off + 4)
                if hdr == 28 and 0 < sz <= len(data) - off:
                    return off
        raise ValueError('no string pool found')

    def _parse_string_pool(self, pool_off):
        data = self.data
        count = u32(data, pool_off + 8)
        flags = u32(data, pool_off + 16)
        self.pool_utf8 = bool(flags & 0x100)
        strings_start = u32(data, pool_off + 20)
        table_base = pool_off + 28
        str_data_base = pool_off + strings_start
        strings = []
        for i in range(count):
            rel = u32(data, table_base + i * 4)
            strings.append(self._read_utf8(str_data_base + rel) if self.pool_utf8
                           else self._read_utf16(str_data_base + rel))
        return strings

    def _read_utf8(self, pos):
        """UTF-8 pool string: variable-length char count, then byte count,
        then UTF-8 bytes (no terminator inside the length)."""
        data = self.data

        def read_len(p):
            b = data[p]
            if b & 0x80:
                return ((b & 0x7F) << 8) | data[p + 1], p + 2
            return b, p + 1

        _, pos = read_len(pos)          # char count (unused)
        nbytes, pos = read_len(pos)     # byte count
        return data[pos:pos + nbytes].decode('utf-8', errors='replace')

    def _read_utf16(self, pos):
        """UTF-16LE string: u16 char count (high bit set -> second u16 word),
        then that many UTF-16LE code units, then a 0x0000 terminator."""
        data = self.data
        if pos < 0 or pos >= len(data) - 2:
            return ''
        n = u16(data, pos)
        if n & 0x8000:
            n = ((n & 0x7FFF) << 16) | u16(data, pos + 2)
            pos += 4
        else:
            pos += 2
        raw = data[pos:pos + n * 2]
        return raw.decode('utf-16-le', errors='replace')

    def _s(self, idx):
        if idx == 0xFFFFFFFF:
            return None
        return self.strings[idx] if 0 <= idx < len(self.strings) else f'#{idx}'

    def _value(self, off):
        """Decode the Res_value located at off (size u16, res0 u8, dataType u8, data u32)."""
        data = self.data
        dtype = data[off + 3]
        vdata = u32(data, off + 4)
        if dtype == TYPE_STRING:
            return self._s(vdata) or ''
        if dtype == TYPE_INT_DEC:
            return str(vdata)
        if dtype == TYPE_INT_HEX:
            return f'0x{vdata:08x}'
        if dtype == TYPE_INT_BOOLEAN:
            return 'true' if vdata else 'false'
        return f'<type=0x{dtype:02x} data=0x{vdata:08x}>'

    def _walk(self, pos, lines):
        data = self.data
        depth = 0
        while pos + 8 <= len(data):
            ntype = u16(data, pos)
            size = u32(data, pos + 4)
            if size < 8 or pos + size > len(data):
                break
            if ntype == RES_XML_RESOURCE_MAP_TYPE:
                pos += size
                continue
            line_no = u32(data, pos + 8)
            if ntype == RES_XML_START_ELEMENT_TYPE:
                ns = self._s(u32(data, pos + 16))
                name = self._s(u32(data, pos + 20)) or ''
                # attributeStart is relative to the attrExt struct at pos+16
                attr_start = u16(data, pos + 24)
                attr_size = u16(data, pos + 26)
                attr_count = u16(data, pos + 28)
                tag = f'{ns}:{name}' if ns else name
                attrs = []
                base = pos + 16 + attr_start
                for i in range(attr_count):
                    a = base + i * attr_size
                    aname = self._s(u32(data, a + 4)) or ''
                    # rawValue may be -1; typed value is authoritative
                    raw_idx = u32(data, a + 8)
                    vsize = u16(data, a + 12)
                    if vsize >= 8:
                        val = self._value(a + 12)
                    elif raw_idx != 0xFFFFFFFF:
                        val = self._s(raw_idx) or ''
                    else:
                        val = ''
                    attrs.append((aname, val))
                attr_str = ''.join(f' {k}="{v}"' for k, v in attrs)
                lines.append(f'{"  " * depth}<{tag}{attr_str}>')
                depth += 1
            elif ntype == RES_XML_END_ELEMENT_TYPE:
                depth -= 1
                ns = self._s(u32(data, pos + 16))
                name = self._s(u32(data, pos + 20)) or ''
                tag = f'{ns}:{name}' if ns else name
                lines.append(f'{"  " * depth}</{tag}>')
            elif ntype == RES_XML_TEXT_TYPE:
                text = self._s(u32(data, pos + 16))
                if text:
                    lines.append(f'{"  " * depth}{text}')
            elif ntype in (RES_XML_START_NAMESPACE_TYPE, RES_XML_END_NAMESPACE_TYPE):
                pass  # xmlns declarations are implicit in the tags
            pos += size


def main():
    if len(sys.argv) < 2:
        print(f'usage: {sys.argv[0]} <file.axml> [output.xml]', file=sys.stderr)
        sys.exit(1)
    with open(sys.argv[1], 'rb') as f:
        data = f.read()
    xml = AxmlDecoder(data).decode()
    if len(sys.argv) > 2:
        with open(sys.argv[2], 'w', encoding='utf-8') as f:
            f.write(xml + '\n')
        print(f'wrote {sys.argv[2]}')
    else:
        print(xml)


if __name__ == '__main__':
    main()
