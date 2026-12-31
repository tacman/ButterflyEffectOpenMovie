# The Butterfly Effect by PatriceBX

[Source](https://github.com/PatriceBX/ButterflyEffectOpenMovie) · [Finished film](https://www.youtube.com/watch?v=9gZUHSNthGE&t=7s). Retain the upstream CC BY-SA notice and see readme.txt and film credits for individual exceptions.

Open Butterfly-4.3.blend for the packed butterfly. The missing metro panorama was replaced with neutral lighting. Butterfly-preview.mp4 is a silent Cycles test of frames 1–80 with wider framing. Other 4.3 copies are structural conversions only. The gecko reported legacy data warnings and a missing gecko-05-skin.png. The edit needs rendered sequences under Final. No complete film render yet.

From the repository root on macOS run:

    /Applications/Blender.app/Contents/MacOS/Blender -b -Y --python-exit-code 1 -P convert.py

Tested on 4.3.2 with four source files. Blender 5.3 is untested. Writes converted/5.3 on 5.3, skips existing copies, reopens each new file and records object counts and missing paths in audit.json. Keep the original directory layout for relative links. Review the audit locally before sharing as it contains local paths.
