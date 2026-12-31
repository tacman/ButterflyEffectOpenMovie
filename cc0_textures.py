"""Swap the grey stand-ins for the non-CC staircase textures with CC0 textures.

The upstream readme says GroundConcreteFloorDirty_01, GrungeBottom_04 and
WallConcreteBare_06 could not be released under CC. convert.py replaces them
with small generated grey images; this script points those images at CC0
textures from Poly Haven (see Metro/textures/cc0/CREDITS.md) and saves the file.

Poly Haven has no specular maps, so each _SPEC input gets the roughness map
through an Invert node.

    /Applications/Blender.app/Contents/MacOS/Blender -b -Y converted/5.3/Metro/station-135.blend -P cc0_textures.py
"""
import os
import re
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
CC0 = os.path.join(HERE, 'Metro', 'textures', 'cc0')

# stand-in base name -> (CC0 file, non-colour data, invert roughness to spec)
SWAP = {
    'GroundConcreteFloorDirty_01':      ('concrete_floor_02_diff_2k.jpg', False, False),
    'GroundConcreteFloorDirty_01_NRM':  ('concrete_floor_02_nor_gl_2k.jpg', True, False),
    'GroundConcreteFloorDirty_01_SPEC': ('concrete_floor_02_rough_2k.jpg', True, True),
    'WallConcreteBare_06_NRM':          ('concrete_wall_006_nor_gl_2k.jpg', True, False),
    'WallConcreteBare_06_SPEC':         ('concrete_wall_006_rough_2k.jpg', True, True),
    'GrungeBottom_04':                  ('painted_concrete_02_diff_2k.jpg', False, False),
}
INVERT = 'CC0 roughness to spec'


def base(name):
    return re.sub(r'\.jpg(\.\d{3})?$', '', name)


def main():
    blend_dir = os.path.dirname(bpy.data.filepath)
    swapped = {}
    for img in bpy.data.images:
        if img.library or base(img.name) not in SWAP:
            continue
        fname, data, _ = SWAP[base(img.name)]
        img.source = 'FILE'
        img.filepath = '//' + os.path.relpath(os.path.join(CC0, fname), blend_dir).replace(os.sep, '/')
        img.colorspace_settings.is_data = data
        img.reload()
        swapped[img] = SWAP[base(img.name)]
        print('CC0 image', img.name, '->', img.filepath, img.size[:])

    for mat in bpy.data.materials:
        if mat.library or not mat.node_tree:
            continue
        nt = mat.node_tree
        for node in list(nt.nodes):
            if node.type != 'TEX_IMAGE' or node.image not in swapped or not swapped[node.image][2]:
                continue
            out = node.outputs['Color']
            targets = [l.to_socket for l in out.links if l.to_node.name != INVERT]
            if not targets:
                continue
            inv = nt.nodes.get(INVERT + ' ' + node.name) or nt.nodes.new('ShaderNodeInvert')
            inv.name = inv.label = INVERT + ' ' + node.name
            inv.location = (node.location.x + 200, node.location.y)
            nt.links.new(out, inv.inputs['Color'])
            for sock in targets:
                nt.links.new(inv.outputs['Color'], sock)
            print('CC0 invert', mat.name, node.image.name, '->', [s.node.name + '.' + s.name for s in targets])

    missing = [i.name for i in swapped if not i.has_data]
    if missing:
        raise SystemExit('CC0 textures did not load: %s' % missing)
    bpy.ops.wm.save_mainfile(compress=True)
    print('CC0 saved', bpy.data.filepath, len(swapped), 'images')


main()
