# Flash Localization Kit

Tools and a field guide for translating Flash games from local SWF files. Inventory a build, carry an exact edit between compatible variants, and verify what changed in the player. The kit runs locally and produces evidence you can review before replacing a working build.

## Install

Python 3.10 or later is required. Run from a checkout with `python -m flashkit`, or install the command in a virtual environment.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install '.[images]'
flashkit --help
```

The image comparison command uses Pillow. Audio indexing uses locally installed FFmpeg and FFprobe. For editing text, exporting vector shapes and tracing scripts, install [JPEXS Free Flash Decompiler](https://github.com/jindrapetrik/jpexs-decompiler). Use a locally available player for native runtime checks.

## Commands

| Command | What it verifies |
| --- | --- |
| `flashkit inspect INPUT [-o OUTPUT]` | FWS/CWS structure, timeline tag addresses, and exact payload hashes. |
| `flashkit transplant SOURCE DONOR PLAN OUTPUT` | Expected source and donor anchors before writing a new SWF with a bounded set of tag replacements. |
| `flashkit compare-frames BEFORE AFTER [--mask X,Y,W,H] [--max-delta N]` | Changed pixel counts and maximum RGB channel delta outside the annotated edit regions. Repeat the mask option for several regions. |
| `flashkit scan-text INPUT [INPUT ...]` | Line addresses for kana and Han candidates in local text exports. Text itself stays out of the report. |
| `flashkit audio-index INPUT [INPUT ...]` | Full decoded audio groups by SHA-256, sample rate, channel count and layout. Each input needs one demuxable audio stream. |

`inspect` and `transplant` accept uncompressed FWS and zlib-compressed CWS. LZMA-compressed ZWS needs an independently verified conversion. `audio-index` accepts media that FFmpeg can demux, including FLV containers named with a `.swf` extension. A real SWF's event or streamed sound tags need to be exported and associated with their playback route first.

Inventory and evidence reports are JSON. The transplant command writes the SWF to the requested output path. Frame or audio verification that reports a failure returns a nonzero status. The SWF commands that write an output require a new path on a filesystem with hard-link support. The default decoded SWF size limit is 128 MiB. Retain a local copy of the exact source and donor until the verification is finished.

## Workflow

1. Hash the original and label the working version. Record edition and player details locally.
2. Export text, shapes, scripts, images and sounds as needed. Find the Japanese across these surfaces, including screens that appear only after opening a menu or finishing a scene.
3. Edit a working copy in JPEXS. Use an anchored transplant only when the donor payload and its dependencies are compatible with the destination.
4. Re-open the candidate. Check field bounds, fonts, masks, transforms, button hit areas and material states where relevant.
5. Replay the same native route in both versions. Compare matched animation frames and document what is still unverified.

The [detailed workflow](skills/flash-localization/references/workflow.md) has commands, plan format, and a publication checklist. To give a coding agent the procedure, copy the [Flash Localization skill](skills/flash-localization/) into its local skills directory and make the kit's command available.

## Repository contents

This repository contains source, docs, and programmatically generated test inputs. Put local captures, source media, exports, save files and receipts under an ignored working directory or outside the checkout.

```sh
python -m unittest discover -s tests -v
```
