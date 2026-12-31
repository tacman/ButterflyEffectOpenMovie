# Blender 5.3 migration: warnings log

Run on Blender 5.3.1 (6dba84d904e6), macOS, Apple M4 Pro, from the repository root:

    /Applications/Blender.app/Contents/MacOS/Blender -b -Y --python-exit-code 1 -P convert.py

All 12 source files convert. Each converted copy opens in a fresh Blender process without errors
and renders test frames (see the end of this file). Sources are not modified.
Every step that `convert.py` takes is printed with a `MIGRATE` prefix, so a new log can be grouped by cause with
`grep MIGRATE`.

## Warnings and errors, by cause

Counts are from one full run over all 12 files. **Source** means the message appears only while reading the original
2.71 file. **Converted** means it appears when opening the 5.3 copy.

| # | Message (as logged) | Count | Where | Cause | Status |
|---|---|---|---|---|---|
| 1 | *(no message: Blender hangs at 100% CPU loading `station-133-tunnel` and `station-135`)* | n/a | Metro/station-133, 135 (source) | **API/versioning change.** 2.7x had one active tracking track per clip. 5.x versioning gives every tracking object that pointer, even if the track belongs to another object (`DoorLeft`). `BKE_tracking_copy` then loops forever on the first depsgraph evaluation. This is why Tac's first 5.3 run stopped after `montage-t07` and never reached Credits. | **Fixed** in `convert.py`: a `load_post` handler points each tracking object at a track it owns before the first evaluation (32 `MIGRATE tracking` lines). Setting `tracks.active = None` instead segfaults 5.3.1. |
| 2 | `ERROR Blendfile corruption: Invalid, or multiple bhead with same old address value` | 368 | all files that are or link the 2.71 gecko/butterfly files (source) | **Legacy data.** 2.71 wrote some blocks with reused memory addresses, which the 5.x reader now checks. Blender keeps the first block and loads the file. | **Resolved by re-saving**: none appear when opening the 5.3 copies. |
| 3 | `Proxies have been removed from Blender (N proxies were automatically converted to library overrides…)` | 4 | station-133/135 (8 each), metro-tracking-A-41 and butterfly-silouhette-04 (1 each) (source) | **API change.** Proxies were removed in 3.x. | **Fixed by conversion**: Blender converts them and the copies are saved with library overrides. Linked libraries now point at the converted 5.3 copies (`MIGRATE library`), as the warning recommends. |
| 4 | `WARNING Inconsistency in library override hierarchy of ID …` then, on reopen, `Error: Missing library override hierarchy root data for ID 'GRHidden 3.001' …` (also Butterfly Armature_proxy, Body, Wings) | 16 + 16 | station-133/135 | **Legacy data / proxy conversion.** The two butterfly proxies (`Hidden 3` collection from Papillon) come out without a hierarchy root. Blender repairs this on load, but `open_mainfile` reports the repair as an error. | **Fixed** in `convert.py`: re-save after each repairing load (2 re-saves) until the copy opens cleanly. Recorded as `resaves` in `audit.json`. |
| 5 | `ERROR ID user decrement error: OBArmature (from …/Gecko/gecko-45.blend): 0 <= 0` | 14 | station-133/135 (source) | **Legacy data**, part of the proxy→override conversion of the `Gecko_Proxy_S1` rig. | **Resolved by re-saving**: not present on the 5.3 copies. |
| 6 | `WARNING Invalid driver on Key 'Key' - key_blocks["Breath in"].value[0]` | 12 | all gecko files, metro-tracking-A-41 | **Legacy data.** The gecko eye/mouth mesh (`Sphere.008`) has a driver on a shape key named "Breath in" that no longer exists on that mesh. It never drove anything, in 2.71 either. | **Fixed** in `convert.py`: drivers whose target property doesn't exist are removed from local data (14 `MIGRATE driver`). The working `BigBelly` driver is untouched. |
| 7 | Missing `Gecko/textures/gecko-05-skin.png` | 5 files | all gecko files | **Missing texture**, but no material or texture uses it (orphan image datablock). | **Fixed**: removed when unused (`MIGRATE texture … missing and unused, removed`). The skin uses `gecko-skin.png`, which is present. |
| 8 | Missing `metro-panorama-large.png` | 1 | Papillon/papillon11 | **Missing texture** (world panorama, not in upstream repo). | **Kept from the 4.3 migration**: replaced by a neutral studio world. The old `World.use_nodes = True` raised a 5.x DeprecationWarning (removed in 6.0) and was dropped, since 5.x worlds always have a node tree. |
| 9 | Missing `GroundConcreteFloorDirty_01{,_NRM,_SPEC}.jpg`, `GrungeBottom_04.jpg`, `WallConcreteBare_06_{NRM,SPEC}.jpg` | 44 image blocks | metro-tracking-A-41, station-133/135 | **Missing texture, licensing.** `readme.txt` says these staircase concrete textures couldn't be released under CC and can be replaced by a plain dark grey. | **Replaced with CC0**: `convert.py` writes 64 px grey stand-ins; `cc0_textures.py` then points them at Poly Haven CC0 textures in `Metro/textures/cc0/` (credits there), with each `_SPEC` input fed by the inverted roughness map. Applied to the committed copies of metro-tracking-A-41 and both station files. The author's mapping (about three tiles across the 70 m platform) and darkening are kept, so the effect is subtle. |
| 10 | Missing `textures/cokecan-smile.jpg` | 2 | station-133 only | **Missing texture** (not in upstream repo; station-135 no longer uses it). | **Stand-in**: relinked to `cokecan.jpg`. |
| 11 | Missing `Hole/Hole-In-The-Wall-C.png`, `Hole/normals-A1.jpg`, `normals-B.png`, `normals-C.png` | 4 | station-133 only (`Hole` material) | **Missing texture** (whole `Metro/Hole` folder not in upstream repo; station-135 dropped the material). | **Stand-in**: generated grey / flat normal. |
| 12 | Missing `Metro/MovieClips/Ligne1/MVI_0129.MOV` (+ its proxy frame) | 2 | metro-tracking-A-41 | **Missing source footage.** Live-action metro plate that shot S1 tracks onto. Not in upstream repo (only `MVI_9347.MOV` is). | **Open**: the 3D layer renders, but the shot can't be composited as in the film without this plate. Unused proxy-frame image removed. |
| 13 | Render output `Z:/~~Blender/~EffetPapillon/Final/Credits/…` | 2 scenes | credits-montage (`Start`, `End`) | **Path from the author's Windows machine.** | **Fixed**: rewritten to `//../Final/Credits/…`. |
| 14 | Library paths stored as `//..\Gecko\gecko-45.blend` | 13 | station-133/135, metro-tracking-A-41, butterfly-silouhette-04 | **Linked-library paths** (Windows separators). 5.3 normalises them on load. `relative_remap` then pointed the copies back at the sources. | **Fixed**: copies link the converted libraries with `//../Gecko/…`, so the `converted/5.3` tree is self-contained apart from textures and sounds (which link back to the originals). |
| 15 | `WARNING Dependency cycle detected` / `Detected N dependency cycles` | 53 | gecko-v4-49 (`Body` ↔ `Body Bend` bones via an Action constraint), metro-tracking-A-41 and station-133 (`CokeCan.*` rotation driver reads the can's own transform) | **Authoring in the source**: rig and driver designs that read their own result. 2.7x evaluated them the same way without reporting it. | **Accepted, unchanged.** Renders look right. Changing the rigs would change the animation. |
| 16 | `WARNING Region type N missing in space type "Graph"/"Info"/"Userpref"` | 22 | most files (source) | **Legacy UI data** (2.7x editor regions). | Harmless. Blender drops them, and `convert.py` loads without UI. |
| 17 | `WARNING ID name 'LIlib' … is found more than once` / `ID has been renamed to 'LIlib.004'` | 8 | station-133/135 (source) | **Legacy data**: several library datablocks share the name `lib`. | Harmless. Renamed automatically, and the paths are unaffected. |
| 18 | Cache folders `Metro/cache_ocean`, `blendcache_station-13x/` | 2 per station file | station-133/135 | Default **bake folders**. The ocean modifiers are not cached (computed live), and the particle systems are static hair. | Not needed. Listed as `unused_cache_dirs` in `audit.json`, not as missing. |
| 19 | `Error: Not freed memory blocks: 424, total unfreed memory 0.13 MB` | 1 | end of run | Blender's leak report at exit in background mode. | Harmless. |
| 20 | *(no message: texts and annotations missing from the copies, including `copy_butterflies.py`)* | 10 texts, 14 annotations | station-133/135, papillon, gecko files | **Load option.** Loading without UI (`load_ui=False`) drops datablocks whose only users were saved editors: the author's notes, `Scenes.txt`, the butterfly-cloud script and viewport annotations. | **Fixed**: given a fake user before saving (`MIGRATE keep`). Two texts pointed at external files on `Z:/`; their file path is cleared so they stay internal texts instead of showing as missing. |
| 21 | *(no message: butterflies flap in place / wrong action in S04, S07, S18; gecko S2 and S11 idle)* | 11 objects | station-133/135, butterfly-silouhette-04 | **Proxy→override conversion.** The NLA tracks and active actions the author set on proxies are kept at conversion, but after save and reload the overrides fall back to the library's own tracks. One local action used only by a proxy was dropped. | **Fixed**: after the clean reopen, `convert.py` reads the source NLA with `legacy_blend.py` (a pure-Python 2.7x `.blend` reader), mutes the library tracks, rebuilds the author's tracks and strips (same frames, scale, repeat, blend, extrapolation, influence) with an action slot, and re-saves (`MIGRATE nla`). A dry-run compare is stored as `nla_differs_from_source` in `audit.json`: empty for all 12 files. |

## Test renders (fresh process, Metal GPU, 25% resolution, 16 samples, written outside the repo)

| File | Scene @ frame | Result |
|---|---|---|
| Papillon/papillon11 | Scene @ 40 | butterfly in neutral world |
| Gecko/gecko-45, 47-v2, v3-48, v4-49, winged-gecko-52 | Scene @ 10 | gecko with skin, eye, paint and wing textures |
| Metro/metro-tracking-A--41 | S1 @ 2900, S2 @ 3080 | metro set + gecko (S1 lacks the footage plate, #12) |
| Metro/station-133-tunnel | S16 GeckoWings @ 1150 | tunnel |
| Metro/station-135 | S04 @ 900, S07 @ 2100, S08 cloud @ 2400, S11 @ 1100, S14 @ 1000, S17 @ 100 | station, butterflies, flood |
| Credits/butterfly-silouhette-04 | Scene @ 100 | title with butterfly |
| Credits/credits-montage | Start @ 20, End @ 50 | title cards (EEVEE) |
| Metro/montage-t07 | Scene @ 3100 | magenta: the edit's image strips under `Final/` don't exist yet |

## What is still missing for the full film

`Metro/montage-t07.blend` is the edit: 7489 frames at 24 fps (5 min 12 s), 46 picture strips (39 image sequences, 7 AVI movies) and 31 sound strips.
The sounds are all present. The picture strips read rendered frames and AVI files under `Final/`, which is not in the
repository.

- **18 of the 46 picture strips match a scene in the repo** by output path (S01-D1, S02.2, S07, S08A, S11A,
  S12B, S14D, S15B2, S16H, S16T, S18, S091G, credits butterfly and end). Rendering those scenes to their saved output
  paths fills those strips directly.
- **Most of the rest come from shots that exist in the repo, but in a file version that isn't**: `station132` (S04F),
  `M122`/`M125` (S2, S13), tracking take `T38` (S01-A6), `D70`/`D90`/`D109` takes (S11B, S16f, S0901A4) and AVI
  renders (S05, S09B, S10, S901C). The edit needs those strips relinked to renders of the repo's own versions of these
  shots, checking framing, timing and order against the finished film.
- **No scene renders** `S1B-9` (opening 448 frames), `S4B`/`S4D`, `S12`, `S15K` or `S17A`. Their sources need identifying
  in the repo first.
- **Missing sources**: the `MVI_0129.MOV` plate (S1), `cokecan-smile.jpg`
  and `Metro/Hole/*` (station-133 only).
- **Render cost**: the station scenes are Cycles at 1280×720. Final quality needs far more than the 16 test samples,
  so the full render should run in the background, shot by shot, into `Final/`.

## Baku readiness

Tested on 2026-12-31 against the converted copies, one Baku session per file, rendering the same scene and frame as the
stock test above.

**Baku 0.7.5** (`/Users/tac/sites/rph/var/blender-study/baku`):

| Works | Blocked |
|---|---|
| `papillon11` and `butterfly-silouhette-04` open, validate and render on GPU (first frame 92 s cold, then 0.23 s warm). | All five gecko files: `Cannot copy scene 'Scene' rigid body`. The scene has an empty RigidBodyWorld (no collection, no objects). Removing it in `convert.py` would unblock them. |
| `montage-t07` opens (EEVEE, sequencer). | metro-tracking and both station files: static hair particle systems (`Station Sol.002`, `Plane-Stones`) are refused. |
| | `credits-montage`: `Start` fails with `reload_digest_mismatch` at `Scene.customdata_mask.vmask` (scene `End`), and `End` is refused with "The scene has no camera" although it is a sequencer-only scene. |

**Baku dev** (`baku-dev`, `ba 0.7.5 (443e6aa-dirty)`, Blood 0.0.26):

- All 12 files open. Hair and the empty rigid body world no longer block.
- **Skinned characters don't render.** The butterfly and gecko meshes are dropped with "unsupported modifier 'Armature': unsupported armature settings (e.g. bone envelopes)", "ambiguous rig names" or "saved pose is stale". This is the main blocker for the film.
- Unsupported modifiers: Shrinkwrap (301 warnings), Mirror ("unsupported mirror owner"), Bevel.
- Unsupported compositor nodes: Vector Blur, Movie Distortion, Movie Clip, Mask.
- External textures render magenta (the open textures issue).
- `montage-t07` renders a default cube instead of the sequencer. `credits-montage` stops with "expected an active camera".
- No way to choose the active scene: `script.run` is gone and `render.frame`'s `scene` is only a guard. Multi-scene files (station-135 has 17 scenes) render whichever scene was saved active. A one-scene copy of S07 renders, but the camera framing is wrong: Camera S7 uses Copy Location and Track To constraints that target the override armature `Butterfly Armature_proxy`, which dev doesn't seem to evaluate like stock.

**Python to port to Blood**: one script. `copy_butterflies.py` (166 lines, in both station files) built the S08
butterfly cloud with `bpy.ops` (group instances, proxies, follow-path curves). Its result is already saved in the files
(S08 has 18 path curves), so it is only needed to rebuild the cloud. The other texts are notes. All 46 scripted drivers
in station-135 (5 to 8 in the other files) are simple expressions, and `convert.py` runs on stock Blender only.

### Upstream issues worth filing (drafts, not posted)

1. **Sequencer-only scenes need a camera** (0.7.5 and dev). `credits-montage.blend` scene `End` has only strips. Stock Blender renders it. Baku refuses it ("no camera" / "expected an active camera").
2. **`reload_digest_mismatch` at `Scene.customdata_mask.vmask`** (0.7.5) on a two-scene file, after rendering the first scene.
3. **Empty RigidBodyWorld blocks scene copy** (0.7.5): `Cannot copy scene 'Scene' rigid body` when the world has no collection.
4. **Armature modifier unsupported for envelope / multi-rig setups** (dev). Characters vanish instead of rendering in rest pose, with only a warning.
5. **Constraints that target a library-override armature** (dev): camera framing differs from stock.
6. **Sequencer scenes render the 3D view** (dev): `montage-t07` gives a default cube.
7. **No active-scene selection** (dev): there is no replacement for 0.7.5's `script.run` scene switch.
