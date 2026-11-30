# Needs: libmgba-dev, gcc-arm-none-eabi (test ROM), dotnet-sdk-8.0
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

# Build the Godot client's C# (Godot itself builds it too when you open the project)
godot:
	dotnet build godot -nologo

clean:
	$(MAKE) -C host clean
	$(MAKE) -C testrom clean

.PHONY: all host rom test csharp-test godot clean
