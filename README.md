# Sidebar Tab Search

A Blender add-on that adds a search to the 3D View sidebar (N panel). Type a few letters to find a tab, an add-on or a panel, and go straight to it.

Useful when you have lots of add-ons and the sidebar tabs end up as a column of cryptic two-letter "Compact Tabs".

## Features

- **Its own tab at the top of the sidebar**, shown as a magnifying glass with Compact Tabs.
- **A list of every tab and the add-ons inside it.** One tab often holds several add-ons, and the list shows them all.
- **Live search** on tab names, add-on names and panel titles:
  - word starts: `onion` finds *B Onion Skin*
  - initials: `bdp` finds *Bone Dynamics Pro*
  - several words: `mot pa` finds *Motion Path*
- **Click an add-on** to open its tab, unfold its panels and fold the other panels of that tab. Click a panel title to open that panel.
- **Ctrl+Shift+F** in the 3D View (also in *View › Search Sidebar Tabs*) opens a quick search popup: type, press Enter, and you are there.

## Install

Requires Blender 4.2 or later. Tested on Blender 5.2.

1. Download `sidebar_tab_search-<version>.zip` from the [Releases](https://github.com/Salmonart/sidebar-tab-search/releases) page.
2. In Blender: *Edit › Preferences › Get Extensions*, then the menu at the top right › *Install from Disk…*, and pick the zip.

To build the zip yourself, zip the `sidebar_tab_search` folder (with the folder at the top level of the zip), or run:

```
blender --command extension build --source-dir sidebar_tab_search
```

## Preferences

- **Sidebar Tab**: rename the tab, or type the name of an existing tab (Tool, View, Animation…) to put the search panel there.
- **Keep the Tab at the Top**: on by default.
- The shortcut can be changed in *Preferences › Keymap*.

## How it works, and limits

Blender's Python API does not cover everything this add-on does, so it uses a few workarounds:

- **Tab order.** Blender orders sidebar tabs by panel registration order. To come first, the add-on registers the other sidebar panels again after its own, keeping their order and open/closed state. Blender's built-in **Item** tab is defined in C and always stays above. Turn off *Keep the Tab at the Top* if you prefer not to touch the order.
- **Folding and unfolding panels.** No Python API exists for this. The add-on changes the panel's open/closed flag in memory. It finds the field offsets in the structure description (SDNA) that Blender writes into every .blend file, so they always match the running Blender. If anything looks wrong, folding switches itself off and clicks only change the tab.
- Only the 3D View sidebar is indexed.
- The add-on cannot scroll to a panel. Once the other panels are folded, the one you picked is easy to spot.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).
