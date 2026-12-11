# libgba3d.so: the emulator host (../host/gbahost.c over libmgba) and the C++ bridge behind
# one C API (capi/gba3d.h). Needs libmgba-dev and a C++20 compiler.
CC ?= cc
CXX ?= c++
CFLAGS ?= -O2 -Wall
CXXFLAGS ?= -O2 -Wall -Wextra
CXXSTD = -std=c++20
INCLUDES = -Isrc -Icapi -I../host -Ithird_party

SRC = $(wildcard src/*.cpp) $(wildcard capi/*.cpp)
OBJ = $(patsubst %.cpp,build/%.o,$(SRC)) build/gbahost.o
DEP = $(OBJ:.o=.d)

libgba3d.so: $(OBJ)
	$(CXX) -shared -o $@ $^ -lmgba

build/gbahost.o: ../host/gbahost.c ../host/gbahost.h
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -fPIC -c -o $@ $<

build/%.o: %.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(CXXSTD) $(CXXFLAGS) -fPIC -fvisibility=hidden -MMD -MP $(INCLUDES) -c -o $@ $<

clean:
	rm -rf build libgba3d.so

-include $(DEP)

.PHONY: clean
