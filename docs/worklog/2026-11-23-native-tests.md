# 2026-11-23 native tests pass in their documented environment

The native tests had drifted from production or from the shell they document.
This pass repaired the harnesses and ran all six under devkitPro MSYS, which is
what `docs/BUILD-INTEGRITY.md` names for the make-extracting test.

## Harness fixes

- `test_blend_order.py` extracted `draw_layer` from `g2d.c` but kept the older
  three-region `fx` stub. The production function has read `f->objwin` and
  looped `r < 4` since the OBJ-window change, so the generated C failed with
  `'fx' has no member named 'objwin'`. The stub now has the field, four
  regions (two pixels each) in all three drawables, and sets `objwin` with the
  window case. The three mutations are still rejected.
- `test_build_dependencies.py` extracts the dependency block from
  `engine/game.mk`, which now ends in a `$(FLAGS_SIG): FORCE` rule. `FORCE` is
  defined earlier in the real makefile, outside the extracted range, so the
  synthetic makefile failed with `No rule to make target 'FORCE'`. The
  synthetic makefile now declares `.PHONY: FORCE` and `FORCE:`.
- `test_save_import.py` passed the source path with Windows backslashes.
  MSYS GCC reads the source but then cannot find the header quoted beside it;
  the same command with `SOURCE.as_posix()` compiles. Paths are now POSIX.

## Result

Run from devkitPro MSYS (`CC=gcc python tests/native/<test>.py`):

| Test | Result |
| --- | --- |
| `test_blend_order.py` | 3/3 variants: production passed, both mutations rejected |
| `test_build_dependencies.py` | 1 test, OK (56.9 s) |
| `test_build_guard.py` | 6 tests, OK (12.3 s) |
| `test_save_import.py` | 10 tests, OK (6.6 s) |
| `test_script_input.py` | all cases passed |
| `test_transparent_tiles.py` | retained-cache checks passed |

`test_save_import.py` needs MSYS Python: the GCC there produces a DLL linked
against the MSYS runtime, which native Windows Python cannot load. That is an
environment fact, not an importer failure; the same test passes under
`C:\devkitPro\msys2\usr\bin\bash.exe`.

**O3DS_UNTESTED.** These are host tests of extracted production code; they do
not replace a run on the 3DS.
