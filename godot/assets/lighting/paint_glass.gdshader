// The shared glass of windows and glass doors: material set_glass (WorldLighting::paint).
// Its colour is plain. On it lies a reflection of a bright sky, soft slanting patches that slide
// over the pane as the camera moves, as a real one would.
shader_type spatial;

#define GLASS
#include "res://assets/lighting/paint.gdshaderinc"
