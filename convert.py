"""Run from the repository root with Blender in background mode."""
import bpy, pathlib, json
from pathlib import Path
root = Path.cwd()
target = root / 'converted' / ('%d.%d' % bpy.app.version[:2])
target.mkdir(parents=True, exist_ok=True)
report = {}
for folder in ('Papillon', 'Gecko', 'Metro', 'Credits'):
    for path in sorted((root / folder).glob('*.blend')):
        rel = path.relative_to(root)
        dest = target / rel
        dest.parent.mkdir(exist_ok=True)
        if dest.exists():
            print('Skipping existing', dest)
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
        if path.name == 'papillon11.blend':
            img = bpy.data.images.get('metro-panorama-large.png')
            if img and not img.packed_file and not Path(bpy.path.abspath(img.filepath)).exists():
                bpy.data.images.remove(img,do_unlink=True)
                world = bpy.data.worlds.new('Neutral studio')
                world.use_nodes = True
                world.node_tree.nodes.get('Background').inputs[0].default_value = (.45,.48,.53,1)
                bpy.context.scene.world = world
            bpy.ops.file.pack_all()
        before = (len(bpy.data.scenes), len(bpy.data.objects))
        bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True,relative_remap=True)
        bpy.ops.wm.open_mainfile(filepath=str(dest),load_ui=False,use_scripts=False)
        assert before == (len(bpy.data.scenes), len(bpy.data.objects)), str(rel)
        missing = sorted({p for p in bpy.utils.blend_paths(absolute=True,packed=False) if p and not Path(p).exists()})
        report[str(rel)] = dict(scenes=before[0], objects=before[1],missing_count=len(missing),examples=missing[:5])
        print(rel,report[str(rel)])
        (target/'audit.json').write_text(json.dumps(report,indent=2))
