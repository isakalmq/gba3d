# Needs: libmgba-dev, a C++20 compiler, cmake and ninja, Godot 4.7.2; for `make rom` also
# git, build-essential, libpng-dev and binutils-arm-none-eabi
GODOT ?= godot
# Extra CMake options for every build, e.g. CMAKE_FLAGS=-DGBA3D_WERROR=ON (CI does)
CMAKE_FLAGS ?=

# With ccache installed, a file compiled before with the same contents and flags is taken from
# its cache: after a clean, a branch switch, in another worktree or in another build folder (the
# tests' and the client's bridge are the same objects). CMake reads the launchers when it first
# configures a build folder, so one from before ccache was installed needs deleting to use it.
# The base directory makes the paths ccache compares relative, so a checkout's place doesn't matter.
ifneq ($(shell command -v ccache 2>/dev/null),)
export CMAKE_C_COMPILER_LAUNCHER ?= ccache
export CMAKE_CXX_COMPILER_LAUNCHER ?= ccache
export CCACHE_BASEDIR ?= $(CURDIR)
export CCACHE_NOHASHDIR ?= 1
# Emscripten runs ccache itself, around its clang
WEB_CCACHE = CMAKE_C_COMPILER_LAUNCHER= CMAKE_CXX_COMPILER_LAUNCHER= EM_COMPILER_WRAPPER=ccache
endif

all: client

# Pokémon Emerald (US) built from the pret decomp, checked against the retail ROM's SHA-1:
# build/emerald.gba (never committed). The first build takes a couple of minutes.
rom:
	tools/build_rom.sh

# The bridge's tests (doctest, native/tests). The real-ROM tests run on build/emerald.gba (or
# EMERALD_ROM) and fail without one (`make rom`); the first run plays a new game to cache
# their starting states in build/rom-states. Pass doctest options in TEST_ARGS, e.g.
# (tools/run_tests.py runs them in several processes, one per core.)
#   make test TEST_ARGS='-tc="*ledge*"'      (or -ts=core,video,data: the tests that need no ROM)
test:
	cmake -S native -B build/native -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS)
	cmake --build build/native
	tools/run_tests.py build/native/tests/bridge_tests $(TEST_ARGS)

# The bridge's tests built with AddressSanitizer and UndefinedBehaviorSanitizer, in their own
# build folder: slower, but any out-of-bounds read or undefined behaviour fails the run.
test-sanitize:
	cmake -S native -B build/native-sanitize -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo -DGBA3D_SANITIZE=ON $(CMAKE_FLAGS)
	cmake --build build/native-sanitize
	ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=print_stacktrace=1 tools/run_tests.py build/native-sanitize/tests/bridge_tests $(TEST_ARGS)

# gba3d-data (native/tools): the bridge's map reading and ground fill, which the Python tools
# run (tools/mapviewer/bridge.py) instead of keeping copies of them.
data-tool:
	cmake -S native -B build/native -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS)
	cmake --build build/native --target gba3d-data

# The tools' Python tests (height solver, ground classes, terrain styles, map viewer, the
# generated characters, the model viewer's catalogue and decoder). The height solver's need scipy,
# the model viewer's Node and the ROM with its decomp (`make rom`).
tools-test: data-tool
	cd tools/heights && python3 -m unittest discover -s . -q
	cd tools/mapviewer && python3 -m unittest discover -s . -q
	python3 -m unittest -q tools.blender.characters.test_generated tools.blender.interior.test_finishes \
		tools.blender.test_berry_trees tools.test_web_project tools.test_ci tools.test_ground_textures \
		tools.modelviewer.test_modelviewer

# Regenerate the generated game data from the decomp that `make rom` built and fail if any of
# it differs from what is committed (bpee.json, heights_bpee.json, windows_bpee.json). The
# height solver takes a minute or two and needs scipy.
DECOMP ?= build/rom-src/pokeemerald
check-data: data-tool
	$(MAKE) -C $(DECOMP) pokeemerald.sym
	mkdir -p build/check-data
	python3 -I tools/gen_emerald_data.py $(DECOMP) $(DECOMP)/pokeemerald.sym -o build/check-data/bpee.json
	python3 -I tools/gen_window_styles.py $(DECOMP) -o build/check-data/windows_bpee.json
	python3 -I tools/heights/export.py $(DECOMP) --fresh --out build/check-data/heights_bpee.json
	cmp build/check-data/bpee.json native/data/bpee.json || { echo "native/data/bpee.json is stale: rerun tools/gen_emerald_data.py"; exit 1; }
	cmp build/check-data/windows_bpee.json godot/assets/ui/windows_bpee.json || { echo "windows_bpee.json is stale: rerun tools/gen_window_styles.py"; exit 1; }
	cmp build/check-data/heights_bpee.json native/data/heights_bpee.json || { echo "heights_bpee.json is stale: rerun tools/heights/export.py"; exit 1; }

# The client's tests (client/tests): the parts of the client that need no Godot. The
# suite rom checks every map's terrain for holes, on the same ROM as `make test`.
client-test:
	cmake -S client/tests -B build/client-tests -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS)
	cmake --build build/client-tests
	tools/run_tests.py build/client-tests/client_tests $(TEST_ARGS)

# The checks to run before every push (AGENTS.md). `make lint` needs no build or ROM and takes
# seconds: the AGENTS.md rules (tools/check_rules.py), ruff, and clang-format and clang-tidy on
# what changed since origin/main (tools/lint.sh). `make check-fast` adds the bridge tests that
# need no ROM; `make check` runs every test as well (the real-ROM ones need `make rom`).
# `make hooks` makes git run `make lint` before each push (tools/setup_cloud.sh does it).
lint:
	tools/lint.sh

check-fast: lint
	cmake -S native -B build/native -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS)
	cmake --build build/native
	tools/run_tests.py build/native/tests/bridge_tests -tse=rom

check: lint test client-test tools-test

hooks:
	git config core.hooksPath tools/git-hooks

# The client (GDExtension, client/) into godot/bin; it links the bridge in directly. The
# first build fetches and builds godot-cpp, which takes a few minutes.
client:
	cmake -S client -B build/client -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS)
	cmake --build build/client

# Import the client's assets and register its extension. Needed once (and after pulling
# changes) before running from the command line; opening the project in the editor does the
# same.
#   make godot GODOT=godot-4
# The first import that finds the extension can crash Godot on its way out, after it has
# imported everything and listed the extension; the next one runs clean.
godot: client
	$(GODOT) --headless --path godot --import || $(GODOT) --headless --path godot --import

# The browser build (docs/web.md): the client as a wasm side module (mGBA built from source),
# then Godot's web export into build/web; serve that folder over http(s). Needs Emscripten
# 4.0.20 on PATH (the version Godot 4.7.2's web templates are built with: source emsdk_env.sh)
# and Godot's 4.7.2 export templates installed.
EMCMAKE ?= emcmake
web-client:
	$(WEB_CCACHE) $(EMCMAKE) cmake -S client -B build/web-client -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS)
	# ninja, not `cmake --build`: emsdk's PATH has a cmake/ folder that make would try to run
	$(WEB_CCACHE) ninja -C build/web-client

# WEB_PRESET="Web preview" exports a PR preview (docs/ci.md), whose saves are kept apart.
WEB_PRESET ?= Web
# The export is made from a copy of the project whose characters have fewer triangles
# (tools/web_project.py, needs Blender); WEB_CHARACTERS=full exports godot/ as it is.
WEB_CHARACTERS ?= light
WEB_PROJECT = $(if $(filter full,$(WEB_CHARACTERS)),godot,build/web-project)
web: web-client
ifneq ($(WEB_CHARACTERS),full)
	python3 tools/web_project.py $(WEB_PROJECT)
	$(GODOT) --headless --path $(WEB_PROJECT) --import || $(GODOT) --headless --path $(WEB_PROJECT) --import
endif
	mkdir -p build/web
	$(GODOT) --headless --path $(WEB_PROJECT) --export-release "$(WEB_PRESET)" $(CURDIR)/build/web/index.html

# The desktop release for Linux x86_64 (docs/ci.md): the client with mGBA built from source and
# linked in (no libmgba needed to run it), then Godot's Linux export into build/linux. Needs
# Godot's 4.7.2 Linux export templates. Without --rom it starts on a screen to pick the ROM.
desktop-client:
	cmake -S client -B build/desktop-client -G Ninja -DCMAKE_BUILD_TYPE=Release $(CMAKE_FLAGS) -DGBA3D_BUNDLED_MGBA=ON
	cmake --build build/desktop-client

desktop: desktop-client
	$(GODOT) --headless --path godot --import || $(GODOT) --headless --path godot --import
	mkdir -p build/linux
	$(GODOT) --headless --path godot --export-release Linux ../build/linux/gba3d.x86_64

# Static map viewer site (no emulator): make maps ROM=emerald.gba  ->  build/maps/index.html
# Without ROM= it builds a demo from a tiny fake ROM. MAPS=NAME,GROUP.NUM limits the maps;
# OUTDOOR=1 keeps only outdoor ones (towns, cities, routes, ocean routes, underwater); 3D=1 also
# renders them with the client's 3D view first (needs make client and make godot), skipping maps
# whose renders are up to date (RERENDER=1 redoes them). JOBS=N limits how many maps run at once.
maps: data-tool
	python3 tools/mapviewer/mapviewer.py $(if $(ROM),--rom $(ROM)) $(if $(MAPS),--map $(MAPS)) $(if $(OUTDOOR),--outdoor) $(if $(3D),--3d) $(if $(RERENDER),--rerender) $(if $(JOBS),--jobs $(JOBS)) --out build/maps

# The model viewer (docs/model-viewer.md): every model with the game's own sprite or tiles beside it,
# most used first, and comments to hand to an agent. A static site in build/viewer; SERVE=1 (or a
# port) opens it on http://localhost:8100, where it finds the ROM by itself. Needs Node and a ROM
# (ROM=, else the one from `make rom`).
viewer: data-tool
	python3 tools/modelviewer/build.py --rom $(or $(ROM),build/emerald.gba) $(if $(SERVE),--serve $(patsubst 1,,$(SERVE)))

# The viewer's map tool, in build/viewer/maps: the original map beside the client's 3D renders, with
# the map viewer's layers. Renders the maps that changed first (needs make client and make godot);
# MAPS=NAME,GROUP.NUM limits the maps, JOBS=N how many run at once.
viewer-maps: data-tool
	GODOT=$(GODOT) python3 tools/mapviewer/published.py --rom $(or $(ROM),build/emerald.gba) $(if $(MAPS),--map $(MAPS)) $(if $(JOBS),--jobs $(JOBS))

# Draws every model of the built viewer in a headless Chrome, and tries its ROM picker, its comments
# and its map tool if that is built; ONLY_MAPS=1 tries just the map tool.
viewer-check:
	node tools/modelviewer/check.mjs $(or $(ROM),build/emerald.gba) build/viewer $(if $(ONLY_MAPS),--only-maps)

clean:
	rm -rf build/viewer tools/modelviewer/node_modules build/native build/native-sanitize build/check-data build/client build/web-client build/web build/web-project build/web-characters build/desktop-client build/linux godot/bin

.PHONY: all rom test test-sanitize data-tool tools-test check-data client-test lint check-fast check hooks client web-client web desktop-client desktop godot maps viewer viewer-maps viewer-check clean
