// Still water mirrors the people around it (WorldView3D::update_reflection): a second camera,
// mirrored in the water, draws them for the water shader. Only that camera sees the
// ReflectionPass layer (bit 19) and not the view's sun (bit 17). The shadow passes see every
// layer, so the second bit tells them apart.
bool reflection_pass(uint camera_layers) {
	return (camera_layers & (1u << 19u)) != 0u && (camera_layers & (1u << 17u)) == 0u;
}
