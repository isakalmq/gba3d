// Still water mirrors the world (WorldView3D::update_reflection): a second camera, mirrored in
// the water's surface at reflection_height, draws the world for the water shader. Only that
// camera sees the ReflectionPass layer (bit 19).
uniform float reflection_height = -1e6;

bool reflection_pass(uint camera_layers) {
	return (camera_layers & (1u << 19u)) != 0u;
}
