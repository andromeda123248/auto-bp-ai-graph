import bpy,json
from pathlib import Path
P=Path('C:/Users/razum/OneDrive/Документы/ChatGPT/Auto BP/output/design/soft_bricks_v1')
checks=[]
for f in sorted((P/'exports').glob('*.fbx')):
 bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.fbx(filepath=str(f));objects=[o for o in bpy.context.scene.objects if o.type=='MESH'];o=objects[0];o.data.calc_loop_triangles();checks.append({'file':f.name,'objects':len(objects),'tris':len(o.data.loop_triangles),'dimensions':[round(x,3) for x in o.dimensions]})
(P/'export_checks.json').write_text(json.dumps(checks,indent=2));print(checks)
bpy.ops.wm.open_mainfile(filepath=str(P/'Soft_Bricks_v1.blend'))
for screen in bpy.data.screens:
 for area in screen.areas:
  if area.type=='VIEW_3D':
   area.spaces.active.region_3d.view_perspective='CAMERA';area.spaces.active.shading.type='MATERIAL'
bpy.ops.wm.save_as_mainfile(filepath=str(P/'Soft_Bricks_v1.blend'))
