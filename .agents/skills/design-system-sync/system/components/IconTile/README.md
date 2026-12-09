A glyph for what something is, in a small white tile, with an optional round seal on its corner for the state it is in. Two ideas in very few pixels, for empty states and lists.

**You provide:** `glyph` (`inputs`, `optimizer`, `scenario`, `search`, or `agent` for connecting an AI agent), optionally `seal` (`best`, `done`, `draft` or `lock`), `size` in px (default 44) and `label`.

- Glyphs are drawn from the results' own marks: conversion bars in pine-mid, income bars in stone, the logo's rising bars with a dashed bar for the year still to come.
- Seals: `best` is the slider's diamond (most savings), `draft` the dashed outline (not yet), `done` a check, `lock` sign in. Ember is kept for costs and is not a seal here.
- The tile is decorative unless given a `label`; leave it out when the words beside the tile say the same.
- The seal has a 2px white ring, so place tiles on white cards.
