// A person's paint (WorldLighting::paint): the same, and lifted in the water's reflection.
shader_type spatial;
render_mode cull_disabled;

#define PERSON
#include "res://assets/lighting/paint.gdshaderinc"
