# Writes OUT, a C++ file defining NAME (a std::string_view over the bytes of IN).
file(READ ${IN} hex HEX)
string(LENGTH "${hex}" len)
math(EXPR size "${len} / 2")
string(REGEX REPLACE "([0-9a-f][0-9a-f])" "0x\\1," bytes "${hex}")
file(WRITE ${OUT} "#include <string_view>\nnamespace emerald {\nstatic const unsigned char data_[] = {${bytes}};\nextern const std::string_view ${NAME}(reinterpret_cast<const char*>(data_), ${size});\n}\n")
