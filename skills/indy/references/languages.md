# Import parsing rules (map mode, milestone 2)

Planned coverage, regex/AST-lite, standard library only:

- TypeScript/JavaScript: import/export from, require(), dynamic import();
  resolve relative paths and index files; bare specifiers are external nodes.
- Python: import x, from x import y; resolve package directories.
- Java: import a.b.C; map packages to directories.
- Go: import blocks; module path from go.mod separates internal/external.
- Rust: use crate::, mod declarations.

Module granularity: folder/package by default, file level on drill-down.
External dependencies appear as boundary nodes, never expanded.
