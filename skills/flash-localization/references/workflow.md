# Localizing a Flash game

## Inventory and export

When a file could be a video named `.swf`, inspect its signature before choosing a parser. Store observations and exports under an ignored directory. Keep backups and player profiles away from generated artifacts.

```sh
mkdir -p .work/input .work/exports .work/candidates
flashkit inspect .work/input/sample.swf -o .work/source-inventory.json
ffdec -importAssets yes,local -onerror abort -export text,shape,script .work/exports .work/input/sample.swf
ffdec -importAssets yes,local -onerror abort -selectid 42 -export shape .work/exports/selected .work/input/sample.swf
```

Check `ffdec -help -export` or the [FFDec command reference](https://github.com/jindrapetrik/jpexs-decompiler/wiki/Commandline-arguments) for your installed version. Exports are private project data even when the exported file contains only text or SVG. Follow a title's sprite, frame, depth and character IDs from the visual evidence to its definition. Investigate external language files, child movies, embedded scripts, graphics and audio separately. Run `flashkit scan-text` on explicit exported files to locate kana and Han line addresses. Han-only lines need language review, and kana in scripts can be a name or identifier. Pass `--encoding cp932` only when the export is known to use that encoding. Zero Japanese in text tags leaves those other surfaces unaudited.

## Produce a candidate

For a new translation, create a candidate in JPEXS and export the affected definitions again. Check font encodings, widths, rectangles and transforms. ASCII and Unicode string storage can vary by SWF version and tag. Leave unresolved records with an exact character ID or script location and a reason.

For artwork, isolate the text-bearing contours from decorative geometry. Record how the new glyphs fit the original layout. Buttons can reuse visible contours in the hit-test state. Preserve those original hit records explicitly when changing visual glyphs, and verify the cursor and interaction in each relevant state.

Use `transplant` when a verified donor already contains the desired payload and you have proven the destination uses compatible IDs and dependencies. It does not import fonts, remap character IDs, infer placement, or rewrite a program. Do not move a definition or an ActionScript block if its dependencies or references are unverified. If the variants carry different scripts, keep each variant's script data unless deliberately changing it.

```sh
flashkit inspect .work/candidates/donor.swf -o .work/donor-inventory.json
flashkit transplant .work/input/sample.swf .work/candidates/donor.swf .work/plan.json .work/candidates/output.swf
flashkit inspect .work/candidates/output.swf -o .work/output-inventory.json
```

A plan has `schema_version` set to 1 and a `replacements` array. Each replacement supplies a numeric `code` and a `source` and `donor` object. Each object contains a `path` array of zero-based indices within its tag list and a full `payload_sha256` copied from that file's fresh inventory. A path such as `[4, 2]` addresses the third child tag of the fifth root tag in a DefineSprite. Do not reuse indices from a different build. The tool copies whole donor tag records; it preserves unrelated decoded tag bytes and updates enclosing lengths. CWS outputs are recompressed.

## Verify the game

- Record the versions and digests, save state, viewport, input sequence, timestamps or timeline positions, and UI states tested.
- Use a separate player profile or disposable environment with networking disabled for untrusted legacy content. Avoid applying verification saves to a real profile.
- Align frames to the same scene, animation phase, window geometry and cursor state. If a control requires an unlocked state, reproduce it from a disposable authorized save.
- Mask only the intended glyph regions and any explicitly documented pointer regions. Inspect the masks and translated crop separately. A changed region outside all masks warrants investigation even if the text reads correctly.

```sh
flashkit compare-frames .work/before.png .work/after.png --mask 110,48,220,40 --max-delta 1
tesseract .work/label-crop.png stdout -l eng --psm 7
```

OCR can miss outlined text or misread a pointer over a letter. Use the crop and original placement evidence to resolve that. Report exactly which frames, hover states, and transitions you witnessed.

## Audio and subtitle evidence

Deduplicate full decoded audio before review. Keep each container's own timeline. For true SWF movie or sound tags, extract and verify the exact payload with the event linkage, frame and trigger. For media that FFmpeg can read, index native-rate audio and then decode a review track as needed.

```sh
flashkit audio-index .work/input/sample-a.flv .work/input/sample-b.flv > .work/audio-index.json
ffmpeg -nostdin -i .work/input/sample-a.flv -map 0:a:0 -ar 16000 -ac 1 .work/review.wav
ffprobe -v error -show_packets -show_entries packet=pts_time,duration_time -of json .work/review.en.vtt
ffmpeg -nostdin -i .work/input/sample-a.flv -vf "subtitles=.work/review.en.vtt" -an .work/caption-preview.mp4
```

Speech detectors and automatic language identification are triage. Corroborate a line with listening or repeatable transcription across independent windows. Leave uncertain intervals uncued. Match the English wording, cue interval, visible rendering, and exact source digest. For event-bound sound, record a sound-relative timestamp and the runtime trigger separately. If the game randomly selects variants, avoid treating a sound-relative subtitle as a whole-movie subtitle.

## Evidence and publication

Use one receipt per edited edition and target, including source hash, candidate hash, verified anchor, reason for any unrelated differences, runtime route, and remaining work. Stage each candidate in its own directory and rehash both sides immediately before replacement. Keep a rollback copy outside the output path.

Publish tooling from a clean repository with neutral synthetic fixtures. Review every staged path and the full staged diff for source media, filenames, absolute paths, extracted strings, transcripts, screenshots, retained saves, manifests, and credentials. Review committed history before a public push. Ignore patterns are a second line of defense.

Format references: [FFDec commands](https://github.com/jindrapetrik/jpexs-decompiler/wiki/Commandline-arguments), [FFprobe packets](https://ffmpeg.org/ffprobe.html), and [FFmpeg hash muxer](https://ffmpeg.org/ffmpeg-formats.html).
