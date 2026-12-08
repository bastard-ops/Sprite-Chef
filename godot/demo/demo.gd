extends Node2D
## Demo: tanks at 8 headings, turrets slewing, one firing with recoil, one with
## reactive armour used up, one muddy and wet, one with hit marks, plus the 3 wrecks.
## Click a tank to put a hit mark where you clicked. Space fires every gun.

var units: Array[RtsUnit] = []


func _ready() -> void:
	for i in 8:
		var u := RtsUnit.new()
		u.hull_sheet = "res://units/tank_hull.json" if i < 6 else "res://units/tank_hull_winter.json"
		u.turret_sheet = "res://units/tank_turret.json" if i < 6 else "res://units/tank_turret_winter.json"
		u.position = Vector2(120 + (i % 4) * 230, 130 + (i / 4) * 200)
		u.heading = i * TAU / 8.0
		u.turret_heading = u.heading + (0.0 if i % 2 == 0 else 1.0)
		add_child(u)
		units.append(u)
	await get_tree().process_frame
	units[1].hull.set_part_spent("era_0")
	units[1].hull.set_part_spent("era_3")
	units[1].hull.set_part_spent("era_7")
	units[2].hull.set_mud(0.9)
	units[2].hull.set_wet(0.8)
	units[2].turret.set_wet(0.8)
	units[3].hull.add_damage(Vector3(0.5, -1.75, 1.2), 0.6)
	units[3].turret.add_damage(Vector3(0.6, 0.3, 0.6), 0.5)
	for k in 3:
		var w := SheetLayer.new()
		w.sheet_json = "res://units/tank_wreck_%s.json" % ["burnt", "blown", "tracks_off"][k]
		w.heading = 0.6 + k
		w.position = Vector2(250 + k * 230, 470)
		add_child(w)


func _draw() -> void:
	# stand-in for the procedurally painted 2D terrain
	draw_rect(Rect2(Vector2.ZERO, Vector2(960, 540)), Color8(112, 120, 84))


func _process(delta: float) -> void:
	for u in units:
		u.turret_heading += delta * 0.6


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.pressed:
		for u in units:
			if u.hit(get_global_mouse_position()):
				break
	elif event.is_action_pressed("ui_accept"):
		for u in units:
			u.fire()
