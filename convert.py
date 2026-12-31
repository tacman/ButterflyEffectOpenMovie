"""Convert the open-movie sources to the running Blender version.

Run from the repository root with Blender in background mode:

    Blender -b -Y --python-exit-code 1 -P convert.py [-- --force] [-- --only Metro/station-135.blend]

Sources are never written. Copies go to converted/<major.minor>/ with the original directory layout, so
`//../Gecko/...` links between converted files keep working. Libraries are converted before the files
that link them, and linked libraries are pointed at their converted copies. Textures, sounds and clips
stay where they are and are linked back to the originals.

Every migration step is logged with the prefix MIGRATE so the log can be sorted by cause.
"""
import bpy, json, os, sys, traceback
from pathlib import Path
from bpy.app.handlers import persistent

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
FORCE = '--force' in args
ONLY = [args[i + 1] for i, a in enumerate(args) if a == '--only']

root = Path.cwd()
target = root / 'converted' / ('%d.%d' % bpy.app.version[:2])
target.mkdir(parents=True, exist_ok=True)
FOLDERS = ('Papillon', 'Gecko', 'Metro', 'Credits')  # libraries first: Metro and Credits link Papillon/Gecko


def log(*a):
    print('MIGRATE', *a, flush=True)


# --- 1. Load-time fix: stale active motion-tracking track -------------------------------------------
# Blender 2.7x kept one active track for the whole clip. Versioning gives every tracking object that
# pointer, even when the track belongs to another object. 5.3 then loops forever copying the clip for
# the depsgraph (BKE_tracking_copy), so station-133/135 never finish loading. This handler runs on
# load_post, before the first depsgraph evaluation, and points each object at a track it owns.
# (Setting tracks.active = None segfaults 5.3.1, so a valid own track is used instead.)
@persistent
def fix_active_tracks(*_):
    for clip in bpy.data.movieclips:
        for _ in range(len(clip.tracking.objects) + 1):
            changed = False
            for obj in clip.tracking.objects:
                act = obj.tracks.active
                own = {t.as_pointer() for t in obj.tracks}
                if act is not None and act.as_pointer() not in own and own:
                    obj.tracks.active = obj.tracks.get(act.name) or obj.tracks[0]
                    log('tracking', clip.name, obj.name, 'active track was not its own, now', obj.tracks.active.name)
                    changed = True
            if not changed:
                break


bpy.app.handlers.load_post.append(fix_active_tracks)


# --- 2. Per-file migrations -------------------------------------------------------------------------
def missing(img):
    return (img.source in ('FILE', 'SEQUENCE', 'MOVIE') and not img.packed_file and img.library is None
            and not Path(bpy.path.abspath(img.filepath)).exists())


# Non-CC staircase textures that upstream could not distribute (readme.txt: "can be replaced by some
# simple dark grey shader since never seen at close range"). Stand-ins are small generated images, so
# the node setups stay as authored: colour -> dark grey, _NRM -> flat normal, _SPEC -> low.
NON_CC = ('GroundConcreteFloorDirty_01', 'GrungeBottom_04', 'WallConcreteBare_06')
# Textures missing from the upstream repository that a material still uses. Hole/* is only in the older
# station-133 file; station-135 dropped that material.
STAND_INS = {'cokecan-smile.jpg': '//textures/cokecan.jpg'}


def stand_in(img, color):
    name = img.name
    img.source = 'GENERATED'
    img.generated_type = 'BLANK'
    img.generated_width = img.generated_height = 64
    img.generated_color = color
    img.filepath = ''
    log('texture', name, 'missing, generated stand-in', tuple(round(c, 2) for c in color))


def migrate(rel):
    users = bpy.data.user_map(subset=[i for i in bpy.data.images if missing(i)])
    for img, who in users.items():
        base = Path(img.filepath).name
        stem = Path(base).stem
        if not who and not img.use_fake_user:
            log('texture', img.name, img.filepath, 'missing and unused, removed')
            bpy.data.images.remove(img)
        elif any(stem.startswith(n) for n in NON_CC) or img.filepath.startswith('//Hole/'):
            img.colorspace_settings.is_data = stem.endswith(('_NRM', '_SPEC')) or 'normals' in stem
            stand_in(img, (.5, .5, 1, 1) if ('_NRM' in stem or 'normals' in stem) else
                     (.1, .1, .1, 1) if stem.endswith('_SPEC') else (.12, .12, .12, 1))
        elif base in STAND_INS and Path(bpy.path.abspath(STAND_INS[base])).exists():
            log('texture', img.name, img.filepath, 'missing, relinked to', STAND_INS[base])
            img.filepath = STAND_INS[base]

    # Drivers left on a property that no longer exists (gecko rigs: key_blocks["Breath in"] on a mesh
    # whose shape keys were renamed). They drive nothing and only produce "Invalid driver" warnings.
    for coll in (bpy.data.shape_keys, bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.materials):
        for idb in coll:
            ad = getattr(idb, 'animation_data', None)
            if idb.library or idb.override_library or not ad:
                continue
            for fc in list(ad.drivers):
                try:
                    idb.path_resolve(fc.data_path)
                except ValueError:
                    log('driver', idb.name, fc.data_path, 'targets a missing property, removed')
                    ad.drivers.remove(fc)

    if rel == 'Papillon/papillon11.blend':
        img = bpy.data.images.get('metro-panorama-large.png')
        if img and missing(img):
            bpy.data.images.remove(img, do_unlink=True)
            world = bpy.data.worlds.new('Neutral studio')  # 5.x worlds always have a node tree
            world.node_tree.nodes['Background'].inputs[0].default_value = (.45, .48, .53, 1)
            bpy.context.scene.world = world
            log('world', 'metro-panorama-large.png missing, replaced by neutral studio world')
        bpy.ops.file.pack_all()
        log('pack', 'packed all images into', rel)

    # Render outputs saved as Windows drive paths on the author's machine.
    for sc in bpy.data.scenes:
        fp = sc.render.filepath.replace('\\', '/')
        if ':/' in fp and '/Final/' in fp:
            new = '//../Final/' + fp.split('/Final/', 1)[1]
            log('render path', sc.name, sc.render.filepath, '->', new)
            sc.render.filepath = new


def point_libraries_at_copies(dest):
    """Linked .blend libraries -> their converted copies (same relative layout), if converted."""
    for lib in bpy.data.libraries:
        src = Path(bpy.path.abspath(lib.filepath)).resolve()
        try:
            copy = target / src.relative_to(root)
        except ValueError:
            continue
        if copy.exists():
            new = '//' + os.path.relpath(copy, dest.parent)
            if new != lib.filepath:
                log('library', lib.filepath, '->', new)
                lib.filepath = new


# --- 3. Convert, reopen, audit ----------------------------------------------------------------------
def audit():
    paths = sorted({p for p in bpy.utils.blend_paths(absolute=True, packed=False, local=True) if p})
    gone = [p for p in paths if not Path(p.replace('#', '0')).exists() and not Path(p).exists()]
    # Default cache folders (point caches, uncached ocean modifiers) are written on bake, not read.
    caches = [p for p in gone if '/blendcache_' in p or p.rstrip('/').endswith('cache_ocean')]
    gone = [p for p in gone if p not in caches]
    return dict(unused_cache_dirs=len(caches),scenes=len(bpy.data.scenes), objects=len(bpy.data.objects),
                libraries=[l.filepath for l in bpy.data.libraries],
                missing_libraries=[l.filepath for l in bpy.data.libraries
                                   if not Path(bpy.path.abspath(l.filepath)).exists()],
                missing_count=len(gone),
                missing_dirs=sorted({str(Path(p).parent.relative_to(root)) if p.startswith(str(root)) else
                                     str(Path(p).parent) for p in gone}),
                examples=gone[:5])


audit_file = target / 'audit.json'
report = json.loads(audit_file.read_text()) if audit_file.exists() and (ONLY or not FORCE) else {}
failed = []
for folder in FOLDERS:
    for path in sorted((root / folder).glob('*.blend')):
        rel = str(path.relative_to(root))
        if ONLY and rel not in ONLY:
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and not FORCE:
            print('Skipping existing', dest, flush=True)
            continue
        print('==== CONVERT', rel, flush=True)
        try:
            bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
            migrate(rel)
            before = (len(bpy.data.scenes), len(bpy.data.objects))
            bpy.ops.wm.save_as_mainfile(filepath=str(dest), compress=True, relative_remap=True)
            # relative_remap pointed libraries back at the sources; aim them at the converted copies.
            point_libraries_at_copies(dest)
            bpy.ops.wm.save_mainfile(compress=True)
            # Proxies (removed in 2.8x-3.x) become library overrides on load. Some butterfly overrides
            # come out without a hierarchy root; Blender repairs that on the next load but reports it as
            # an error. Re-save after each repairing load until the copy opens without errors.
            for attempt in range(4):
                print('==== REOPEN', rel, attempt, flush=True)
                try:
                    bpy.ops.wm.open_mainfile(filepath=str(dest), load_ui=False, use_scripts=False)
                    break
                except RuntimeError as e:
                    if attempt == 3 or Path(bpy.data.filepath) != dest:
                        raise
                    for line in str(e).splitlines():
                        log('override', line.strip())
                    log('override', 'hierarchy repaired on load, re-saving', rel)
                    bpy.ops.wm.save_mainfile(compress=True)
            r = audit()
            r['resaves'] = attempt
            r['counts_match'] = before == (r['scenes'], r['objects'])
            report[rel] = r
            print('==== AUDIT', rel, json.dumps(r), flush=True)
        except Exception:
            traceback.print_exc()
            failed.append(rel)
            report[rel] = dict(error=traceback.format_exc(limit=1))
        audit_file.write_text(json.dumps(report, indent=2))

if failed:
    raise SystemExit('Failed: ' + ', '.join(failed))
