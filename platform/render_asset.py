"""Blender background renderer for production scene descriptions."""
import bpy
import json
import math
import sys
from pathlib import Path
from mathutils import Vector

spec_file, target=sys.argv[sys.argv.index('--')+1:];out=Path(target);src=out/'SourceAssets';src.mkdir(exist_ok=True)
data=json.loads(Path(spec_file).read_text(encoding='utf-8'))
objects=data['objects']
if not 1<=len(objects)<=160:raise ValueError('Нужно от 1 до 160 деталей.')
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine='CYCLES';scene.cycles.samples=6;scene.render.resolution_x=560;scene.render.resolution_y=560;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.render.fps=12;scene.frame_end=12
scene.world.color=(.32,.32,.32)
meshes=[]
for row in objects:
    loc=row['location'];dims=row['size']
    if len(dims)!=3 or not all(.001<=float(n)<=100 for n in dims):raise ValueError('Размер детали')
    if row.get('shape')=='cylinder':bpy.ops.mesh.primitive_cylinder_add(vertices=32,location=loc)
    else:bpy.ops.mesh.primitive_cube_add(location=loc)
    ob=bpy.context.object;ob.name=row['name'];ob.dimensions=dims
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    bevel=ob.modifiers.new('Скругление','BEVEL');bevel.width=max(0,min(float(row.get('bevel',.06)),min(dims)*.49));bevel.segments=4
    ob.modifiers.new('Нормали','WEIGHTED_NORMAL')
    color=tuple(row['color']);mat=bpy.data.materials.new(ob.name);mat.diffuse_color=(*color[:3],1);mat.use_nodes=True
    shader=mat.node_tree.nodes.get('Principled BSDF');shader.inputs['Base Color'].default_value=mat.diffuse_color;shader.inputs['Roughness'].default_value=.57
    ob.data.materials.append(mat);meshes.append(ob)
    for frame,xyz in row.get('keys',[]):
        ob.location=xyz;ob.keyframe_insert(data_path='location',frame=int(frame))
scene.frame_set(1);bpy.context.view_layer.update()
points=[ob.matrix_world@Vector(v) for ob in meshes for v in ob.bound_box]
lo=Vector([min(p[i] for p in points) for i in range(3)]);hi=Vector([max(p[i] for p in points) for i in range(3)])
centre=(lo+hi)/2;span=max(1,(hi-lo).length)
bpy.ops.object.camera_add(location=centre+Vector((.12,-.75,1.3))*span);cam=bpy.context.object;cam.rotation_euler=(centre-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.type='ORTHO';cam.data.ortho_scale=span*1.1;scene.camera=cam
for v,power in [((-1,-1,2),700),((1,.6,1.3),400)]:
    bpy.ops.object.light_add(type='AREA',location=centre+Vector(v)*span);light=bpy.context.object;light.data.energy=power*span*span;light.data.shape='DISK';light.data.size=span*1.2;light.rotation_euler=(centre-light.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.wm.save_as_mainfile(filepath=str(src/'asset.blend'))
bpy.ops.object.select_all(action='DESELECT')
for ob in meshes:ob.select_set(True)
bpy.ops.export_scene.fbx(filepath=str(src/'asset.fbx'),use_selection=True,object_types={'MESH'},add_leaf_bones=False,bake_anim=True)
scene.render.filepath=str(out/'preview.png');bpy.ops.render.render(write_still=True)
if data.get('animation'):
    for i in range(1,13):
        scene.frame_set(i);scene.render.resolution_percentage=50;scene.render.filepath=str(out/f'frame{i:02}.png');bpy.ops.render.render(write_still=True)

