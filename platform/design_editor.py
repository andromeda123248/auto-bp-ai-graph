"""Entry point executed by the isolated Blender editor of one graph attempt."""
import importlib.util
from pathlib import Path
import sys
import bpy

addon_path, ready = sys.argv[sys.argv.index('--')+1:]
spec = importlib.util.spec_from_file_location('autobp_blender_addon', addon_path)
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()
bpy.context.scene.blendermcp_auto_start_server = False
server = addon.BlenderMCPServer(host='127.0.0.1', port=0)
bpy.types.blendermcp_server = server
server.start()
if not server.running:
    raise RuntimeError('Blender MCP did not start')
Path(ready).write_text(str(server.socket.getsockname()[1]),encoding='ascii')
