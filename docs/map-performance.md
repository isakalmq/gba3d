# Profiling map reads and world planning

Run these commands from the repository root with the US Emerald ROM available.
The bridge tests generate the checkpoint. If several versions are cached, use the
path for the current ROM and test version in the last command.

```sh
make test
cmake -S client/tests -B build/client-tests -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/client-tests --target map_profile
build/client-tests/map_profile build/emerald.gba build/rom-states/*/RunningShoes.ss1
```

The profiler holds the emulator at the Running Shoes checkpoint. Each row reports
the median of 11 timed batches after a warm-up, divided by the batch size. The
allocation columns give mean calls to ordinary C++ `operator new` and requested
bytes per operation. They exclude mGBA's C allocator and aligned allocations.
The counter is linked only into this single-threaded executable.

- **Unchanged** checks the live map 50,000 times per batch.
- **Forced refresh** invalidates the last sample and decodes the grid 500 times per batch.
- **Fresh** builds and destroys one world plan per batch from an already loaded ROM map.
- **Repeat** builds and destroys two plans per batch, each given the original plan for reuse.

The checksum covers the ground and shore colours, coverage, palette, edge maps
and shoreline bytes. The profiler checks fresh and repeated output against each
other before timing. Compare checksums between revisions on the same platform.
The measurements exclude emulation steps, Godot scene construction and GPU work.

## Initial comparison with 97d72e4

These figures use GCC 14 with `-O3` on one AMD EPYC 9V74 virtual CPU. The two
builds alternated three times on the same core. Each time below is the median
of those three run medians. The baseline uses the old check followed by a read
on change. All three maps gave matching texture checksums across the six runs.

| Operation | Before | After | Allocations before | Allocations after |
| --- | ---: | ---: | ---: | ---: |
| Unchanged grid | 0.192 µs | 0.114 µs | 1 | 0 |
| Forced grid refresh | 2.474 µs | 1.631 µs | 5 | 3 |
| Slateport fresh | 156.61 ms | 112.77 ms | 432,768 | 99,755 |
| Slateport repeat | 19.83 ms | 13.13 ms | 294,112 | 8,080 |
| Littleroot fresh | 13.84 ms | 11.81 ms | 38,157 | 26,588 |
| Littleroot repeat | 4.58 ms | 3.48 ms | 6,513 | 3,640 |
| Route 119 fresh | 411.61 ms | 414.68 ms | 472,584 | 242,691 |
| Route 119 repeat | 41.78 ms | 36.32 ms | 174,750 | 30,266 |

Timing varies on the shared machine. Fresh Route 119 plans took 378–527 ms
before and 398–468 ms after, so the small median difference is inconclusive.
A useful next measurement is the split between terrain mesh generation and
shoreline construction on that map. The allocation counts were stable.
