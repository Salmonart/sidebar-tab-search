"""Index of the sidebar: tabs, the add-ons inside each tab and their panels."""

import ast
import re
import sys

import addon_utils
import bpy


# ---------------------------------------------------------------- areas and tabs

def ui_region(area):
    if area is None:
        return None
    return next((r for r in area.regions if r.type == 'UI'), None)


def target_area(context):
    """The area the user works in if it has a sidebar, else the first 3D View."""
    if ui_region(context.area):
        return context.area
    screen = context.screen
    if screen:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                return area
    return None


def get_tabs(area):
    """Tabs currently shown in the sidebar of `area`, in display order.

    Blender does not expose this list directly, but assigning an unknown value
    to Region.active_panel_category raises an error listing the valid tabs
    (and changes nothing)."""
    region = ui_region(area)
    if region is None:
        return []
    try:
        region.active_panel_category = "\x01not-a-tab\x01"
    except TypeError as err:
        match = re.search(r"not found in (\(.*\))\s*$", str(err))
        if match:
            try:
                tabs = ast.literal_eval(match.group(1))
            except (ValueError, SyntaxError):
                tabs = None
            if isinstance(tabs, str):
                tabs = (tabs,)
            if tabs:
                return [t for t in tabs if t != "UNSUPPORTED"]
    # Fallback: categories of the registered panels.
    names = []
    for cls in iter_panel_classes(area.type):
        if not getattr(cls, "bl_parent_id", ""):
            cat = getattr(cls, "bl_category", "") or "Misc"
            if cat not in names:
                names.append(cat)
    return names


def open_tab(area, tab):
    region = ui_region(area)
    if region is None:
        return False
    space = area.spaces.active
    if hasattr(space, "show_region_ui") and not space.show_region_ui:
        space.show_region_ui = True
    try:
        region.active_panel_category = tab
    except TypeError:
        return False
    area.tag_redraw()
    return True


# ---------------------------------------------------------------- panels and add-ons

def iter_panel_classes(space_type):
    """Registered sidebar panel classes of an editor, oldest class first."""
    seen = set()
    stack = list(bpy.types.Panel.__subclasses__())
    while stack:
        cls = stack.pop(0)
        if cls in seen:
            continue
        seen.add(cls)
        stack.extend(cls.__subclasses__())
        if (getattr(cls, "is_registered", False)
                and getattr(cls, "bl_space_type", "") == space_type
                and getattr(cls, "bl_region_type", "") == 'UI'):
            yield cls


def idname(cls):
    return cls.bl_rna.identifier


def package_of(module_name):
    """'bl_ext.repo.pkg.sub' -> 'bl_ext.repo.pkg', 'rigify.ui' -> 'rigify',
    Blender's own UI -> ''."""
    parts = module_name.split(".")
    if parts[0] == "bl_ext":
        return ".".join(parts[:3])
    if parts[0].startswith("bl_") or parts[0] in {"bpy", "bpy_types", "builtins"}:
        return ""
    return parts[0]


_addon_names = {}


def addon_name(module_name):
    pkg = package_of(module_name)
    if not pkg:
        return "Blender"
    if pkg not in _addon_names:
        name = ""
        mod = sys.modules.get(pkg)
        if mod is not None:
            try:
                name = addon_utils.module_bl_info(mod).get("name", "")
            except Exception:
                name = ""
        if not name:
            name = pkg.split(".")[-1].replace("_", " ").strip().title()
        _addon_names[pkg] = name
    return _addon_names[pkg]


def _polls(cls, context):
    poll = getattr(cls, "poll", None)
    if poll is None:
        return True
    try:
        return bool(poll(context))
    except Exception:
        return True


class Entry:
    __slots__ = ("tab", "addon", "label", "idname", "root", "has_header")

    def __init__(self, tab, addon, label, idname, root, has_header):
        self.tab, self.addon, self.label = tab, addon, label
        self.idname, self.root, self.has_header = idname, root, has_header

    @property
    def is_child(self):
        return self.idname != self.root


def build_index(context, area, skip=()):
    """(tabs, entries): tabs in display order, one Entry per visible panel."""
    tabs = get_tabs(area)
    visible = set(tabs)
    classes = [c for c in iter_panel_classes(area.type) if c not in skip]
    by_id = {idname(c): c for c in classes}

    def root(cls):
        seen = set()
        while getattr(cls, "bl_parent_id", "") and cls not in seen:
            seen.add(cls)
            parent = by_id.get(cls.bl_parent_id)
            if parent is None:
                return None
            cls = parent
        return cls

    entries = []
    for cls in classes:
        top = root(cls)
        if top is None:
            continue
        tab = getattr(top, "bl_category", "") or "Misc"
        if tab not in visible or not _polls(cls, context):
            continue
        entries.append(Entry(tab, addon_name(cls.__module__), getattr(cls, "bl_label", "") or "",
                             idname(cls), idname(top),
                             'HIDE_HEADER' not in getattr(cls, "bl_options", set())))
    order = {t: i for i, t in enumerate(tabs)}
    entries.sort(key=lambda e: order[e.tab])          # stable: keeps panel order per tab
    return tabs, entries


def addons_by_tab(entries):
    """{tab: [add-on names in panel order]}"""
    out = {}
    for e in entries:
        names = out.setdefault(e.tab, [])
        if e.addon not in names:
            names.append(e.addon)
    return out


# ---------------------------------------------------------------- matching

_WORD_SPLIT = re.compile(r"[\W_]+")


def _token_score(token, text):
    """Lower is better, None when `token` does not match `text`."""
    t = text.lower()
    if not t:
        return None
    if t == token:
        return 0
    if t.startswith(token):
        return 1
    words = [w for w in _WORD_SPLIT.split(t) if w]
    if any(w.startswith(token) for w in words):
        return 2
    if len(token) > 1 and "".join(w[0] for w in words).startswith(token):
        return 3                                     # initials: "bdp" -> "Bone Dynamics Pro"
    if len(token) > 2 and token in t:
        return 4
    return None


def _score(tokens, fields):
    """Every token must match one of the fields. Sum of the best scores."""
    total = 0
    for token in tokens:
        best = min((s for s in (_token_score(token, f) for f in fields) if s is not None),
                   default=None)
        if best is None:
            return None
        total += best
    return total


def tokens_of(query):
    return [t for t in query.lower().split() if t]


def find(tabs, entries, query):
    """Results grouped by tab, best first: [(tab, [(addon, [(label, idname)])])].

    A query matching the tab name lists all its add-ons, one matching an add-on
    lists that add-on, and one matching only a panel title lists that panel."""
    tokens = tokens_of(query)
    groups = {}           # tab -> {"score": int, "addons": {addon: [labels]}}
    for e in entries:
        s_tab = _score(tokens, [e.tab])
        s_addon = _score(tokens, [e.tab, e.addon])
        s_label = _score(tokens, [e.tab, e.addon, e.label])
        if s_label is None:
            continue
        g = groups.setdefault(e.tab, {"score": 99, "addons": {}})
        labels = g["addons"].setdefault(e.addon, [])
        if s_tab is not None:
            g["score"] = min(g["score"], s_tab)
        elif s_addon is not None:
            g["score"] = min(g["score"], s_addon)
        else:
            g["score"] = min(g["score"], s_label + 1)
            if e.label and e.label != e.addon and all(e.label != l for l, _i in labels):
                labels.append((e.label, e.idname))
    order = {t: i for i, t in enumerate(tabs)}
    ranked = sorted(groups.items(), key=lambda kv: (kv[1]["score"], order.get(kv[0], 0)))
    return [(tab, list(g["addons"].items())) for tab, g in ranked]


def panels_to_toggle(entries, tab, addon="", panel=""):
    """(open_ids, close_ids, open_children) for a click on an add-on or a panel.
    Only panels with a header, that this add-on knows, are touched."""
    in_tab = [e for e in entries if e.tab == tab and e.has_header]
    if panel:
        target = next((e for e in in_tab if e.idname == panel), None)
        if target is None:
            return set(), set(), set()
        open_ids = {target.root}
        children = {target.idname} if target.is_child else set()
    elif addon:
        open_ids = {e.idname for e in in_tab if e.addon == addon and not e.is_child}
        children = set()
    else:
        return set(), set(), set()
    close_ids = {e.idname for e in in_tab if not e.is_child} - open_ids
    return open_ids, close_ids, children
