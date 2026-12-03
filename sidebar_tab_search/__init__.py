"""Sidebar Tab Search: find a sidebar tab, or an add-on inside a tab, and jump to it."""

import bpy

from . import panel_state, search, sidebar_tab, tab_order


# ---------------------------------------------------------------- operators

def jump(context, tab, addon="", panel=""):
    """Open `tab`; for an add-on or a panel, also open its panels and close
    the other panels of the tab."""
    area = search.target_area(context)
    if not search.open_tab(area, tab):
        return False
    if addon or panel:
        _tabs, entries = search.build_index(context, area, skip=set(PANEL_CLASSES))
        open_ids, close_ids, children = search.panels_to_toggle(entries, tab, addon, panel)
        if open_ids:
            panel_state.apply_later(area, open_ids, close_ids, children)
    return True


_enum_cache = []   # keeps the enum strings alive (Blender requirement for dynamic enums)
SEP = "\x1f"


def _search_items(self, context):
    area = search.target_area(context)
    items = []
    if area is not None:
        tabs, entries = search.build_index(context, area)
        by_tab = search.addons_by_tab(entries)
        for tab in tabs:
            items.append((f"T{SEP}{tab}", tab, f"Open the {tab} tab", 'MENU_PANEL'))
            for addon in by_tab.get(tab, []):
                icon = 'BLENDER' if addon == "Blender" else 'PLUGIN'
                items.append((f"A{SEP}{tab}{SEP}{addon}", f"{addon}   ·   {tab}",
                              f"{addon}, in the {tab} tab", icon))
        for e in entries:
            if e.label and e.label != e.addon:
                items.append((f"P{SEP}{e.tab}{SEP}{e.idname}",
                              f"{e.label}   ·   {e.addon}   ·   {e.tab}",
                              f"Panel '{e.label}' of {e.addon}, in the {e.tab} tab", 'DOT'))
    if not items:
        items.append(("NONE", "(no tab)", "", 'NONE'))
    _enum_cache[:] = [(ident, name, desc, icon, i) for i, (ident, name, desc, icon)
                      in enumerate(items)]
    return _enum_cache


class SIDEBARTABSEARCH_OT_search(bpy.types.Operator):
    """Search the sidebar tabs, the add-ons inside them and their panels"""
    bl_idname = "wm.sidebar_tab_search"
    bl_label = "Search Sidebar Tabs"
    bl_property = "item"

    item: bpy.props.EnumProperty(name="Tab", items=_search_items)

    @classmethod
    def poll(cls, context):
        return search.target_area(context) is not None

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        parts = self.item.split(SEP)
        if len(parts) < 2:
            return {'CANCELLED'}
        kind, tab = parts[0], parts[1]
        extra = parts[2] if len(parts) > 2 else ""
        if not jump(context, tab, addon=extra if kind == "A" else "",
                    panel=extra if kind == "P" else ""):
            self.report({'WARNING'}, f"Tab '{tab}' not found")
            return {'CANCELLED'}
        return {'FINISHED'}


class SIDEBARTABSEARCH_OT_goto(bpy.types.Operator):
    """Open this sidebar tab"""
    bl_idname = "wm.sidebar_tab_goto"
    bl_label = "Open Sidebar Tab"
    bl_options = {'INTERNAL'}

    tab: bpy.props.StringProperty(name="Tab")
    addon: bpy.props.StringProperty(name="Add-on")
    panel: bpy.props.StringProperty(name="Panel")

    @classmethod
    def description(cls, context, props):
        if props.panel or props.addon:
            return "Open this tab, unfold this add-on and fold the others"
        return "Open this tab"

    def execute(self, context):
        context.window_manager.sidebar_tab_filter = ""
        if not jump(context, self.tab, self.addon, self.panel):
            self.report({'WARNING'}, f"Tab '{self.tab}' not found")
            return {'CANCELLED'}
        return {'FINISHED'}


# ---------------------------------------------------------------- UI

def _goto(layout, tab, text, icon, addon="", panel="", emboss=True):
    op = layout.operator(SIDEBARTABSEARCH_OT_goto.bl_idname, text=text, icon=icon,
                         emboss=emboss)
    op.tab, op.addon, op.panel = tab, addon, panel


class SIDEBARTABSEARCH_PT_panel(bpy.types.Panel):
    bl_label = "Search"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = sidebar_tab.DEFAULT_TAB
    bl_icon = 'VIEWZOOM'          # shown instead of the name with "Compact Tabs"
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager
        row = layout.row(align=True)
        row.scale_y = 1.2
        row.prop(wm, "sidebar_tab_filter", text="", icon='VIEWZOOM',
                 placeholder="Tab, add-on or panel")
        row.operator(SIDEBARTABSEARCH_OT_search.bl_idname, text="", icon='DOWNARROW_HLT')

        region = context.region
        current = region.active_panel_category if region else ""
        tabs, entries = search.build_index(context, context.area, skip=set(PANEL_CLASSES))
        tabs = [t for t in tabs if t != current]          # this tab itself is not useful

        query = wm.sidebar_tab_filter.strip()
        if query:
            groups = search.find(tabs, entries, query)
        else:
            by_tab = search.addons_by_tab(entries)
            groups = [(t, [(a, []) for a in by_tab.get(t, [])]) for t in tabs]

        if not groups:
            layout.label(text="No match", icon='INFO')
            return

        col = layout.column(align=True)
        for tab, addons in groups:
            col.separator(factor=0.6)
            _goto(col, tab, tab, 'MENU_PANEL')
            for addon, labels in addons:
                if addon == tab and not labels:
                    continue
                row = col.row(align=True)
                row.alignment = 'LEFT'
                row.separator(factor=2.0)
                _goto(row, tab, addon, 'BLENDER' if addon == "Blender" else 'PLUGIN',
                      addon=addon, emboss=False)
                for label, panel_id in labels:
                    row = col.row(align=True)
                    row.alignment = 'LEFT'
                    row.separator(factor=5.0)
                    _goto(row, tab, label, 'DOT', panel=panel_id, emboss=False)


def _view_menu(self, context):
    self.layout.separator()
    self.layout.operator(SIDEBARTABSEARCH_OT_search.bl_idname, icon='VIEWZOOM')


# ---------------------------------------------------------------- tab at the top

def _keep_on_top():
    prefs = sidebar_tab._prefs()
    if prefs is None or not prefs.keep_on_top:
        return
    tab_order.move_to_top(PANEL_CLASSES)


def _deferred_keep_on_top():
    _keep_on_top()
    return None                    # run once


# ---------------------------------------------------------------- register

CLASSES = (SIDEBARTABSEARCH_OT_search, SIDEBARTABSEARCH_OT_goto)
PANEL_CLASSES = [SIDEBARTABSEARCH_PT_panel]
_keymaps = []


def register():
    bpy.utils.register_class(sidebar_tab.SidebarTabPreferences)
    prefs = sidebar_tab._prefs()
    if prefs is not None and prefs.sidebar_tab == "Tab Search":     # 1.0 default
        prefs.property_unset("sidebar_tab")
    sidebar_tab.PANELS[:] = PANEL_CLASSES
    sidebar_tab.ON_CHANGE[:] = [_keep_on_top]
    sidebar_tab.apply_tab()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for cls in PANEL_CLASSES:
        bpy.utils.register_class(cls)

    bpy.types.WindowManager.sidebar_tab_filter = bpy.props.StringProperty(
        name="Search",
        description="Type part of a tab, add-on or panel name, then click a result",
        options={'TEXTEDIT_UPDATE', 'SKIP_SAVE'})
    bpy.types.VIEW3D_MT_view.append(_view_menu)

    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="3D View", space_type='VIEW_3D')
        kmi = km.keymap_items.new(SIDEBARTABSEARCH_OT_search.bl_idname,
                                  'F', 'PRESS', ctrl=True, shift=True)
        _keymaps.append((km, kmi))

    # After the other add-ons are loaded (at startup they may come after this one).
    bpy.app.timers.register(_deferred_keep_on_top, first_interval=0.5)


def unregister():
    if bpy.app.timers.is_registered(_deferred_keep_on_top):
        bpy.app.timers.unregister(_deferred_keep_on_top)
    for km, kmi in _keymaps:
        km.keymap_items.remove(kmi)
    _keymaps.clear()
    bpy.types.VIEW3D_MT_view.remove(_view_menu)
    del bpy.types.WindowManager.sidebar_tab_filter
    for cls in reversed(PANEL_CLASSES):
        bpy.utils.unregister_class(cls)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    sidebar_tab.ON_CHANGE.clear()
    bpy.utils.unregister_class(sidebar_tab.SidebarTabPreferences)
