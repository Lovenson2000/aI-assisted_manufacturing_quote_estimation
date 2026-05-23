from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import trimesh


DIRECT_MESH_EXTENSIONS = {".stl", ".obj"}
BLENDER_CONVERT_EXTENSIONS = {".fbx", ".blend"}
SUPPORTED_CAD_EXTENSIONS = DIRECT_MESH_EXTENSIONS | BLENDER_CONVERT_EXTENSIONS


@dataclass(frozen=True)
class LoadedCADMesh:
    mesh: trimesh.Trimesh
    file_type: str
    loader_notes: list[str]


class CADMeshLoadError(ValueError):
    """Raised when a CAD mesh cannot be loaded from a supported source file."""


def supported_extensions_label() -> str:
    return ", ".join(sorted(SUPPORTED_CAD_EXTENSIONS))


def is_supported_cad_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in SUPPORTED_CAD_EXTENSIONS


def load_cad_mesh(file_path: str | Path) -> LoadedCADMesh:
    path = Path(file_path)
    if not path.exists():
        raise CADMeshLoadError(f"CAD file does not exist: {path}")
    if not path.is_file():
        raise CADMeshLoadError(f"CAD path is not a file: {path}")

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_CAD_EXTENSIONS:
        raise CADMeshLoadError(f"Supported CAD mesh files are: {supported_extensions_label()}.")

    if suffix in DIRECT_MESH_EXTENSIONS:
        mesh = _load_mesh(path)
        return LoadedCADMesh(mesh=mesh, file_type=suffix.removeprefix("."), loader_notes=[])

    mesh, notes = _load_blender_convertible_mesh(path)
    return LoadedCADMesh(mesh=mesh, file_type=suffix.removeprefix("."), loader_notes=notes)


def _load_mesh(path: Path) -> trimesh.Trimesh:
    try:
        loaded = trimesh.load(path, force="mesh")
    except Exception as exc:
        raise CADMeshLoadError(f"The CAD file could not be loaded as a mesh: {path.name}") from exc

    mesh = _coerce_to_mesh(loaded)
    if mesh.is_empty or len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise CADMeshLoadError("The CAD file does not contain a valid renderable mesh.")
    return mesh


def _coerce_to_mesh(loaded: object) -> trimesh.Trimesh:
    if isinstance(loaded, trimesh.Trimesh):
        return loaded
    if isinstance(loaded, trimesh.Scene):
        try:
            return loaded.dump(concatenate=True)
        except Exception as exc:
            raise CADMeshLoadError("The CAD scene could not be converted into one mesh.") from exc
    raise CADMeshLoadError("The CAD file did not load as a mesh or mesh scene.")


def _load_blender_convertible_mesh(path: Path) -> tuple[trimesh.Trimesh, list[str]]:
    blender = shutil.which("blender")
    if blender is None:
        raise CADMeshLoadError(
            f"{path.suffix.lower()} files require Blender CLI conversion. Install Blender and make "
            "`blender` available on PATH, or export the model to .obj or .stl first."
        )

    with tempfile.TemporaryDirectory(prefix="cad_mesh_") as tmpdir:
        obj_path = Path(tmpdir) / f"{path.stem}.obj"
        script = _blender_export_script(path, obj_path)
        try:
            completed = subprocess.run(
                [blender, "--background", "--python-expr", script],
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise CADMeshLoadError(f"Timed out converting {path.name} with Blender.") from exc

        if completed.returncode != 0 or not obj_path.exists():
            details = (completed.stderr or completed.stdout).strip()
            if len(details) > 700:
                details = details[-700:]
            raise CADMeshLoadError(f"Blender could not convert {path.name} to OBJ. {details}")

        mesh = _load_mesh(obj_path)

    return mesh, [f"Loaded from {path.suffix.lower()} via Blender OBJ conversion."]


def _blender_export_script(input_path: Path, output_path: Path) -> str:
    input_arg = str(input_path.resolve())
    output_arg = str(output_path.resolve())
    return f"""
import pathlib
import bpy

input_path = {input_arg!r}
output_path = {output_arg!r}
suffix = pathlib.Path(input_path).suffix.lower()

if suffix == ".fbx":
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.import_scene.fbx(filepath=input_path)
elif suffix == ".blend":
    bpy.ops.wm.open_mainfile(filepath=input_path)
else:
    raise RuntimeError(f"Unsupported Blender conversion suffix: {{suffix}}")

bpy.ops.object.select_all(action="DESELECT")
mesh_objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
if not mesh_objects:
    raise RuntimeError("No mesh objects found")
for obj in mesh_objects:
    obj.select_set(True)
bpy.context.view_layer.objects.active = mesh_objects[0]

if hasattr(bpy.ops.wm, "obj_export"):
    bpy.ops.wm.obj_export(filepath=output_path, export_selected_objects=True)
else:
    bpy.ops.export_scene.obj(filepath=output_path, use_selection=True)
"""
