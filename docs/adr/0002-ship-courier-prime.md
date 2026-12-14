# Ship Courier Prime with the package

Labels used to be drawn in Courier, which ships only with macOS, so on Linux and Windows they fell back to Pillow's built-in font and looked different. Since label designs are public API that other lab tools call (ADR 0001), a label should look the same wherever it's drawn. The package therefore ships Courier Prime (SIL Open Font License, credited in NOTICE) and uses it for every design. Courier Prime keeps the Courier look, and its heavier strokes print solidly at tape-printer resolution, where Courier's one-dot strokes risked printing faint.
