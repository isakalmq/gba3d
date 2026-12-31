@static_unload extends MeshInstance3D
## Decorative geometry in tiles, X east and Z south. Never changes collision.
## Bake once, including wind weights, then share across map rebuilds.

const LEAVES := [Color("438951"), Color("62aa4d"), Color("81c54c"), Color("9cd951")]
const BLOSSOMS := [Color("fffbe6"), Color("ffc249"), Color("ff7764"), Color("ffe6ee")]

static var garden: ArrayMesh
var tool := SurfaceTool.new()
var rng := RandomNumberGenerator.new()


func _ready() -> void:
	if not garden:
		rng.seed = 932
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		meadow()
		cottage(3.45, 1, Color("bc643c"), Color("ff7254"))
		cottage(16.55, -1, Color("498687"), Color("fff1a4"))
		entrance(5.5, 9.0, -1)
		entrance(14.5, 9.0, 1)
		entrance(7.5, 17.0, 1)
		lab()
		canopy()
		garden = tool.commit()
	mesh = garden


func point(p: Vector3, n: Vector3, c: Color, wind := 0.0) -> void:
	tool.set_normal(n)
	tool.set_color(c)
	tool.set_uv(Vector2(wind, 0))
	tool.add_vertex(p)


func quad(a: Vector3, b: Vector3, c: Vector3, d: Vector3, n: Vector3, ink: Color) -> void:
	for p in [a, b, c, a, c, d]:
		point(p, n, ink)


func timber(p: Vector3, size: Vector3, ink: Color) -> void:
	var x := Vector3.RIGHT * size.x * 0.5
	var y := Vector3.UP * size.y * 0.5
	var z := Vector3.BACK * size.z * 0.5
	for signum in [-1, 1]:
		var a: Vector3 = x * signum
		var b: Vector3 = y * signum
		var c: Vector3 = z * signum
		quad(p + a - y - z, p + a + y - z, p + a + y + z, p + a - y + z, a.normalized(), ink)
		quad(p + b - x - z, p + b + x - z, p + b + x + z, p + b - x + z, b.normalized(), ink)
		quad(p + c - x - y, p + c + x - y, p + c + x + y, p + c - x + y, c.normalized(), ink)


# Low faceted domes for stepping stones, flower centres and clumps of foliage.
func dome(p: Vector3, size: Vector3, ink: Color, sides := 7) -> void:
	var angle := rng.randf_range(0, TAU)
	var tip := p + Vector3.UP * size.y
	for i in sides:
		var next := angle + TAU / sides
		var a := Vector3(cos(angle), 0, sin(angle)) * size
		var b := Vector3(cos(next), 0, sin(next)) * size
		var n := (p + b - tip).cross(p + a - tip).normalized()
		point(tip, n, ink.lightened(0.1))
		point(p + a, n, ink.darkened(0.17))
		point(p + b, n, ink.darkened(0.17))
		angle = next


func leaf(root: Vector3, radius: float, height: float, width: float, ink: Color) -> void:
	var axis := Vector3.RIGHT.rotated(Vector3.UP, rng.randf_range(0, TAU))
	var mid := root + axis * radius * 0.55 + Vector3.UP * height * 0.72
	var side := axis.cross(Vector3.UP) * width
	var tip := root + axis * radius + Vector3.UP * height
	var n := (Vector3.UP + axis * 0.5).normalized()
	for edge in [mid + side, mid - side]:
		point(root, n, ink.darkened(0.35))
		point(edge, n, ink, 0.35)
		point(tip, n, ink.lightened(0.14), 0.7)


func bloom(p: Vector3, r: float, ink: Color) -> void:
	for i in 5:
		var axis := Vector3.RIGHT.rotated(Vector3.UP, i * TAU / 5)
		var side := axis.cross(Vector3.UP) * r * 0.44
		var end := p + axis * r * 0.82 + Vector3.UP * r * 0.26
		quad(p, end - side, end + axis * r * 0.24, end + side, Vector3.UP, ink)
	dome(p, Vector3(0.38, 0.5, 0.38) * r, Color("ffa82a"), 5)


func shrub(p: Vector3, r: float) -> void:
	dome(p, Vector3(1, 1.25, 1) * r, LEAVES[0])
	for i in 24:
		var a := rng.randf_range(0, TAU)
		var d := rng.randf_range(0.1, 0.89)
		var root := p + Vector3(cos(a) * d, (1.0 - d) * 0.82, sin(a) * d) * r
		leaf(
			root, r * 0.58, r * rng.randf_range(0.36, 0.75), r * 0.25, LEAVES[rng.randi_range(0, 3)]
		)


func cottage(x: float, mirror: int, wood: Color, flower: Color) -> void:
	# Sill boxes sit below the glass and clear the moving door.
	var box := Vector3(x, 0.56, 9.01)
	timber(box, Vector3(1.24, 0.23, 0.32), wood)
	timber(box + Vector3.UP * 0.1, Vector3(1.31, 0.065, 0.38), wood.lightened(0.21))
	for i in [-1, 1]:
		timber(box + Vector3(i * 0.44, -0.095, 0), Vector3(0.08, 0.31, 0.35), Color("71412e"))
		timber(box + Vector3(i * 0.67, 0.65, -0.09), Vector3(0.18, 0.84, 0.085), wood)
		for y in 4:
			timber(
				box + Vector3(i * 0.67, 0.37 + y * 0.18, -0.035),
				Vector3(0.19, 0.035, 0.04),
				wood.lightened(0.24)
			)
	for i in 12:
		var p := box + Vector3(-0.54 + i * 0.098, 0.12, rng.randf_range(-0.1, 0.1))
		for j in 5:
			leaf(p, 0.16, rng.randf_range(0.08, 0.19), 0.05, LEAVES[j % 3])
		bloom(
			p + Vector3(0, rng.randf_range(0.135, 0.21), 0.08),
			0.093,
			flower if i % 3 else BLOSSOMS[0]
		)
	shrub(Vector3(x - mirror * 0.89, 0, 9.12), 0.34)
	shrub(Vector3(x + mirror * 0.96, 0, 9.12), 0.24)


func meadow() -> void:
	# Fringes beneath the canopy, leaving the exit to Route 101 open.
	for i in 65:
		var u := rng.randf_range(0.3, 19.7)
		var v := rng.randf_range(0.35, 1.75)
		var p := Vector3(u, 0, v + 1.6)
		match i % 4:
			0:
				p = Vector3(v - 0.8, 0, u)
			1:
				p = Vector3(20.8 - v, 0, u)
			2:
				p = Vector3(u, 0, 21 - v)
			3:
				if abs(u - 10) < 2.2:
					continue
		shrub(p, rng.randf_range(0.27, 0.52))
	for i in 820:
		var x := rng.randf_range(0, 20)
		var z := rng.randf_range(1, 20)
		if (abs(x - 4.5) < 2.6 or abs(x - 15.5) < 2.6) and z > 4.9 and z < 9:
			continue
		if x > 3 and x < 10 and z > 12.9 and z < 17.3:
			continue
		if abs(x - 10) < 1.1 and z < 11 or abs(z - 10.4) < 0.92 and abs(x - 10) < 5:
			continue
		if abs(x - 11) < 0.9 and z < 18 or abs(z - 17.5) < 0.65 and abs(x - 9) < 2:
			continue
		if z < 10 and (abs(x - 5.5) < 0.7 or abs(x - 14.5) < 0.7):
			continue
		var root := Vector3(x, 0, z)
		var r := rng.randf_range(0.06, 0.16)
		for j in 4:
			leaf(root, r * rng.randf_range(0.5, 1.3), r, r * 0.19, LEAVES[rng.randi_range(1, 3)])
		if i % 12 == 0:
			for j in 3:
				var p := (
					root
					+ Vector3(rng.randf_range(-0.12, 0.12), r * 0.85, rng.randf_range(-0.12, 0.12))
				)
				bloom(p, rng.randf_range(0.054, 0.083), BLOSSOMS[rng.randi_range(0, 2)])


# Low flagstones set flush in the worn soil. Leave all doors and signs usable.
func entrance(x: float, z: float, side: int) -> void:
	for i in 3:
		var step := Vector3(x + side * (0.08 if i == 1 else -0.07), 0.012, z + 0.16 + i * 0.34)
		var size := Vector3(0.44 - i * 0.065, 0.018, 0.164 - i * 0.02)
		dome(step, size, Color("d4bd9f"), 9)
	# Brass porch lantern with a dark hood and rail.
	var lamp := Vector3(x + side * 0.77, 1.21, z - 0.01)
	timber(lamp, Vector3(0.15, 0.27, 0.16), Color("ffdb79"))
	for h in [-0.16, 0.16]:
		timber(lamp + Vector3.UP * h, Vector3(0.21, 0.055, 0.21), Color("59383a"))
	for d in [-0.07, 0.07]:
		timber(lamp + Vector3(d, 0, 0.08), Vector3(0.022, 0.29, 0.022), Color("81472c"))
	dome(lamp + Vector3.UP * 0.18, Vector3(0.16, 0.11, 0.16), Color("855041"), 6)


func lab() -> void:
	# Two specimen beds below Birch's windows.
	for x in [5.24, 9.28]:
		var bed := Vector3(x, 0.13, 17.04)
		timber(bed, Vector3(1.13, 0.24, 0.41), Color("945139"))
		timber(bed + Vector3.UP * 0.1, Vector3(1.21, 0.08, 0.47), Color("cb8759"))
		for i in 5:
			var p := bed + Vector3(-0.45 + i * 0.22, 0.14, 0)
			for j in 8:
				leaf(p, 0.2, rng.randf_range(0.18, 0.45), 0.065, LEAVES[j % 4])
			bloom(p + Vector3(0, 0.36, 0.06), 0.112, Color("ac9eff"))


# Small clusters of understory near the trunks. A handful of leaves slip
# down through gaps in the crowns. UV.y offsets their drift cycles.
func canopy() -> void:
	for x in [1.4, 3.2, 6.7, 7.8, 12.5, 15.1, 17.7]:
		for i in 4:
			var p := Vector3(x + rng.randf_range(-0.55, 0.55), 0, rng.randf_range(2.1, 3.0))
			shrub(p, rng.randf_range(0.25, 0.46))
	for i in 30:
		var root := Vector3(rng.randf_range(0.1, 19.9), 0, rng.randf_range(2.1, 4.2))
		if i % 2 == 0:
			root = Vector3(
				rng.randf_range(0.1, 1.3) if i % 4 else rng.randf_range(18.5, 20.0),
				0,
				rng.randf_range(0.5, 19.5)
			)
		var ink := Color("edd35b") if i % 3 else Color("b8da60")
		var axis := Vector3.RIGHT.rotated(Vector3.UP, rng.randf_range(0, TAU)) * 0.095
		var crosswise := axis.cross(Vector3.UP) * 0.43
		for side in [crosswise, -crosswise]:
			for offset in [-axis, side, axis]:
				tool.set_color(ink)
				tool.set_uv(Vector2(0, i + 1))
				tool.set_normal(Vector3.UP)
				tool.add_vertex(root + offset)
