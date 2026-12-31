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

sys.path.insert(0, str(Path(__file__).resolve().parent if '__file__' in globals() else Path.cwd()))
from legacy_blend import LegacyBlend  # noqa: E402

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


# --- 2b. Data that only the saved UI kept alive, and NLA dropped by the proxy conversion -------------
def keep_ui_only_data():
    """Texts (copy_butterflies.py, scene notes) and annotations are used only by editors in the saved UI.
    convert.py loads without UI, so they would drop to zero users and not be saved."""
    for coll in (bpy.data.texts, getattr(bpy.data, 'annotations', [])):
        for idb in coll:
            if idb.library is None and not idb.use_fake_user:
                idb.use_fake_user = True
                log('keep', type(idb).__name__, idb.name, 'kept with a fake user (only the UI used it)')
    for t in bpy.data.texts:
        if t.library is None and t.filepath and not Path(bpy.path.abspath(t.filepath)).exists():
            log('keep', 'Text', t.name, 'external file', t.filepath, 'is gone; kept as an internal text')
            t.filepath = ''


def _signature(tracks):
    return [(t['mute'], [((s['action'] or (None,))[0], round(s['start'], 1)) for s in t['strips']]) for t in tracks]


def _current(ad):
    # Library tracks that restore_nla muted on an override are not part of the authored set-up.
    return [dict(mute=t.mute, strips=[dict(action=(s.action.name,) if s.action else None, start=s.frame_start)
                                      for s in t.strips]) for t in ad.nla_tracks
            if not (t.mute and t.is_override_data and t.id_data.override_library)] if ad else []


def _slot(owner, action):
    if action is not None and getattr(owner, 'action_slot', 1) is None and getattr(action, 'slots', None):
        owner.action_slot = next((sl for sl in action.slots if sl.target_id_type == 'OBJECT'), action.slots[0])


def restore_nla(path, rel, dry=False):
    """Rebuild rigs' NLA tracks and active actions from the legacy source where conversion changed them.
    Runs on the reopened copy: overrides converted from proxies don't record their NLA edits, so the
    library's tracks come back on reload. Returns the names of objects that differed."""
    try:
        legacy = LegacyBlend(str(path)).object_nla()
    except ValueError:
        return []
    appended, differed = {}, []

    def action(ref):
        if not ref:
            return None
        name, lib = ref
        if lib:
            for a in bpy.data.actions:
                if a.name == name and a.library and Path(a.library.filepath.replace('\\', '/')).name == Path(lib).name:
                    return a
            log('nla', rel, 'linked action', name, 'from', lib, 'not found')
            return None
        a = bpy.data.actions.get((name, None)) or appended.get(name)
        if a is None:
            with bpy.data.libraries.load(str(path), link=False) as (src, dst):
                dst.actions = [name] if name in src.actions else []
            if dst.actions and dst.actions[0]:
                a = appended[name] = dst.actions[0]
                log('nla', rel, 'local action', name, 'dropped on load, appended from source as', a.name)
        return a

    for name, want in legacy.items():
        ob = bpy.data.objects.get((name, None))
        if ob is None or not want['tracks'] and not want['action']:
            continue
        ad = ob.animation_data or ob.animation_data_create()
        changed = []
        if dry:
            cur = ad.action.name if ad.action else None
            if _signature(want['tracks']) != _signature(_current(ad)) or (want['action'] and cur != want['action'][0]):
                differed.append(name)
            continue
        if _signature(want['tracks']) != _signature(_current(ad)):
            for t in list(ad.nla_tracks):
                if ob.override_library and t.is_override_data:
                    t.mute = True          # tracks inherited from the library can only be muted
                else:
                    ad.nla_tracks.remove(t)
            for wt in want['tracks']:
                t = ad.nla_tracks.new()
                t.name = wt['name']
                for ws in wt['strips']:
                    act = action(ws['action'])
                    if act is None:
                        continue
                    st = t.strips.new(ws['name'] or act.name, int(ws['start']), act)
                    _slot(st, act)
                    st.use_sync_length = False
                    st.action_frame_start, st.action_frame_end = ws['actstart'], ws['actend']
                    st.scale, st.repeat = ws['scale'], ws['repeat']
                    st.frame_start, st.frame_end = ws['start'], ws['end']
                    st.blend_in, st.blend_out = ws['blendin'], ws['blendout']
                    st.blend_type, st.use_reverse, st.mute = ws['blend'], ws['reverse'], ws['mute']
                    try:
                        st.extrapolation = ws['extend']
                    except Exception:
                        pass
                    if ws['use_influence']:
                        st.use_animated_influence, st.influence = True, ws['influence']
                t.mute = wt['mute']
            changed.append('%d tracks' % len(want['tracks']))
        cur = ad.action.name if ad.action else None
        if want['action'] and cur != want['action'][0]:
            act = action(want['action'])
            if act is not None:
                ad.action = act
                _slot(ad, act)
                changed.append('active action ' + act.name)
        if changed:
            log('nla', rel, name, 'override' if ob.override_library else 'local', 'restored from source:', ', '.join(changed))
            differed.append(name)
    return differed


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
            keep_ui_only_data()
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
            if restore_nla(path, rel):
                bpy.ops.wm.save_mainfile(compress=True)
                bpy.ops.wm.open_mainfile(filepath=str(dest), load_ui=False, use_scripts=False)
            r = audit()
            r['resaves'] = attempt
            r['nla_differs_from_source'] = restore_nla(path, rel, dry=True)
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
