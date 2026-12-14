"""Runs at editor startup: the testing tools (#168: the overlay and fast travel in Play, D168.1), and a Vuckfield menu:
the joined world (if built) and one entry per region."""
import os

import unreal

import vuckfield_ue
from vuckfield_ue import devtools


def _register_menu():
    menus = unreal.ToolMenus.get()
    main = menus.find_menu("LevelEditor.MainMenu")
    if main is None:
        unreal.log_warning("Vuckfield: main menu not found; run "
                           "'import vuckfield_ue; vuckfield_ue.build_level(\"<region>\")' in the Python console")
        return
    sub = main.add_sub_menu("Vuckfield", "Vuckfield", "Vuckfield", "Vuckfield")
    if os.path.exists(os.path.join(vuckfield_ue._repo_root(), "build", "world", "manifest.json")):
        entry = unreal.ToolMenuEntry(name="Build_world", type=unreal.MultiBlockType.MENU_ENTRY)
        entry.set_label("Build world: every region joined (L_uckfield)")
        entry.set_tool_tip("Place every region of world.json at its offset in one level; Play starts there")
        entry.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "",
                                 "import vuckfield_ue; vuckfield_ue.build_world()")
        sub.add_menu_entry("World", entry)
    for region_id in vuckfield_ue.available_regions():
        entry = unreal.ToolMenuEntry(name=f"Build_{region_id}", type=unreal.MultiBlockType.MENU_ENTRY)
        entry.set_label(f"Build level: {region_id}")
        entry.set_tool_tip(f"Import build/regions/{region_id} and (re)build its level")
        entry.set_string_command(
            unreal.ToolMenuStringCommandType.PYTHON, "",
            f"import vuckfield_ue; vuckfield_ue.build_level('{region_id}')")
        sub.add_menu_entry("Regions", entry)
    menus.refresh_all_widgets()


devtools.install()  # first: the editor's Standalone Game (-game) has no menus to register
if unreal.is_editor():
    _register_menu()
