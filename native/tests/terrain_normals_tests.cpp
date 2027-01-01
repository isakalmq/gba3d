#include "doctest/doctest.h"
#include "terrain_normals.hpp"

TEST_CASE("terrain normals weld coincident samples but keep mirrored Route 119 vertices separate" *
          doctest::test_suite("core")) {
    // These different points had the same XOR key. The first is on flat ground.
    emerald::TerrainNormals normals(3);
    normals.add(0, {-5, 9, -13}, {0, 1, 0});
    normals.add(1, {5, 9, 13}, {0, 2, -1});
    normals.add(2, {-5.00001f, 9, -13}, {0, 3, 0});

    for (size_t i : {0, 2}) {
        CHECK(normals.at(i).y == 4);
        CHECK(normals.at(i).z == 0);
    }
    CHECK(normals.at(1).y == 2);
    CHECK(normals.at(1).z == -1);
}
