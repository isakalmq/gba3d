# tools/test_launcher.sh creates a temporary desktop project and supplies a real ROM and save.
extends SceneTree

func _initialize():
    call_deferred("run")

func run():
    var args = OS.get_cmdline_user_args()
    var data = OS.get_environment("XDG_DATA_HOME")
    if args.size() != 3 or data != ProjectSettings.globalize_path("res://data") or not OS.get_user_data_dir().begins_with(data + "/"):
        quit(1)
        return
    var main = load("res://Main.tscn").instantiate()
    root.add_child(main)
    var launcher = main.get_node("RomLauncher")
    var save = args[2]
    var rom = args[1]
    var marker = "user://rom-1/active_save"
    match args[0]:
        "retry":
            launcher.call("_on_save_selected", save)
            launcher.call("_on_save_selected", rom) # An invalid replacement disarms the import.
            if launcher.get_children().any(func(child): return child is Button and child.visible and child.text == "Cancel save import"):
                quit(7)
                return
            launcher.call("_on_save_selected", save)
            launcher.call("_on_file_selected", save) # Wrong ROM, then the correct one.
            if not launcher.visible:
                quit(2)
                return
            DirAccess.make_dir_absolute("user://last_rom.tmp") # Force a failed commit.
            launcher.call("_on_file_selected", rom)
            await process_frame
            if not launcher.visible or main.has_node("Session"):
                quit(3)
                return
            DirAccess.remove_absolute("user://last_rom.tmp")
            launcher.call("_on_file_selected", rom)
        "reopen":
            # A damaged shortcut must not prevent picking the same ROM again.
            launcher.call("_on_file_selected", rom)
        "recover":
            var choices = launcher.get_children().filter(
                func(child): return child is Button and child.visible and child.text == "Recover import.sav"
            )
            if not launcher.visible or choices.size() != 1:
                quit(4)
                return
            choices[0].pressed.emit()
    if launcher.visible or not main.has_node("Session") or FileAccess.get_file_as_string(marker) != "1":
        quit(5)
        return
    if args[0] == "retry":
        if FileAccess.get_file_as_bytes("user://rom-1/import.sav") != FileAccess.get_file_as_bytes(save):
            quit(6)
            return
        FileAccess.open("user://last_rom", FileAccess.WRITE).close()
    elif args[0] == "reopen":
        FileAccess.open(marker, FileAccess.WRITE).close()
    print("Launcher passed ", args[0])
    quit()
