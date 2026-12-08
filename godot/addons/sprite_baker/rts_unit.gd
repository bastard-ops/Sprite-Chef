class_name RtsUnit
extends Node2D
## A unit drawn from a hull sheet plus an optional turret sheet that aims on its own.
## The node itself never rotates: set `heading` / `turret_heading` (radians, world).

@export_file("*.json") var hull_sheet: String
@export_file("*.json") var turret_sheet: String
@export var heading: float = 0.0
@export var turret_heading: float = 0.0
@export var recoil_pixels := 6.0

var hull: SheetLayer
var turret: SheetLayer
var _recoil := 0.0


func _ready() -> void:
	hull = SheetLayer.new()
	hull.name = "Hull"
	add_child(hull)
	hull.sheet_json = hull_sheet
	if turret_sheet != "":
		turret = SheetLayer.new()
		turret.name = "Turret"
		add_child(turret)
		turret.sheet_json = turret_sheet


func _process(delta: float) -> void:
	hull.heading = heading
	if turret:
		turret.heading = turret_heading
		var mount: Array = hull.meta.mounts.turret[hull.frame_index()]
		turret.position = Vector2(mount[0], mount[1]).round()
		if _recoil > 0.0:
			_recoil = maxf(0.0, _recoil - delta * 4.0)
			var muzzle: Array = turret.meta.mounts.muzzle[turret.frame_index()]
			turret.set_recoil("gun", Vector2(muzzle[0], muzzle[1]), recoil_pixels * _recoil)


func fire() -> void:
	_recoil = 1.0


## Mark a hit at a global position: finds the layer and model point under it.
func hit(global_point: Vector2, radius := 0.35) -> bool:
	for layer in [turret, hull]:
		if layer == null:
			continue
		var mp = layer.model_point_at(layer.to_local(global_point))
		if mp != null:
			layer.add_damage(mp, radius)
			return true
	return false
