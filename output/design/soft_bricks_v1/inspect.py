import bpy,json
from pathlib import Path
p=Path('C:/Users/razum/OneDrive/Документы/ChatGPT/Auto BP/output/design/soft_bricks_v1')
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=str(p/'source/Models/OBJ format/none-lq-brick-2x2.obj'))
for o in bpy.context.selected_objects:
 print('MESH',o.name,tuple(o.dimensions),len(o.data.vertices),len(o.data.polygons));print('VERTS',[tuple(v.co) for v in o.data.vertices][:24])
