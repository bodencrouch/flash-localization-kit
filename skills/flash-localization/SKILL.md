---
name: flash-localization
description: Audit and localize owned or authorized Flash SWFs, anchor compatible tag edits, and verify captions, artwork, buttons, and ActionScript in local playback.
---

# Flash localization

Read [workflow.md](references/workflow.md) for concrete commands, plan format and evidence requirements.

For each edition, identify the exact source by digest. Allocate separate paths for inputs, candidate SWFs and private working evidence. Treat media exports, decoded text, screenshots, saves, and file manifests as project data. Use synthetic examples when sharing a workflow.

Classify confirmed residual Japanese by surface:

- **Static and editable text**: read both field types back and check geometry, font coverage, wrap, color and transforms.
- **Vector and bitmap artwork**: locate the character definition and timeline placement. Check fills, bounds, placement, mask and hit records. Reproduce normal, hover and pressed states.
- **ActionScript**: tie each change to the consuming assignment and replay that scene. An edit to a string pool does not demonstrate that the visible field used it.
- **Audio**: group identical decoded streams before reviewing and preserve source-relative cue timing. An event sound may need runtime binding rather than one timestamp on the movie.

Parallelize read-only triage by title or surface and give each editor a distinct staged output. Serialize changes that touch the same build or manifest. Before integrating, rehash the live working build and verify the candidate against its original evidence. Qualify opening screenshots, source readback and timed gameplay results separately.
