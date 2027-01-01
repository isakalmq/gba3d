# Running in a browser

The client runs in a browser through Godot's web export. It is the same C++ client and
bridge, built with Emscripten as a GDExtension side module, with mGBA's core built from
source and linked in. The player brings their own ROM: it is picked on a start screen
(or dropped on the page) and kept in the browser, never uploaded or shipped.

Status: it works. The exported page loads the extension, takes the ROM from the file
dialog, and plays the game in the 3D view; an in-game save survives a reload, and the page
offers "Continue" with the stored ROM.

There is no command line in a browser, so the page plays with the defaults: the 3D view in
the portrait layout (view over the GBA screen) without the minimap. A wide window shows the
portrait column centred; F3, F4 and F2 switch the view, the layout and the minimap.

## Build

```bash
# Emscripten 4.0.20: the version Godot 4.7.2's web templates are built with (it must match)
git clone https://github.com/emscripten-core/emsdk && emsdk/emsdk install 4.0.20 && emsdk/emsdk activate 4.0.20
source emsdk/emsdk_env.sh
make web GODOT=godot        # build/web-client, then the export into build/web
cd build/web && python3 -m http.server 8060    # open http://localhost:8060
```

`make web` needs Godot 4.7.2's export templates installed (Editor > Manage Export
Templates, or unzip the `templates/web*` files of `Godot_v4.7.2-stable_export_templates.tpz`
into `~/.local/share/godot/export_templates/4.7.2.stable`) and the assets imported
(`make godot`). `make web-client` alone builds `godot/bin/libgba3d_client.wasm`, which
`godot/gba3d.gdextension` lists for `web.wasm32`. The export preset is `godot/export_presets.cfg`
("Web").

The export isn't made from `godot/` itself but from a copy, `build/web-project`, in which every
generated character has about 40% of its triangles (`tools/web_project.py`). That needs
Blender on PATH; `make web WEB_CHARACTERS=full` exports the full models without it, for a
download about 40 MB larger. `tools/blender/characters/lighten.py` makes the light models: it
keeps the parts of the face, the edges between colours and the rings an elbow or knee bends at,
and thins out the rest, with more points left where the painted soft shadows change. The repository, `make godot` and `make desktop` keep the full models, so
a new character needs nothing extra for the web.

Any static host serves `build/web` (GitHub Pages, itch.io, a plain web server). The
build is single-threaded, so it needs no SharedArrayBuffer and no cross-origin isolation
(COOP/COEP) headers.

## How it fits together

- `client/CMakeLists.txt` under Emscripten: godot-cpp without threads (Godot's
  `web_dlink_nothreads_*` templates), and the client linked as a side module
  (`-sSIDE_MODULE=1`, `client/cmake/web_shared.cmake`) named `libgba3d_client.wasm`.
- `native/CMakeLists.txt` under Emscripten: there is no libmgba package, so it fetches
  mGBA 0.10.5 and builds only its core library (`LIBMGBA_ONLY`, GBA core only), with
  `DISABLE_THREADING`. The host (`host/gbahost.c`) and the bridge are unchanged.
- `client/src/rom_launcher.*` (RomLauncher, also the start screen of a desktop release): when the client runs in a browser
  (`OS.has_feature("web")`) and has no `--rom`, `Gba3dMain` shows it first. The ROM comes
  from an `<input type=file>` opened through `JavaScriptBridge` (sent back as base64; it has no
  `accept` filter, because iOS Safari knows no file type for `.gba` and greys ROMs out) or
  from a file dropped on the page (`Window.files_dropped`). Its header's game code is
  checked against the game data. Each distinct ROM gets its own folder under `user://`
  with its battery save, quick state and named states. Picking the same bytes under a
  different name reuses that folder. Existing installations keep their original
  `user://rom.gba`, `rom.sav` and states in place.
- The player can bring a battery save with "Load a save file" or drop one `.sav` or `.srm`
  alone or with one ROM. An invalid size or ambiguous drop stops the import. Valid cartridge
  sizes are 512 B, 8, 32, 64 or 128 KiB, optionally with mGBA's 16-byte clock.
  Picking the wrong ROM or failing to start leaves the selected save ready to retry.
  Cancel save import to discard it. Selecting an invalid replacement clears the earlier choice.
- Imports alternate between `rom.sav` and `import.sav` in the ROM's folder. The launcher
  records the previous selection before staging a file and changes `active_save` only after
  the emulator opens it. The marker contains `0` for rom.sav, `1` for import.sav or `-`
  when no save existed before an attempted first import.
- `user://last_rom` is the folder number for Continue. If the shortcut is damaged, pick
  the ROM again. If its own save selection is unclear, choose the file to recover in the
  launcher. Recovery keeps the other file. The launcher still reads the earlier preview's
  `rom.slots` index for folders without their own marker.
- "Download your save" on the start screen, or F6 while playing, downloads the active save
  (`JavaScriptBridge.download_buffer`), named after the picked ROM. A desktop
  release shows the same buttons, with file dialogs instead.
- Saves persist because `user://` is IndexedDB-backed, but Godot only writes it through
  when its own `FileAccess` closes a written file. mGBA writes the save with plain file
  calls, so RomLauncher checks the save's modification time every second and, when it
  changes, writes and closes `user://.sync` to make Godot flush.

## Phones and tablets

On a touch screen the client shows the GBA's buttons on screen and lays itself out for the
screen's shape (`TouchControls`, see `docs/godot-client.md`, "Input"). Gamepads work through
the browser's Gamepad API. The canvas is in device pixels, so on the web the window's content
scale is the screen's devicePixelRatio: the UI is laid out in CSS pixels (the launcher's
text would be unreadable otherwise). The 3D view has its own resolution
(`Gba3dMain::set_sharpness`): twice the CSS one at most to start with, because the screen's
own can be nine times the pixels. The button beside 2D/3D (F7 on a keyboard) goes round 1x,
2x and the screen's own, and the choice is kept in `user://view_sharpness`. The
page must be served over HTTPS (or localhost) for a phone to run it.

A phone has no developer tools, so PR previews (the "Web preview" preset) put the console on
the page: a "log" button in the top right, and the log opens by itself on an error (it is the
preset's `html/head_include`). The launcher also shows each step of loading a ROM.

## Gotchas found on the way

- **Emscripten version must match the template.** Godot 4.7.2's web templates report
  "Emscripten 4.0.20" in the browser console; build with exactly that, from emsdk. The
  distro package (`apt install emscripten`, 3.1.x on Debian/Ubuntu) is too old: mGBA fails
  to build with it (`popcount32`, `zlib.h`), and Godot wouldn't load the result anyway.
  `client/CMakeLists.txt` stops at configure time with any other version.
- **No thread-local storage in the side module.** mGBA declares one `_Thread_local`
  variable when threading is on. With TLS in the module, every string and global the
  module read was 16 bytes off at run time (the first symptom: Godot reports "Attempt to
  get non-existent interface function: 'e_error'" while loading the extension).
  `DISABLE_THREADING` removes it. If that error appears again, look for new TLS:
  `wasm-dis godot/bin/libgba3d_client.wasm | grep __tls_base` should find nothing.
- **C++ exceptions don't work.** Godot's web templates are built without exception
  support, so a `throw` in the side module aborts instead of being caught. So the bridge
  and the client return errors instead of throwing (see
  [emerald-bridge.md](emerald-bridge.md#errors-are-values)): a wrong ROM, a failed read, a
  bad savestate on F9 or a malformed asset file is an error the client shows. The launcher
  still checks the game code itself, to say so before starting. Only the parsers of the
  game data compiled into the library can throw, and `make test` runs them.
- mGBA builds as C99 under Emscripten, where `strdup`/`strlcpy` need `_GNU_SOURCE`.

## Known gaps and next steps

- Download size: about 92 MB gzipped (December 2026). The engine (`index.side.wasm`, 44 MB,
  11 MB gzipped) compresses well; the pack (`index.pck`, 81 MB) barely does. The generated
  characters are 35 MB of the pack, down from 75 MB as full models. Textures are imported at
  256 px at most, which looks the same at the game's camera distance (each model has its own
  copy of a shared texture, such as the desk wood, so full size came to 90 MB). Lossy WebP
  shrank them further but showed blocks on plain walls. Next would be loading assets per zone
  (resource packs fetched as the player nears them).
- Savestates: the debug panel's Save state and Load state buttons (and F5/F9) write next to the
  ROM in `user://`, and the client then flushes it to IndexedDB (`RomLauncher::sync_storage`),
  so a state outlives a reload. The page may still take F5 as a reload: use the panel.
- Sound plays through Godot's mixer in Stream mode (Web Audio samples can't be fed by a
  generator); with no audio thread it mixes between frames, so its buffer is 0.25 s rather
  than the desktop's 0.1 s. A browser starts it only after the first click, touch or key press.
- Not tested on Firefox, Safari or a real phone (touch was checked in Chromium's phone
  emulation only).
