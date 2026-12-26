// The shared painted metal of railings and lamp posts: material set_painted_metal
// (WorldLighting::paint).
shader_type spatial;

#define FINISH
#define SHEEN 0.30
#define SHINE_START 0.80
#define SHADE 0.12
#include "res://assets/lighting/paint.gdshaderinc"
