@tool
class_name SheetLayer
extends Node2D
## Draws one baked direction sheet with draw_texture_rect_region.
## The sheet is described by the <name>.json the baker writes next to
## <name>.png (colour), <name>_pos.png (model position + part id) and <name>_nrm.png.

const DAMAGE_SHADER := preload("res://addons/sprite_baker/unit_damage.gdshader")
const MAX_DAMAGE := 16

@export_file("*.json") var sheet_json: String = "":
	set(v):
		sheet_json = v
		_load()
## Facing in radians, Godot convention (0 = right, clockwise on screen).
@export var heading: float = 0.0:
	set(v):
		if v != heading:
			heading = v
			queue_redraw()

var meta: Dictionary = {}
var texture: Texture2D
var pos_texture: Texture2D
var nrm_texture: Texture2D
var pos_image: Image
var frame_size := Vector2.ZERO
var anchor := Vector2.ZERO
var directions := 32
var columns := 8
var _damage: Array[Vector4] = []
var _spent := PackedFloat32Array()
var _mat: ShaderMaterial


func _load() -> void:
	if sheet_json == "" or not FileAccess.file_exists(sheet_json):
		return
	meta = JSON.parse_string(FileAccess.get_file_as_string(sheet_json))
	var base := sheet_json.get_basename()
	texture = load(base + ".png")
	pos_texture = load(base + "_pos.png")
	nrm_texture = load(base + "_nrm.png")
	pos_image = pos_texture.get_image() if pos_texture else null
	frame_size = Vector2(meta.frame_size[0], meta.frame_size[1])
	anchor = Vector2(meta.anchor_px[0], meta.anchor_px[1])
	directions = int(meta.directions)
	columns = int(meta.columns)
	# `python -m spritebaker bake` writes .import files that generate mipmaps for the
	# colour sheet only. The baker bleeds colour into transparent pixels so mipmaps
	# keep clean edges. The position/normal sheets are sampled unfiltered in the shader.
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	var mat := ShaderMaterial.new()
	mat.shader = DAMAGE_SHADER
	mat.set_shader_parameter("pos_tex", pos_texture)
	mat.set_shader_parameter("nrm_tex", nrm_texture)
	mat.set_shader_parameter("pos_lo", Vector3(meta.pos_bounds[0][0], meta.pos_bounds[0][1], meta.pos_bounds[0][2]))
	mat.set_shader_parameter("pos_hi", Vector3(meta.pos_bounds[1][0], meta.pos_bounds[1][1], meta.pos_bounds[1][2]))
	mat.set_shader_parameter("height_offset", float(meta.get("anchor_model", [0, 0, 0])[2]))
	_spent.resize(64)
	_spent.fill(0.0)
	_mat = mat
	material = mat
	queue_redraw()


func frame_index() -> int:
	return posmod(roundi(heading / (TAU / directions)), directions)


func frame_rect(i: int) -> Rect2:
	return Rect2(Vector2(i % columns, i / columns) * frame_size, frame_size)


func _draw() -> void:
	if texture:
		draw_texture_rect_region(texture, Rect2(-anchor, frame_size), frame_rect(frame_index()))


func part_id(part_name: String) -> int:
	return meta.get("parts", []).find(part_name)


## Model-space point (relative to the model anchor) under a local pixel, or null.
func model_point_at(local: Vector2) -> Variant:
	if pos_image == null:
		return null
	var p := local + anchor
	if p.x < 0 or p.y < 0 or p.x >= frame_size.x or p.y >= frame_size.y:
		return null
	var px := frame_rect(frame_index()).position + p.floor()
	var c := pos_image.get_pixelv(Vector2i(px))
	if c.a8 == 0:
		return null
	var lo: Array = meta.pos_bounds[0]
	var hi: Array = meta.pos_bounds[1]
	return Vector3(lerpf(lo[0], hi[0], c.r), lerpf(lo[1], hi[1], c.g), lerpf(lo[2], hi[2], c.b))


## Add a scorch / hit mark at a model-space point; it stays put as the unit turns.
func add_damage(model_point: Vector3, radius: float = 0.35) -> void:
	_damage.append(Vector4(model_point.x, model_point.y, model_point.z, radius))
	if _damage.size() > MAX_DAMAGE:
		_damage.pop_front()
	_mat.set_shader_parameter("damage", _damage)
	_mat.set_shader_parameter("damage_count", _damage.size())


## Mark a part (e.g. an "era_3" reactive armour block) as used up.
func set_part_spent(part_name: String, spent: bool = true) -> void:
	var i := part_id(part_name)
	if i >= 0 and i < 64:
		_spent[i] = 1.0 if spent else 0.0
		_mat.set_shader_parameter("part_spent", _spent)


func set_mud(height_m: float) -> void:
	_mat.set_shader_parameter("mud_height", height_m)


func set_wet(amount: float) -> void:
	_mat.set_shader_parameter("wet", amount)


## Pull the part back along its barrel by `pixels` (0 = rest). `dir` is the screen
## direction from the anchor toward the muzzle.
func set_recoil(part_name: String, dir: Vector2, pixels: float) -> void:
	var tex_size := Vector2(texture.get_size())
	_mat.set_shader_parameter("gun_part", part_id(part_name))
	_mat.set_shader_parameter("recoil_uv", dir.normalized() * pixels / tex_size)
