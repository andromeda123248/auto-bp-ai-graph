import bpy,bmesh,json,math
from pathlib import Path
from mathutils import Vector
P=Path('C:/Users/razum/OneDrive/Документы/ChatGPT/Auto BP/output/design/soft_bricks_v1')
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
geo=bpy.data.collections.new('COL_Geo');scene.collection.children.link(geo)
refs=bpy.data.collections.new('COL_Reference');scene.collection.children.link(refs);refs.hide_render=True;refs.hide_viewport=True
exports=bpy.data.collections.new('COL_Export');scene.collection.children.link(exports)
def move(o,c):
 for old in list(o.users_collection):old.objects.unlink(o)
 c.objects.link(o)
def mat(name,c):
 m=bpy.data.materials.new(name);m.diffuse_color=(*c,1);m.use_nodes=True
 n=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED');n.inputs['Base Color'].default_value=(*c,1);n.inputs['Roughness'].default_value=.28;n.inputs['Metallic'].default_value=0;n.inputs['Coat Weight'].default_value=.24;n.inputs['Coat Roughness'].default_value=.22
 return m
colors=[(.02,.48,.8),(.65,.035,.15),(.95,.49,.015),(.2,.07,.7),(.025,.56,.27),(.9,.13,.025)]
materials=[mat('MAT_Plastic_'+str(i),c) for i,c in enumerate(colors)]
def bevel(o,width,seg):
 b=o.modifiers.new('Soft silhouette','BEVEL');b.width=width;b.segments=seg;b.limit_method='ANGLE'
 for f in o.data.polygons:f.use_smooth=True
 n=o.modifiers.new('Weighted face normals','WEIGHTED_NORMAL');n.keep_sharp=True;n.weight=50

def clean(o):
 bm=bmesh.new();bm.from_mesh(o.data);bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00001);bmesh.ops.dissolve_limit(bm,angle_limit=.001,verts=list(bm.verts),edges=list(bm.edges));bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(o.data);bm.free()
items=[('1x1','none-lq-brick-1x1',[(0,0)]),('1x2','none-lq-brick-1x2',[(-.48,0),(.48,0)]),('2x2','none-lq-brick-2x2',[(x,y) for x in [-.5,.5] for y in [-.5,.5]]),('1x4','none-lq-brick-1x4',[(x,0) for x in [-1.44,-.48,.48,1.44]]),('L','none-lq-brick-corner',None)]
records=[];groups=[]
for i,(label,src,studs) in enumerate(items):
 bpy.ops.wm.obj_import(filepath=str(P/('source/Models/OBJ format/'+src+'.obj')))
 o=bpy.context.selected_objects[0];o.name='SM_Soft_'+label;move(o,geo)
 backup=o.copy();backup.data=o.data.copy();refs.objects.link(backup);backup.name='SRC_Kenney_'+label
 # Kenney local coordinates: Y up, 0.08 pitch; flatten for puzzle board
 for v in o.data.vertices:
  x,y,z=v.co;v.co=(x/0.08,-z/0.08,y/0.096*.48)
 o.rotation_euler=(0,0,0);o.scale=(1,1,1);clean(o)
 # Preserve source silhouette and fit tiny inter-cell gap
 for v in o.data.vertices:v.co.x*=.96;v.co.y*=.96
 bevel(o,.13,4);o.data.materials.clear();o.data.materials.append(materials[i]);o['source']='Kenney Brick Kit CC0: '+src;o['cell_pitch']=1.0
 if studs is None:
  print('CORNER_VERTS',[list(v.co) for v in o.data.vertices]);studs=[]
  # Cast down to determine occupied cell centres for arbitrary source corner
  xs=[v.co.x for v in o.data.vertices];ys=[v.co.y for v in o.data.vertices]
  nx=round(max(xs)-min(xs));ny=round(max(ys)-min(ys))
  for a in range(nx):
   for b in range(ny):
    x=min(xs)+(a+.5)*(max(xs)-min(xs))/nx;y=min(ys)+(b+.5)*(max(ys)-min(ys))/ny
    hit,_,_,_=o.ray_cast(Vector((x,y,2)),Vector((0,0,-1)))
    if hit:studs.append((x,y))
 parts=[o]
 for j,(x,y) in enumerate(studs):
  bpy.ops.mesh.primitive_cylinder_add(vertices=16,radius=.285,depth=.10,location=(x,y,.51));s=bpy.context.object;s.name='SM_Stud_'+label+'_'+str(j);move(s,geo);bevel(s,.035,3);s.data.materials.append(materials[i]);parts.append(s)
 groups.append((label,parts))
# T silhouette as a new compatible puzzle piece
coords=[(-1.44,.96),(1.44,.96),(1.44,0),(.48,0),(.48,-.96),(-.48,-.96),(-.48,0),(-1.44,0)]
v=[(x,y,z) for z in [0,.48] for x,y in coords];n=len(coords);faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
me=bpy.data.meshes.new('T_mesh');me.from_pydata(v,[],faces);o=bpy.data.objects.new('SM_Soft_T',me);geo.objects.link(o);clean(o);bevel(o,.13,4);o.data.materials.append(materials[5]);parts=[o]
for j,(x,y) in enumerate([(-.96,.48),(0,.48),(.96,.48),(0,-.48)]):
 bpy.ops.mesh.primitive_cylinder_add(vertices=16,radius=.285,depth=.10,location=(x,y,.51));s=bpy.context.object;s.name='SM_Stud_T_'+str(j);move(s,geo);bevel(s,.035,3);s.data.materials.append(materials[5]);parts.append(s)
groups.append(('T',parts))
(P/'exports').mkdir(exist_ok=True)
positions=[(-3.7,2.4),(0,2.4),(3.7,2.4),(-3.7,-2.1),(0,-2.1),(3.7,-2.1)]
for (label,parts),(px,py) in zip(groups,positions):
 # bake a separate export copy; originals retain modifiers
 copies=[];dg=bpy.context.evaluated_depsgraph_get()
 for part in parts:
  m=bpy.data.meshes.new_from_object(part.evaluated_get(dg));q=bpy.data.objects.new(part.name+'_export',m);exports.objects.link(q);q.matrix_world=part.matrix_world.copy();copies.append(q)
 bpy.ops.object.select_all(action='DESELECT')
 for q in copies:q.select_set(True)
 bpy.context.view_layer.objects.active=copies[0];bpy.ops.object.join();q=copies[0];q.name='SM_Soft_'+label+'_LOD0'
 # one material slot per block
 material=parts[0].data.materials[0];q.data.materials.clear();q.data.materials.append(material)
 for f in q.data.polygons:f.material_index=0
 q.data.calc_loop_triangles();tris=len(q.data.loop_triangles)
 bm=bmesh.new();bm.from_mesh(q.data);bad=sum(not e.is_manifold for e in bm.edges);bm.free()
 records.append({'name':label,'triangles':tris,'material_slots':len(q.data.materials),'non_manifold_edges':bad})
 bpy.ops.export_scene.fbx(filepath=str(P/'exports'/('Soft_'+label+'.fbx')),use_selection=True,object_types={'MESH'},add_leaf_bones=False,axis_forward='-Z',axis_up='Y')
 bpy.ops.export_scene.gltf(filepath=str(P/'exports'/('Soft_'+label+'.glb')),use_selection=True,export_format='GLB')
 q.hide_render=True;q.hide_set(True)
 for part in parts:part.location.x+=px;part.location.y+=py
exports.hide_render=True;exports.hide_viewport=True
floor=mat('MAT_Backdrop',(.55,.65,.82));bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.04));bpy.context.object.name='STUDIO_Backdrop';bpy.context.object.data.materials.append(floor)
def aim(o,p):o.rotation_euler=(Vector(p)-o.location).to_track_quat('-Z','Y').to_euler()
for name,loc,power,size in [('Key',(-5,-4,10),1400,7),('Fill',(5,2,8),1000,6),('Rim',(0,7,9),1200,5)]:
 bpy.ops.object.light_add(type='AREA',location=loc);l=bpy.context.object;l.name='STUDIO_'+name;l.data.energy=power;l.data.shape='DISK';l.data.size=size;aim(l,(0,0,0))
bpy.ops.object.camera_add(location=(9,-13,19));cam=bpy.context.object;aim(cam,(0,0,.1));cam.data.type='ORTHO';cam.data.ortho_scale=16;scene.camera=cam
scene.render.engine='CYCLES';scene.cycles.samples=32;scene.cycles.use_denoising=True;scene.render.resolution_x=1400;scene.render.resolution_y=1000;scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Studio World');scene.world.color=(.3,.3,.3);scene.view_settings.view_transform='Standard';scene.view_settings.exposure=-.7;scene.render.image_settings.file_format='PNG';scene.render.filepath=str(P/'soft_bricks_preview.png')
scene['Notes']='Design study. Kenney source retained; L and rectangles adapted, T is new compatible geometry. 1 cell = 1 Blender unit. Unity import not tested.'
(P/'mesh_report.json').write_text(json.dumps(records,indent=2),encoding='utf-8');print('REPORT',records)
bpy.ops.wm.save_as_mainfile(filepath=str(P/'Soft_Bricks_v1.blend'));bpy.ops.render.render(write_still=True)


