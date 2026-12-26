// Registers the client's node classes with Godot.
#include <gdextension_interface.h>

#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/godot.hpp>

#include "battle_transition_overlay.hpp"
#include "character_model.hpp"
#include "dialogue_box.hpp"
#include "game_session.hpp"
#include "game_window.hpp"
#include "gba_screen.hpp"
#include "debug_panel.hpp"
#include "state_list.hpp"
#include "hud.hpp"
#include "list_menu.hpp"
#include "main.hpp"
#include "map_renderer.hpp"
#include "field_move_banner.hpp"
#include "map_name_popup.hpp"
#include "map_view_2d.hpp"
#include "save_info_window.hpp"
#include "start_menu.hpp"
#include "rom_launcher.hpp"
#include "touch_controls.hpp"
#include "world_view_3d.hpp"

using namespace godot;

namespace {

void initialize(ModuleInitializationLevel level) {
    if (level != MODULE_INITIALIZATION_LEVEL_SCENE) return;
    GDREGISTER_RUNTIME_CLASS(gba3d::GameSession);
    GDREGISTER_RUNTIME_CLASS(gba3d::MapView2D);
    GDREGISTER_RUNTIME_CLASS(gba3d::GbaScreen);
    GDREGISTER_RUNTIME_CLASS(gba3d::Hud);
    GDREGISTER_RUNTIME_CLASS(gba3d::StateList);
    GDREGISTER_RUNTIME_CLASS(gba3d::DebugPanel);
    GDREGISTER_RUNTIME_CLASS(gba3d::DebugStats);
    GDREGISTER_RUNTIME_CLASS(gba3d::TileInspector);
    GDREGISTER_RUNTIME_CLASS(gba3d::LayerLegend);
    GDREGISTER_RUNTIME_CLASS(gba3d::GbaTileOverlay);
    GDREGISTER_RUNTIME_CLASS(gba3d::GameWindow);
    GDREGISTER_RUNTIME_CLASS(gba3d::DialogueBox);
    GDREGISTER_RUNTIME_CLASS(gba3d::StartMenu);
    GDREGISTER_RUNTIME_CLASS(gba3d::ListMenu);
    GDREGISTER_RUNTIME_CLASS(gba3d::SaveInfoWindow);
    GDREGISTER_RUNTIME_CLASS(gba3d::MapNamePopup);
    GDREGISTER_RUNTIME_CLASS(gba3d::FieldMoveBanner);
    GDREGISTER_RUNTIME_CLASS(gba3d::BattleTransitionOverlay);
    GDREGISTER_RUNTIME_CLASS(gba3d::CharacterModel);
    GDREGISTER_RUNTIME_CLASS(gba3d::WorldView3D);
    GDREGISTER_RUNTIME_CLASS(gba3d::TouchControls);
    GDREGISTER_RUNTIME_CLASS(gba3d::RomLauncher);
    GDREGISTER_RUNTIME_CLASS(gba3d::MapRenderer);
    GDREGISTER_RUNTIME_CLASS(gba3d::Gba3dMain);
}

void uninitialize(ModuleInitializationLevel level) {
    if (level == MODULE_INITIALIZATION_LEVEL_SCENE) gba3d::CharacterModel::release_scenes();
}

}  // namespace

extern "C" GDExtensionBool GDE_EXPORT gba3d_client_init(GDExtensionInterfaceGetProcAddress get_proc_address,
                                                        GDExtensionClassLibraryPtr library,
                                                        GDExtensionInitialization* init) {
    GDExtensionBinding::InitObject obj(get_proc_address, library, init);
    obj.register_initializer(initialize);
    obj.register_terminator(uninitialize);
    obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
    return obj.init();
}
