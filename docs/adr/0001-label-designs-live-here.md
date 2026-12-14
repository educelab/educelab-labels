# Label designs live in educelab-labels

educelab-devices printers take finished images and do no layout (its ADR 0010), so every program that prints labels needs label designs from somewhere. This package is that shared home: designs such as `educelab.labels.tape.tape_label()` are public API that other lab tools call directly, rather than copying layout code or adding it to educelab-devices.

## Consequences

- A change to a design's signature affects other projects, not only the `el-*` commands.
- Printing stays in educelab-devices, so this package needs it only through the optional `[printer]` extra.
