// The shared bare metal: material set_metal (WorldLighting::paint).
shader_type spatial;

#define FINISH
#define SHEEN 0.45
#define SHINE_START 0.82
#define SHADE 0.25
#include "res://assets/lighting/paint.gdshaderinc"
