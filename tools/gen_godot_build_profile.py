#!/usr/bin/env python3
"""Writes client/godot_build_profile.json: the Godot classes the client includes.

godot-cpp then generates and compiles bindings for only these classes (and their parents),
which makes the client build several times faster. Run it after including a new
godot_cpp/classes/*.hpp in client/src:

    tools/gen_godot_build_profile.py [GODOT_CPP_SRC]   # default: build/client/_deps/godot-cpp-src
"""
import glob
import json
import os
import re
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "build/client/_deps/godot-cpp-src")
api_version = re.search(r'GODOTCPP_API_VERSION "([0-9.]+)"',
                        open(os.path.join(root, "client/CMakeLists.txt")).read()).group(1)
api = json.load(open(os.path.join(src, "gdextension", f"extension_api-{api_version.replace('.', '-')}.json")))
sys.path.insert(0, src)
from binding_generator import camel_to_snake  # noqa: E402  (godot-cpp's own header naming)

by_header = {camel_to_snake(c["name"]): c["name"] for c in api["classes"]}
included = set()
for path in glob.glob(os.path.join(root, "client/src/*")):
    included |= set(re.findall(r"godot_cpp/classes/([a-z0-9_]+)\.hpp", open(path).read()))
unknown = sorted(included - by_header.keys())
if unknown:
    sys.exit(f"not Godot classes: {', '.join(unknown)}")
out = os.path.join(root, "client/godot_build_profile.json")
with open(out, "w") as f:
    json.dump({"enabled_classes": sorted(by_header[h] for h in included)}, f, indent="\t")
    f.write("\n")
print(out)
