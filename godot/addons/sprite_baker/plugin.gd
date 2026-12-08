@tool
extends EditorPlugin
## Adds "Project > Tools > Sprite Baker: Bake changed sprites".
## It runs `python -m spritebaker bake -c <config>` and rescans the file system.
## Settings (Project Settings > Sprite Baker, "Advanced" toggle on):
##   sprite_baker/python  - Python executable with spritebaker installed (pip install -e <repo>)
##   sprite_baker/config  - bake.toml path, relative to this Godot project

const MENU := "Sprite Baker: Bake changed sprites"
const MENU_FORCE := "Sprite Baker: Re-bake all sprites"


func _enter_tree() -> void:
	_setting("sprite_baker/python", "python" if OS.get_name() == "Windows" else "python3")
	_setting("sprite_baker/config", "../bake.toml")
	add_tool_menu_item(MENU, _bake.bind(false))
	add_tool_menu_item(MENU_FORCE, _bake.bind(true))


func _exit_tree() -> void:
	remove_tool_menu_item(MENU)
	remove_tool_menu_item(MENU_FORCE)


func _setting(name: String, default: Variant) -> void:
	if not ProjectSettings.has_setting(name):
		ProjectSettings.set_setting(name, default)
	ProjectSettings.set_initial_value(name, default)


func _bake(force: bool) -> void:
	var python: String = ProjectSettings.get_setting("sprite_baker/python")
	var cfg := ProjectSettings.globalize_path("res://").path_join(ProjectSettings.get_setting("sprite_baker/config")).simplify_path()
	var args := PackedStringArray(["-m", "spritebaker", "bake", "-c", cfg])
	if force:
		args.append("--force")
	print("Sprite Baker: ", python, " ", " ".join(args))
	var output := []
	var code := OS.execute(python, args, output, true)
	for line in output:
		print(line)
	if code != 0:
		push_error("Sprite Baker: bake failed (exit %d). See the output above." % code)
		return
	EditorInterface.get_resource_filesystem().scan()
