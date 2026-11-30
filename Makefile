PYTHON ?= python3
CAPTURES ?= build/captures

all: rom harness host

rom:
	$(MAKE) -C testrom

harness:
	$(MAKE) -C harness

host:
	$(MAKE) -C host

# Capture ~120 frames of the test ROM headlessly, then compare the renderer against mGBA.
selftest: all
	rm -rf $(CAPTURES) && mkdir -p $(CAPTURES)
	SHADOW_STREAM=0 SHADOW_CAPTURE_DIR=$(CAPTURES) SHADOW_CAPTURE_EVERY=23 SHADOW_CAPTURE_COUNT=0 \
		harness/shadow-run testrom/shadowtest.gba lua/shadow_bridge.lua 2800
	$(PYTHON) -m shadow verify $(CAPTURES)

test:
	$(PYTHON) -m pytest -q

# C# bridge tests (needs dotnet-sdk-8.0); run `make host` first for the real-core tests
csharp-test:
	dotnet test bridge.tests -nologo

# Build the Godot client's C# (Godot itself builds it too when you open the project)
godot:
	dotnet build godot -nologo

clean:
	$(MAKE) -C testrom clean
	$(MAKE) -C harness clean
	$(MAKE) -C host clean
	rm -rf build

.PHONY: all rom harness host selftest test csharp-test godot clean
