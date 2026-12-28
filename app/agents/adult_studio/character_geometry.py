"""Procedural, modestly clothed character blockout for Blender."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class CharacterGeometrySpec:
    """Proportion and palette controls for a stylized adult character blockout."""
    height_m: float = 1.75
    shoulder_width_m: float = 0.46
    hip_width_m: float = 0.34
    skin_rgb: tuple[float, float, float] = (0.62, 0.42, 0.32)
    outfit_rgb: tuple[float, float, float] = (0.12, 0.18, 0.28)
    hair_rgb: tuple[float, float, float] = (0.08, 0.055, 0.04)

    def __post_init__(self) -> None:
        if not 1.3 <= self.height_m <= 2.2:
            raise ValueError("height_m must be between 1.3 and 2.2")
        if not 0.3 <= self.shoulder_width_m <= 0.8:
            raise ValueError("shoulder_width_m must be between 0.3 and 0.8")
        if not 0.24 <= self.hip_width_m <= 0.7:
            raise ValueError("hip_width_m must be between 0.24 and 0.7")
        for palette in (self.skin_rgb, self.outfit_rgb, self.hair_rgb):
            if len(palette) != 3 or any(not 0.0 <= channel <= 1.0 for channel in palette):
                raise ValueError("RGB palette channels must be between 0 and 1")

def build_character_geometry_script(spec: CharacterGeometrySpec = CharacterGeometrySpec()) -> str:
    """Return Blender Python that creates a stylized, fully clothed adult blockout.

    The output is intentionally a primitive-based starting mesh, not a realistic
    human model. It is suitable for validating proportions, camera framing and
    later rig/asset replacement.
    """
    h = spec.height_m
    shoulder = spec.shoulder_width_m
    hip = spec.hip_width_m
    skin = tuple(spec.skin_rgb) + (1.0,)
    outfit = tuple(spec.outfit_rgb) + (1.0,)
    hair = tuple(spec.hair_rgb) + (1.0,)
    return f'''
# Procedural clothed character blockout; dimensions in metres.
def _oleg_material(name, color):
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    return material

_skin = _oleg_material("Persona Skin", {skin!r})
_outfit = _oleg_material("Persona Outfit", {outfit!r})
_hair = _oleg_material("Persona Hair", {hair!r})
_base = 0.0
_height = {h!r}

def _oleg_ellipsoid(name, location, scale, material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return obj

# Lower body and legs are covered by simple trousers.
_oleg_ellipsoid("Persona Trousers", (0, 0, _height * 0.43), ({hip * 0.72!r}, 0.17, _height * 0.22), _outfit)
for _side in (-1, 1):
    _oleg_ellipsoid("Persona Trouser Leg", (_side * {hip * 0.34!r}, 0, _height * 0.19), (0.105, 0.13, _height * 0.20), _outfit)
    _oleg_ellipsoid("Persona Shoe", (_side * {hip * 0.34!r}, -0.035, 0.045), (0.12, 0.21, 0.055), _hair)

# Torso, sleeves and hands.
_oleg_ellipsoid("Persona Jacket", (0, 0, _height * 0.67), ({shoulder * 0.55!r}, 0.19, _height * 0.19), _outfit)
for _side in (-1, 1):
    _oleg_ellipsoid("Persona Sleeve", (_side * {shoulder * 0.63!r}, 0, _height * 0.68), (0.105, 0.12, _height * 0.16), _outfit)
    _oleg_ellipsoid("Persona Hand", (_side * {shoulder * 0.68!r}, -0.005, _height * 0.49), (0.055, 0.055, 0.075), _skin)

_oleg_ellipsoid("Persona Neck", (0, 0, _height * 0.83), (0.075, 0.075, 0.09), _skin)
_oleg_ellipsoid("Persona Head", (0, 0, _height * 0.91), (0.115, 0.105, 0.145), _skin)
_oleg_ellipsoid("Persona Hair Cap", (0, 0.005, _height * 0.965), (0.119, 0.108, 0.075), _hair)
'''
