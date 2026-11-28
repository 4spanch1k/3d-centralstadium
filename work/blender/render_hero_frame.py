"""Cycles-кадры из west/4/5/9. Результаты остаются в work/screenshots/hero-frame.

Пример: caffeinate -i nice -n 10 Blender -b -P work/blender/render_hero_frame.py -- --view phone --percent 25 --samples 16
Фоновые люди: Quaternius, LowPoly Posed Humans, CC0; локальный архив в work/exports/hero-assets.
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument('--view', choices=('phone', 'desktop', 'both', 'all'), required=True)
parser.add_argument('--percent', type=int, default=100)
parser.add_argument('--samples', type=int, default=64)
parser.add_argument('--desktop-viewport-height', type=int, default=720, help='Высота окна браузера в CSS-пикселях для сравнения с видом с места')
parser.add_argument('--no-crowd', action='store_true')
parser.add_argument('--out', default='work/screenshots/hero-frame')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
random.seed(4421)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(root / 'work/exports/stadium-scene.glb'))
scene = bpy.context.scene
bpy.context.view_layer.update()

# The scene export predates the current mast and seat models.
old_masts = [obj for obj in scene.objects if obj.type == 'MESH' and any(
    material and material.name in {'Mast steel', 'Lamp housing', 'Lamp face'}
    for material in obj.data.materials
)]
if len(old_masts) != 3:
    raise ValueError(f'Ожидались три части мачт, найдены: {len(old_masts)}')
for obj in old_masts:
    obj.hide_render = True
bpy.ops.object.select_all(action='DESELECT')
bpy.ops.import_scene.gltf(filepath=str(root / 'outputs/stadium-pilot/public/floodlight-masts.glb'))

seat_materials = {'Material_39', 'Material_40', 'Material_41', 'Material_42'}
seat_objects = [obj for obj in scene.objects if obj.type == 'MESH' and any(
    material and material.name in seat_materials for material in obj.data.materials
)]
if not seat_objects:
    raise ValueError('Кресла не найдены в экспорте сцены')
bpy.ops.object.select_all(action='DESELECT')
bpy.ops.import_scene.gltf(filepath=str(root / 'outputs/stadium-pilot/public/stadium-seat.glb'))
seat_import = list(bpy.context.selected_objects)
seat_template = next(obj for obj in seat_import if obj.type == 'MESH')
seat_meshes = {}
for obj in seat_objects:
    material = obj.data.materials[0]
    if material.name not in seat_meshes:
        mesh = seat_template.data.copy()
        mesh.materials.clear()
        mesh.materials.append(material)
        seat_meshes[material.name] = mesh
    obj.data = seat_meshes[material.name]
for obj in seat_import:
    bpy.data.objects.remove(obj, do_unlink=True)
print('REFRESHED_MODELS', len(old_masts), len(seat_objects), len(seat_meshes), flush=True)

# glTF lines import as mesh edges, which Cycles cannot render without thickness.
net_material = bpy.data.materials.new('Goal net')
net_material.diffuse_color = (0.8, 0.84, 0.8, 1)
nets = set()
for obj in list(scene.objects):
    if obj.type != 'MESH' or not obj.data.edges or obj.data.polygons:
        continue
    points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    side = 1 if sum(point.x for point in points) > 0 else -1
    if side in nets:
        continue
    nets.add(side)
    curve = bpy.data.curves.new('Goal net', 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = 0.006
    curve.bevel_resolution = 1
    curve.materials.append(net_material)

    def net_line(start, end):
        line = curve.splines.new('POLY')
        line.points.add(1)
        line.points[0].co = (*start, 1)
        line.points[1].co = (*end, 1)

    for edge in obj.data.edges:
        net_line(points[edge.vertices[0]], points[edge.vertices[1]])
    front = min(side * point.x for point in points)
    depth = max(side * point.x for point in points) - front
    bottom, top = min(point.z for point in points), max(point.z for point in points)
    for y in (min(point.y for point in points), max(point.y for point in points)):
        for index in range(1, 8):
            part = index / 8
            x = side * (front + depth * part)
            z = bottom + (top - bottom) * part
            net_line((side * front, y, z), (side * (front + depth * (1 - part)), y, z))
            net_line((x, y, bottom), (x, y, top - (top - bottom) * part))
    scene.collection.objects.link(bpy.data.objects.new('Goal net', curve))
if len(nets) != 2:
    raise ValueError(f'Ожидались сетки двух ворот, найдены: {len(nets)}')

world = bpy.data.worlds.new('Daylight sky')
world.use_nodes = True
scene.world = world
env = world.node_tree.nodes.new('ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(str(root / 'outputs/stadium-pilot/public/sky-2k.hdr'))
world.node_tree.links.new(env.outputs['Color'], world.node_tree.nodes['Background'].inputs['Color'])
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN'))
scene.collection.objects.link(sun)
sun.data.energy = 2.2
sun.data.angle = math.radians(3)
sun.rotation_euler = (-Vector((-85, 70, 140))).to_track_quat('-Z', 'Y').to_euler()

# The public export does not preserve the instanced tree colours.
tree = bpy.data.materials.new('Tree crowns')
tree.diffuse_color = (0.07, 0.18, 0.05, 1)
tree.use_nodes = True
tree.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = tree.diffuse_color
for obj in scene.objects:
    if obj.type == 'MESH' and obj.name.split('.')[0] == 'Mesh_4':
        obj.data.materials.clear()
        obj.data.materials.append(tree)

seats = json.loads((root / 'work/exports/seats-full.json').read_text())
selected = next(s for s in seats if s['stand'] == 'west' and s['sector'] == 4 and s['row'] == 5 and s['number'] == 9)
eye = Vector((selected['x'], -selected['z'], selected['y']))

people = []
asset_root = root / 'work/exports/hero-assets/Posed Background Characters by @Quaternius'
if not args.no_crowd:
    for gender in ('Male', 'Female'):
        for pose in ('Sitting', 'Sitting_Cheering'):
            path = asset_root / gender / f'{gender} Poses/FBX/{gender}_{pose}.fbx'
            if not path.exists():
                raise FileNotFoundError(path)
            bpy.ops.object.select_all(action='DESELECT')
            bpy.ops.import_scene.fbx(filepath=str(path))
            person = next(obj for obj in bpy.context.selected_objects if obj.type == 'MESH')
            bpy.context.view_layer.objects.active = person
            person.select_set(True)
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
            for material in person.data.materials:
                if material and material.use_nodes:
                    shader = material.node_tree.nodes.get('Principled BSDF')
                    if shader:
                        shader.inputs['Alpha'].default_value = 1.0
            person.hide_render = True
            shirt_colors = [(0.06, 0.11, 0.16, 1), (0.35, 0.07, 0.06, 1), (0.08, 0.24, 0.17, 1),
                            (0.58, 0.53, 0.43, 1), (0.15, 0.22, 0.36, 1), (0.45, 0.31, 0.17, 1)]
            for color in shirt_colors:
                model = person.copy()
                model.data = person.data.copy()
                for index, material in enumerate(model.data.materials):
                    if material and material.name.startswith('Shirt'):
                        shirt = material.copy()
                        shirt.diffuse_color = color
                        shirt.use_nodes = True
                        shirt.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = color
                        model.data.materials[index] = shirt
                people.append(model)

    count = 0
    for seat in seats:
        x, y = seat['x'], -seat['z']
        if random.random() > 0.65 or math.hypot(x - eye.x, y - eye.y) < 3.2:
            continue
        person = random.choice(people)
        obj = person.copy()
        obj.data = person.data
        obj.hide_render = False
        obj.location = (x, y, seat['y'] - 1.27)
        obj.rotation_euler.z = math.atan2(-x, y) + random.uniform(-0.1, 0.1)
        size = random.uniform(0.39, 0.46)
        obj.scale = (size, size, size)
        scene.collection.objects.link(obj)
        count += 1
    print('HERO_PEOPLE', count, flush=True)

# Add fine surface relief without changing the scene geometry or texture colours.
for name, scale, distance in [('Material_53', 45, 0.008), ('Material_39', 180, 0.0015),
                              ('Material_40', 180, 0.0015), ('Material_41', 180, 0.0015),
                              ('Material_42', 180, 0.0015)]:
    material = bpy.data.materials.get(name)
    if not material or not material.use_nodes:
        raise ValueError(f'Не найден материал: {name}')
    nodes = material.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    if not shader:
        raise ValueError(f'Нет Principled BSDF в материале: {name}')
    if shader.inputs['Normal'].is_linked:
        continue
    coordinates = nodes.new('ShaderNodeNewGeometry')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = scale
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.18
    bump.inputs['Distance'].default_value = distance
    links = material.node_tree.links
    links.new(coordinates.outputs['Position'], noise.inputs['Vector'])
    links.new(noise.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], shader.inputs['Normal'])

# Replace the exported fallback stripes with the live pitch shader's mowing pattern.
old_stripes = bpy.data.materials['Material_9']
for obj in scene.objects:
    if obj.type == 'MESH' and old_stripes in obj.data.materials.values():
        obj.hide_render = True
grass = bpy.data.materials['Material_8']
nodes = grass.node_tree.nodes
links = grass.node_tree.links
shader = nodes['Principled BSDF']
color = shader.inputs['Base Color'].links[0].from_socket
coordinates = nodes.new('ShaderNodeNewGeometry')
axes = nodes.new('ShaderNodeSeparateXYZ')
links.new(coordinates.outputs['Position'], axes.inputs[0])
for axis, width, strength in (('X', 5.25, 0.13), ('Y', 6.8, 0.045)):
    scale = nodes.new('ShaderNodeMath')
    scale.operation = 'MULTIPLY'
    scale.inputs[1].default_value = math.pi / width
    links.new(axes.outputs[axis], scale.inputs[0])
    sine = nodes.new('ShaderNodeMath')
    sine.operation = 'SINE'
    links.new(scale.outputs[0], sine.inputs[0])
    stripe = nodes.new('ShaderNodeMath')
    stripe.operation = 'GREATER_THAN'
    links.new(sine.outputs[0], stripe.inputs[0])
    factor = nodes.new('ShaderNodeMapRange')
    factor.inputs['To Min'].default_value = 1 - strength
    factor.inputs['To Max'].default_value = 1 + strength
    links.new(stripe.outputs[0], factor.inputs['Value'])
    mix = nodes.new('ShaderNodeMixRGB')
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 1
    links.new(color, mix.inputs[1])
    links.new(factor.outputs[0], mix.inputs[2])
    color = mix.outputs[0]
links.new(color, shader.inputs['Base Color'])

# The browser adds 3 m paving joints in a shader, which glTF does not export.
paving = bpy.data.materials['Material_29']
nodes = paving.node_tree.nodes
links = paving.node_tree.links
shader = nodes['Principled BSDF']
base_color = shader.inputs['Base Color'].links[0].from_socket
coordinates = nodes.new('ShaderNodeNewGeometry')
axes = nodes.new('ShaderNodeSeparateXYZ')
links.new(coordinates.outputs['Position'], axes.inputs[0])
joints = []
for axis in ('X', 'Y'):
    scale = nodes.new('ShaderNodeMath')
    scale.operation = 'MULTIPLY'
    scale.inputs[1].default_value = math.pi / 3
    links.new(axes.outputs[axis], scale.inputs[0])
    sine = nodes.new('ShaderNodeMath')
    sine.operation = 'SINE'
    links.new(scale.outputs[0], sine.inputs[0])
    absolute = nodes.new('ShaderNodeMath')
    absolute.operation = 'ABSOLUTE'
    links.new(sine.outputs[0], absolute.inputs[0])
    joint = nodes.new('ShaderNodeMath')
    joint.operation = 'LESS_THAN'
    joint.inputs[1].default_value = math.sin(math.pi * 0.022 / 3)
    links.new(absolute.outputs[0], joint.inputs[0])
    joints.append(joint.outputs[0])
joint_mask = nodes.new('ShaderNodeMath')
joint_mask.operation = 'MAXIMUM'
for index, joint in enumerate(joints):
    links.new(joint, joint_mask.inputs[index])
mix = nodes.new('ShaderNodeMixRGB')
mix.blend_type = 'MULTIPLY'
mix.inputs[2].default_value = (0.55, 0.55, 0.55, 1)
links.new(joint_mask.outputs[0], mix.inputs[0])
links.new(base_color, mix.inputs[1])
links.new(mix.outputs[0], shader.inputs['Base Color'])

camera = bpy.data.objects.new('Seat camera', bpy.data.cameras.new('Seat camera'))
scene.collection.objects.link(camera)
scene.camera = camera
camera.location = eye
horizontal = Vector((-eye.x, -eye.y, 0)).normalized()
direction = Vector((horizontal.x * math.cos(0.12), horizontal.y * math.cos(0.12), -math.sin(0.12)))
camera.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
camera.data.clip_end = 7500
camera.data.sensor_fit = 'VERTICAL'
camera.data.sensor_height = 24
scene.render.engine = 'CYCLES'
scene.cycles.samples = args.samples
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 5
preferences = bpy.context.preferences.addons['cycles'].preferences
preferences.compute_device_type = 'METAL'
preferences.get_devices()
for device in preferences.devices:
    device.use = True
scene.cycles.device = 'GPU'
scene.view_settings.view_transform = 'AgX'
scene.render.resolution_percentage = args.percent
scene.render.image_settings.file_format = 'PNG'
out = root / args.out
out.mkdir(parents=True, exist_ok=True)
for view in (('phone', 'desktop', 'panorama') if args.view == 'all' else ('phone', 'desktop') if args.view == 'both' else (args.view,)):
    camera.data.type = 'PANO' if view == 'panorama' else 'PERSP'
    if view == 'panorama':
        camera.data.panorama_type = 'EQUIRECTANGULAR'
        camera.rotation_euler = (math.radians(90), 0, math.radians(180))
    camera.data.angle = math.radians(70 if view == 'phone' else 64)
    # The mobile booking panel covers the lower screen; Three.js shifts the viewport down by 16%.
    camera.data.shift_y = -0.16 if view == 'phone' else 0
    # The desktop booking panel moves the viewport centre 180 CSS pixels to the right.
    camera.data.shift_x = 180 / args.desktop_viewport_height if view == 'desktop' else 0
    scene.render.resolution_x, scene.render.resolution_y = (1170, 2532) if view == 'phone' else (2048, 1024) if view == 'panorama' else (2560, 1440)
    scene.render.filepath = str(out / (f'{view}-draft.png' if args.percent != 100 else f'{view}.png'))
    started = time.monotonic()
    bpy.ops.render.render(write_still=True)
    print('HERO_RENDER', view, args.percent, args.samples, round(time.monotonic() - started, 1), scene.render.filepath, flush=True)
