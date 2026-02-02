"""
Tile Placement solver.

This script reads a landscape grid, tile inventory, and target color counts from an input file,
then uses backtracking to place tiles on the landscape (turning covered cells into 0) until the
remaining counts of each color match the target.

Compared to the original version, this file:
  - fixes shallow-copy bugs that accidentally mutated previous states
  - removes unused/incorrect AC3 scaffolding
  - removes the NumPy dependency
  - adds a small CLI (`--input`, `--tile-dim`) and better validation
  - avoids an infinite recursion edge-case by iterating with a bounded location index
"""

from __future__ import annotations

import argparse
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

DEFAULT_NUM_COLORS = 4
DEFAULT_TILE_DIM = 4


@dataclass
class TileType:
    name: str
    count: int

    def __str__(self) -> str:
        return f"Tile: {self.name}. Count: {self.count}."


class TileInput:
    def __init__(self, file_path: Path, *, num_colors: int = DEFAULT_NUM_COLORS):
        self.path = file_path
        self.num_colors = num_colors
        self.lines = self.path.read_text(encoding="utf-8").splitlines()

        self.land_idx, self.tile_idx, self.target_idx = self._get_section_indexes()
        self.land_size = self._infer_land_size()
        self.land_arr = self._parse_landscape()
        self.tiles = self._parse_tiles()
        self.targets = self._parse_targets()

    def _get_section_indexes(self) -> Tuple[int, int, int]:
        land_idx = tile_idx = target_idx = -1
        for i, line in enumerate(self.lines):
            if line.startswith("# Landscape"):
                land_idx = i + 1
            elif line.startswith("# Tiles:") and tile_idx == -1:
                tile_idx = i + 1
            elif line.startswith("# Targets:"):
                target_idx = i + 1

        if land_idx == -1 or tile_idx == -1 or target_idx == -1:
            raise ValueError("Input file must contain '# Landscape', '# Tiles:', and '# Targets:' sections.")

        return land_idx, tile_idx, target_idx

    def _infer_land_size(self) -> int:
        first_land_line = self.lines[self.land_idx]
        # Original inputs commonly store one cell every 2 chars (digit or space + separator space).
        # `(len+1)//2` works with or without a trailing space.
        size = (len(first_land_line) + 1) // 2
        if size <= 0:
            raise ValueError("Could not infer landscape size from the first landscape row.")
        return size

    def _parse_landscape(self) -> List[List[int]]:
        land_lines = self.lines[self.land_idx : self.land_idx + self.land_size]
        if len(land_lines) != self.land_size:
            raise ValueError("Landscape section does not contain a full square grid.")

        grid: List[List[int]] = [[0] * self.land_size for _ in range(self.land_size)]

        for row_idx, row in enumerate(land_lines):
            for col_idx in range(self.land_size):
                char_pos = 2 * col_idx
                if char_pos < len(row) and row[char_pos].isdigit():
                    grid[row_idx][col_idx] = int(row[char_pos])

        return grid

    def _parse_tiles(self) -> List[TileType]:
        line = self.lines[self.tile_idx].strip()
        line = re.sub(r"[{}]", "", line)
        parts = [p.strip() for p in line.split(",") if p.strip()]
        tiles: List[TileType] = []
        for part in parts:
            key, val = part.split("=", 1)
            tiles.append(TileType(key.strip(), int(val.strip())))
        return tiles

    def _parse_targets(self) -> Dict[str, int]:
        target_lines = self.lines[self.target_idx : self.target_idx + self.num_colors]
        if len(target_lines) < self.num_colors:
            raise ValueError(f"Targets section must contain at least {self.num_colors} lines.")

        targets: Dict[str, int] = {}
        for line in target_lines:
            key, val = line.split(":", 1)
            targets[key.strip()] = int(val.strip())
        return targets


class Landscape:
    def __init__(self, tile_input: TileInput, *, tile_dim: int = DEFAULT_TILE_DIM):
        self.grid = tile_input.land_arr
        self.tiles = tile_input.tiles
        self.targets = tile_input.targets
        self.land_size = tile_input.land_size
        self.tile_dim = tile_dim

        if self.land_size % self.tile_dim != 0:
            raise ValueError(
                f"Landscape size ({self.land_size}) must be divisible by tile dimension ({self.tile_dim})."
            )

        self.current = self.count_colors(self.grid)
        self.solution_map: Dict[str, str] = {}
        self.locations = list(self._iter_locations())

    def _iter_locations(self) -> Iterable[Tuple[int, int]]:
        # Preserve the original scan order (down rows first, then across columns).
        for start_col in range(0, self.land_size, self.tile_dim):
            for start_row in range(0, self.land_size, self.tile_dim):
                yield start_row, start_col

    def count_colors(self, grid: List[List[int]]) -> Dict[str, int]:
        color_dict: Dict[str, int] = {k: 0 for k in self.targets.keys()}
        for row in grid:
            for val in row:
                if val != 0:
                    key = str(val)
                    color_dict[key] = color_dict.get(key, 0) + 1
        return color_dict

    def has_reached_target(self) -> bool:
        return all(self.current.get(k, 0) == v for k, v in self.targets.items())

    def _tile_cells(self, tile_name: str, start_row: int, start_col: int) -> Iterable[Tuple[int, int]]:
        d = self.tile_dim
        if tile_name == "FULL_BLOCK":
            for i in range(d):
                for j in range(d):
                    yield start_row + i, start_col + j
            return

        if tile_name == "OUTER_BOUNDARY":
            for i in range(d):
                for j in range(d):
                    if i == 0 or i == d - 1 or j == 0 or j == d - 1:
                        yield start_row + i, start_col + j
            return

        if tile_name == "EL_SHAPE":
            for i in range(d):
                for j in range(d):
                    if i == 0 or j == 0:
                        yield start_row + i, start_col + j
            return

        raise ValueError(f"Unknown tile type: {tile_name}")

    def can_place_tile(self, tile: TileType, start_row: int, start_col: int) -> bool:
        if tile.count <= 0:
            return False

        if start_row < 0 or start_col < 0:
            return False
        if start_row + self.tile_dim > self.land_size or start_col + self.tile_dim > self.land_size:
            return False

        removed: Dict[str, int] = {}
        for r, c in self._tile_cells(tile.name, start_row, start_col):
            val = self.grid[r][c]
            if val != 0:
                key = str(val)
                removed[key] = removed.get(key, 0) + 1

        for color, target in self.targets.items():
            if self.current.get(color, 0) - removed.get(color, 0) < target:
                return False

        return True

    def place_tile(self, tile: TileType, start_row: int, start_col: int) -> List[Tuple[int, int, int]]:
        changed: List[Tuple[int, int, int]] = []
        for r, c in self._tile_cells(tile.name, start_row, start_col):
            old_val = self.grid[r][c]
            if old_val != 0:
                changed.append((r, c, old_val))
                self.grid[r][c] = 0
                self.current[str(old_val)] = self.current.get(str(old_val), 0) - 1
        return changed

    def undo_place_tile(self, changed: List[Tuple[int, int, int]]) -> None:
        for r, c, old_val in changed:
            self.grid[r][c] = old_val
            self.current[str(old_val)] = self.current.get(str(old_val), 0) + 1

    def print_output(self) -> str:
        res = "# Tiles:\n"
        for i, (_key, val) in enumerate(self.solution_map.items()):
            res += f"{i} {self.tile_dim} {val}\n"
        return res

    def __str__(self) -> str:
        formatting = "\n***************************************\n"
        for i in range(self.land_size):
            for j in range(self.land_size):
                formatting += (str(self.grid[i][j]) if self.grid[i][j] > 0 else " ") + " "
            formatting += "\n"
        return formatting


def backtracking(landscape: Landscape, location_index: int = 0) -> bool:
    if landscape.has_reached_target():
        return True

    if location_index >= len(landscape.locations):
        return False

    start_row, start_col = landscape.locations[location_index]

    for tile in landscape.tiles:
        if not landscape.can_place_tile(tile, start_row, start_col):
            continue

        tile.count -= 1
        changed = landscape.place_tile(tile, start_row, start_col)
        landscape.solution_map[f"X{start_row}Y{start_col}"] = tile.name

        if backtracking(landscape, location_index + 1):
            return True

        landscape.undo_place_tile(changed)
        tile.count += 1
        landscape.solution_map.pop(f"X{start_row}Y{start_col}", None)

    return False


def parse_args(argv: List[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve a tile placement instance.")
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to the input .txt file (with # Landscape / # Tiles: / # Targets: sections).",
    )
    parser.add_argument("--tile-dim", type=int, default=DEFAULT_TILE_DIM, help="Tile dimension (default: 4).")
    parser.add_argument("--no-print-grid", action="store_true", help="Do not print grids; only print output.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    args = parse_args(argv)

    if args.input is None:
        default_input = Path(__file__).resolve().parent / "inputs" / "tilesproblem_1327003789161000.txt"
        if default_input.exists():
            args.input = default_input
        else:
            raise SystemExit(
                "Missing --input. Example: python Tile-Placement/Final_TilePlacement.py --input Tile-Placement/inputs/file.txt"
            )

    tile_input = TileInput(args.input)
    landscape = Landscape(tile_input, tile_dim=args.tile_dim)

    if not args.no_print_grid:
        print("Input Landscape:")
        print(landscape)
        print("Target Colors:")
        print(landscape.targets)

    start_time = time.time()
    solved = backtracking(landscape, 0)
    elapsed = time.time() - start_time

    if not solved:
        print("No solution found.")
        print(f"Execution Time: {elapsed:.6f} seconds")
        return 1

    if not args.no_print_grid:
        print("Solved Landscape:")
        print(landscape)
        print("Colors after solving:")
        print(landscape.current)

    print("Output:")
    print(landscape.print_output())
    print(f"Execution Time: {elapsed:.6f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
