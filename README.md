# Tile-Placement

Backtracking solver for a tile-placement puzzle:

- The input is a square “landscape” grid of color IDs (typically `1`–`4`) where `0` means empty.
- Placing a tile **removes** bushes by setting covered cells to `0`.
- The solver places tiles over each `tile_dim × tile_dim` block (default `4×4`) until the remaining
  counts of each color match the target counts.

## Run

From the repo root:

```bash
python Tile-Placement/Final_TilePlacement.py --input Tile-Placement/inputs/tilesproblem_1327003789161000.txt
```

Optional flags:

```bash
python Tile-Placement/Final_TilePlacement.py --input path/to/problem.txt --tile-dim 4 --no-print-grid
```

## Input file format

The solver expects three sections in the input file:

1) `# Landscape` followed by `N` lines describing an `N×N` grid.
   - The common format is one cell every 2 characters (a digit or a space, then a separator space).
   - A space means `0` (empty).

2) `# Tiles:` followed by one line with a Python-dict-like inventory:

```
{FULL_BLOCK=2, OUTER_BOUNDARY=3, EL_SHAPE=1}
```

3) `# Targets:` followed by 4 lines (colors `1`–`4`) in `k:v` form:

```
1:21
2:25
3:22
4:22
```

## Output

The script prints:

- the input grid (unless `--no-print-grid`)
- the solved grid
- `# Tiles:` lines describing the chosen tile type for each placed position
- execution time

## Notes on the “upgrade”

`Tile-Placement/Final_TilePlacement.py` was modernized to:

- avoid shallow-copy grid bugs (uses in-place placement + undo)
- remove the unused/broken AC3 scaffolding
- remove the NumPy dependency
- add `argparse` CLI + basic validation
