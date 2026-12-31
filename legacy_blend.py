"""Read the NLA set-up of rigs straight from a legacy (Blender 2.7x, 64-bit little-endian, uncompressed) .blend.

Blender 3.x+ turns proxies into library overrides while it loads a file, before any Python runs. When the
linked armature has NLA tracks of its own (the Papillon butterfly), the proxy's own tracks are dropped in favour
of the library's. convert.py uses this reader to recover the authored tracks from the source file. Pure Python,
no Blender needed; it reads only what it needs (object names, AnimData, NLA tracks and strips).
"""
import re
import struct
from collections import defaultdict

TRACK_MUTED = 1 << 2
STRIP_USR_INFLUENCE, STRIP_REVERSE, STRIP_MUTED = 1 << 5, 1 << 11, 1 << 12
BLEND = {0: 'REPLACE', 1: 'ADD', 2: 'SUBTRACT', 3: 'MULTIPLY', 4: 'COMBINE'}
EXTEND = {0: 'HOLD', 1: 'HOLD_FORWARD', 2: 'NOTHING'}


class LegacyBlend:
    def __init__(self, path):
        d = self.data = open(path, 'rb').read()
        if d[:7] != b'BLENDER' or d[7:9] != b'-v':
            raise ValueError('%s: not a legacy 64-bit little-endian .blend' % path)
        self.blocks, off = [], 12
        while off < len(d):
            code = d[off:off + 4]
            length, old, sdna, nr = struct.unpack_from('<iQii', d, off + 4)
            self.blocks.append((code, old, sdna, off + 24, length))
            off += 24 + length
            if code == b'ENDB':
                break
        self.at = defaultdict(list)
        for b in self.blocks:
            self.at[b[1]].append(b)
        self._dna(next(b[3] for b in self.blocks if b[0] == b'DNA1'))

    def _dna(self, o):
        d = self.data
        def strings(o):
            n, = struct.unpack_from('<i', d, o + 4)
            o, out = o + 8, []
            for _ in range(n):
                e = d.index(b'\0', o)
                out.append(d[o:e].decode())
                o = e + 1
            return out, (o + 3) & ~3
        names, o = strings(o + 4)
        types, o = strings(o)
        tlen = struct.unpack_from('<%dh' % len(types), d, o + 4)
        o = (o + 4 + 2 * len(types) + 3) & ~3
        n, = struct.unpack_from('<i', d, o + 4)
        o += 8
        self.structs = {}
        for _ in range(n):
            t, nf = struct.unpack_from('<hh', d, o)
            o += 4
            fields, off = {}, 0
            for k in range(nf):
                ft, fn = struct.unpack_from('<hh', d, o + 4 * k)
                name = names[fn]
                count = 1
                for m in re.findall(r'\[(\d+)\]', name):
                    count *= int(m)
                size = 8 * count if ('*' in name or '(' in name) else tlen[ft] * count
                fields[re.sub(r'[\*\[\]\(\)0-9]', '', name)] = (off, types[ft])
                off += size
            o += 4 * nf
            self.structs[types[t]] = fields

    def addr(self, stype, base, path):
        for part in path.split('.'):
            off, stype = self.structs[stype][part]
            base += off
        return base

    def ptr(self, a):
        return struct.unpack_from('<Q', self.data, a)[0]

    def val(self, stype, base, path, fmt):
        return struct.unpack_from(fmt, self.data, self.addr(stype, base, path))[0]

    def string(self, a, n=64):
        return self.data[a:a + n].split(b'\0')[0].decode('utf-8', 'replace')

    def id_of(self, pointer):
        """(name without prefix, library path or None) of the ID block a pointer names, or None."""
        for code, old, sdna, off, length in self.at.get(pointer, []):
            if length < 100:
                continue
            name = self.string(self.addr('ID', off, 'name'), 66)
            if len(name) < 3 or not name[:2].isalpha():
                continue
            lib = self.ptr(self.addr('ID', off, 'lib'))
            lib_path = None
            if lib:
                lb = self.at[lib][0]
                lib_path = self.string(self.addr('Library', lb[3], 'name'), 1024).replace('\\', '/')
            return name[2:], lib_path
        return None

    def walk(self, a):
        while a and a in self.at:
            off = self.at[a][0][3]
            yield off
            a = self.ptr(off)

    def object_nla(self):
        """{object name: {action, tracks: [{name, mute, strips: [...]}, ...]}} for local objects with AnimData."""
        out = {}
        for code, old, sdna, off, length in self.blocks:
            if code[:2] != b'OB':
                continue
            if self.ptr(self.addr('Object', off, 'id.lib')):
                continue
            name = self.string(self.addr('Object', off, 'id.name'), 66)[2:]
            adt = self.ptr(self.addr('Object', off, 'adt'))
            if not adt:
                continue
            ab = self.at[adt][0][3]
            act = self.id_of(self.ptr(self.addr('AnimData', ab, 'action')))
            tracks = []
            for tb in self.walk(self.ptr(self.addr('AnimData', ab, 'nla_tracks.first'))):
                strips = []
                for sb in self.walk(self.ptr(self.addr('NlaTrack', tb, 'strips.first'))):
                    f = lambda fld: self.val('NlaStrip', sb, fld, '<f')
                    flag = self.val('NlaStrip', sb, 'flag', '<i')
                    strips.append(dict(
                        name=self.string(self.addr('NlaStrip', sb, 'name')),
                        action=self.id_of(self.ptr(self.addr('NlaStrip', sb, 'act'))),
                        start=f('start'), end=f('end'), actstart=f('actstart'), actend=f('actend'),
                        repeat=f('repeat'), scale=f('scale'), blendin=f('blendin'), blendout=f('blendout'),
                        influence=f('influence'), use_influence=bool(flag & STRIP_USR_INFLUENCE),
                        reverse=bool(flag & STRIP_REVERSE), mute=bool(flag & STRIP_MUTED),
                        blend=BLEND.get(self.val('NlaStrip', sb, 'blendmode', '<h'), 'REPLACE'),
                        extend=EXTEND.get(self.val('NlaStrip', sb, 'extendmode', '<h'), 'HOLD')))
                tracks.append(dict(name=self.string(self.addr('NlaTrack', tb, 'name')),
                                   mute=bool(self.val('NlaTrack', tb, 'flag', '<i') & TRACK_MUTED), strips=strips))
            out[name] = dict(action=act, tracks=tracks)
        return out
