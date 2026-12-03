"""Put this add-on's tab first in the 3D View sidebar.

Blender orders the sidebar tabs by the order in which their panels were
registered and offers no setting for it. So the other sidebar panels are
registered again after ours, in their current order (Blender first, then the
add-ons in the order they were enabled). Panels keep their open/closed state
and their position inside their tab. Blender's own C panels (the Item tab)
cannot be re-registered and stay above."""

import bpy

from . import search


def _ordered_others(own):
    addons = [a.module for a in bpy.context.preferences.addons]
    rank = {m: i + 1 for i, m in enumerate(addons)}
    classes = [c for c in search.iter_panel_classes('VIEW_3D') if c not in own]

    def key(item):
        index, cls = item
        pkg = search.package_of(cls.__module__)
        return (0 if not pkg else rank.get(pkg, len(rank) + 1), index)

    ordered = [c for _i, c in sorted(enumerate(classes), key=key)]

    # Parents must be registered before their sub-panels.
    ids = {search.idname(c) for c in ordered}
    placed, pending, result = set(), {}, []

    def place(cls):
        result.append(cls)
        placed.add(search.idname(cls))
        for child in pending.pop(search.idname(cls), []):
            place(child)

    for cls in ordered:
        parent = getattr(cls, "bl_parent_id", "")
        if parent and parent in ids and parent not in placed:
            pending.setdefault(parent, []).append(cls)
        else:
            place(cls)
    for children in pending.values():
        result.extend(children)
    return result


def move_to_top(own_panels):
    """Returns the list of panels that could not be registered again."""
    others = _ordered_others(set(own_panels))
    failed = []
    for cls in reversed(others):          # sub-panels first
        try:
            bpy.utils.unregister_class(cls)
        except Exception as err:          # noqa: BLE001 - keep going for the others
            failed.append(f"{cls.__name__}: {err}")
    for cls in others:                    # parents first
        try:
            bpy.utils.register_class(cls)
        except Exception as err:          # noqa: BLE001
            failed.append(f"{cls.__name__}: {err}")
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()
    if failed:
        print("Sidebar Tab Search: could not re-register:", *failed, sep="\n  ")
    return failed
