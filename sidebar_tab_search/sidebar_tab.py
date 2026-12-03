import bpy

DEFAULT_TAB = "Search"
PANELS = []                     # filled by the add-on's __init__ (parents before sub-panels)
ON_CHANGE = []                  # callbacks run after the user changed the tab


def _prefs():
    addon = bpy.context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def current_tab():
    p = _prefs()
    return (p.sidebar_tab.strip() if p else "") or DEFAULT_TAB


def apply_tab(tab=None):
    """Move every panel in PANELS (parents first, then sub-panels) to `tab`.
    Registered panels are unregistered children-first and registered again
    parents-first, so sub-panels never lose their parent."""
    tab = (tab or current_tab()).strip() or DEFAULT_TAB
    registered = [cls for cls in PANELS if getattr(cls, "is_registered", False)]
    for cls in reversed(registered):
        bpy.utils.unregister_class(cls)
    for cls in PANELS:
        cls.bl_category = tab
    for cls in registered:
        bpy.utils.register_class(cls)


def _update(self, context):
    apply_tab(self.sidebar_tab)
    for callback in ON_CHANGE:
        callback()


def _update_top(self, context):
    if self.keep_on_top:
        for callback in ON_CHANGE:
            callback()


class SidebarTabPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    sidebar_tab: bpy.props.StringProperty(
        name="Sidebar Tab",
        description="Tab of the 3D View sidebar (N) where the panel appears. Type the "
                    "name of an existing tab (Item, Tool, Animation...) to put it there",
        default=DEFAULT_TAB,
        update=_update)

    keep_on_top: bpy.props.BoolProperty(
        name="Keep the Tab at the Top",
        description="Put this tab first in the sidebar (only Blender's built-in Item tab "
                    "stays above it)",
        default=True,
        update=_update_top)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "sidebar_tab")
        col = layout.column(align=True)
        col.label(text="Type an existing tab name (Item, Tool, Animation...) to move the "
                       "panel into it.", icon='INFO')
        col.label(text="Right-click the field > Reset to Default Value to bring back its "
                       "own tab.")
        layout.prop(self, "keep_on_top")
        layout.label(text="Shortcut: Ctrl+Shift+F in the 3D View (editable in Keymap).",
                     icon='EVENT_F')
