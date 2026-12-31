# The Butterfly Effect by PatriceBX

[Source](https://github.com/PatriceBX/ButterflyEffectOpenMovie) · [Finished film](https://www.youtube.com/watch?v=9gZUHSNthGE&t=7s). Retain the upstream CC BY-SA notice and see readme.txt and film credits for individual exceptions.

Open Butterfly-4.3.blend for the packed butterfly. The missing metro panorama was replaced with neutral lighting. Butterfly-preview.mp4 is a silent Cycles test of frames 1–80 with wider framing. Other 4.3 copies are structural conversions only. The gecko's missing gecko-05-skin.png was an unused image and is dropped. The edit needs rendered sequences under Final. No complete film render yet.

From the repository root on macOS run:

    /Applications/Blender.app/Contents/MacOS/Blender -b -Y --python-exit-code 1 -P convert.py

Add `-- --force` to rebuild existing copies, or `-- --only Metro/station-135.blend` to convert one file. Tested on 4.3.2 with four source files and on 5.3.1 with all twelve. The script writes converted/<version> (for example converted/5.3) and never touches the sources. It reopens each new file and records object counts, missing paths and re-saves in audit.json. Keep the original directory layout for relative links. Converted files link the converted gecko and butterfly libraries, and link textures and sounds back to the originals. Review the audit locally before sharing, because it contains local paths.

On 5.3, convert.py also works around a hang in the station files caused by stale motion-tracking data. It repairs the library overrides that replace the old proxies, removes a dead shape-key driver and orphaned images, fixes Windows render paths, and puts dark grey stand-ins in place of the non-CC staircase textures. See MIGRATION-5.3-warnings.md for every warning with its cause and status, the test renders, and what is still missing to render the edit (montage-t07) as the full film.
