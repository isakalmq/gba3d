# Needs: libmgba-dev, gcc-arm-none-eabi (test ROM), dotnet-sdk-8.0, Godot 4.4+ (.NET edition)
GODOT ?= godot

all: host rom

# host/libgbahost.so: flat C API over libmgba, loaded by the C# bridge
host:
	$(MAKE) -C host

# testrom/shadowtest.gba: homebrew ROM used by the real-core tests (a prebuilt copy is committed)
rom:
	$(MAKE) -C testrom

# C# bridge tests; the real-core tests need `make host` first
test csharp-test:
	dotnet test bridge.tests -nologo

# Import the client's assets and build its C#. Needed once (and after pulling changes)
# before running from the command line; opening the project in the editor does the same.
#   make godot GODOT=godot-4
godot:
	$(GODOT) --headless --path godot --import
	dotnet build godot -nologo

clean:
	$(MAKE) -C host clean
	$(MAKE) -C testrom clean

.PHONY: all host rom test csharp-test godot clean
