"""Open or close sidebar panels.

Blender has no Python API for a panel's open/closed state, so this reads the
region's panel list in memory. The field offsets are not hard-coded: they are
computed from the structure description (SDNA) that Blender writes into every
.blend file, so they always match the running Blender. If anything looks wrong
the feature switches itself off and the add-on only changes the tab."""

import ctypes
import os
import re
import struct
import tempfile

import bpy

PNL_CLOSED = 1 << 2
_layout = None          # dict of offsets, False when unavailable


def _read_sdna():
    fd, path = tempfile.mkstemp(suffix=".blend")
    os.close(fd)
    try:
        bpy.data.libraries.write(path, set(), compress=False)
        with open(path, "rb") as f:
            data = f.read()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass

    start = data.find(b"SDNANAME")
    if start < 0:
        return None

    def align(p):
        return start + ((p - start + 3) & ~3)

    def strings(p):
        count = struct.unpack_from("<i", data, p)[0]
        p += 4
        out = []
        for _ in range(count):
            end = data.index(b"\0", p)
            out.append(data[p:end].decode("latin-1"))
            p = end + 1
        return out, align(p)

    names, p = strings(start + 8)
    if data[p:p + 4] != b"TYPE":
        return None
    types, p = strings(p + 4)
    if data[p:p + 4] != b"TLEN":
        return None
    p += 4
    tlen = struct.unpack_from("<%dh" % len(types), data, p)
    p = align(p + 2 * len(types))
    if data[p:p + 4] != b"STRC":
        return None
    p += 4
    count = struct.unpack_from("<i", data, p)[0]
    p += 4
    structs = {}
    for _ in range(count):
        t, nfields = struct.unpack_from("<hh", data, p)
        p += 4
        fields = []
        for _f in range(nfields):
            ft, fn = struct.unpack_from("<hh", data, p)
            p += 4
            fields.append((ft, names[fn]))
        structs[types[t]] = (t, fields)

    ptr_size = ctypes.sizeof(ctypes.c_void_p)

    def offsets(sname):
        t, fields = structs[sname]
        off, out = 0, {}
        for ft, fname in fields:
            size = ptr_size if fname.startswith(("*", "(*")) else tlen[ft]
            for dim in re.findall(r"\[(\d+)\]", fname):
                size *= int(dim)
            out[re.sub(r"[\*\(\)]|\[.*", "", fname)] = (off, size)
            off += size
        if off != tlen[t]:
            raise ValueError(f"{sname}: computed size {off} != {tlen[t]}")
        return out

    region, panel = offsets("ARegion"), offsets("Panel")
    return {
        "region_panels": region["panels"][0],
        "next": panel["next"][0],
        "name": panel["panelname"][0],
        "name_len": panel["panelname"][1],
        "flag": panel["flag"][0],
        "flag_size": panel["flag"][1],
        "children": panel["children"][0],
    }


def _get_layout():
    global _layout
    if _layout is None:
        try:
            _layout = _read_sdna() or False
            if _layout and _layout["flag_size"] != 2:
                _layout = False
        except Exception as err:                 # noqa: BLE001
            print("Sidebar Tab Search: panel open/close disabled:", err)
            _layout = False
    return _layout or None


def _iter_list(first, lay):
    ptr, guard = first, 0
    while ptr and guard < 2000:
        name = ctypes.string_at(ptr + lay["name"], lay["name_len"]).split(b"\0")[0]
        yield ptr, name.decode("utf-8", "replace")
        ptr = ctypes.c_void_p.from_address(ptr + lay["next"]).value
        guard += 1


def _panels(region, lay):
    first = ctypes.c_void_p.from_address(region.as_pointer() + lay["region_panels"]).value
    return list(_iter_list(first, lay))


def _children(panel_ptr, lay):
    first = ctypes.c_void_p.from_address(panel_ptr + lay["children"]).value
    return list(_iter_list(first, lay))


def _set_closed(ptr, lay, closed):
    flag = ctypes.c_short.from_address(ptr + lay["flag"])
    flag.value = (flag.value | PNL_CLOSED) if closed else (flag.value & ~PNL_CLOSED)


def apply(region, open_ids, close_ids, open_children=()):
    """Open the top-level panels `open_ids` (and the sub-panels `open_children`
    inside them), close `close_ids`. Returns False when the panels to open are
    not created yet (tab never drawn) or the feature is unavailable."""
    lay = _get_layout()
    if lay is None or region is None:
        return False
    panels = _panels(region, lay)
    if not any(name in open_ids for _p, name in panels):
        return False
    for ptr, name in panels:
        if name in open_ids:
            _set_closed(ptr, lay, False)
            for child_ptr, child_name in _children(ptr, lay):
                if child_name in open_children:
                    _set_closed(child_ptr, lay, False)
        elif name in close_ids:
            _set_closed(ptr, lay, True)
    region.tag_redraw()
    return True


def apply_later(area, open_ids, close_ids, open_children=()):
    """Run apply() once the tab has been drawn (its panels exist only then)."""
    open_ids, close_ids = set(open_ids), set(close_ids) - set(open_ids)
    open_children = set(open_children)
    tries = [0]

    def run():
        try:
            region = next((r for r in area.regions if r.type == 'UI'), None)
            done = apply(region, open_ids, close_ids, open_children)
        except ReferenceError:                   # the area was closed meanwhile
            return None
        tries[0] += 1
        if done or tries[0] > 60 or _get_layout() is None:
            return None
        area.tag_redraw()
        return 0.05

    bpy.app.timers.register(run, first_interval=0.0)
