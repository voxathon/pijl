"""Synthetic four-metal technology and placed DEF for PDK-free route tests.

The geometry is GF180-like (0.56 um pitch, 2000 DBU/um) but invented: one
inverter-shaped macro with two Metal1 pins and a Metal1 OBS spine, rails as
OBS so no supply nets are created.  It exists so the global router and the
corridor-limited detailed router can be exercised and timed end to end on
machines without installed PDKs.  It is not a substitute for the slow
real-PDK suite.
"""
from __future__ import annotations

from pathlib import Path
import random
from types import SimpleNamespace

TECH_LEF = """VERSION 5.8 ;
UNITS
  DATABASE MICRONS 2000 ;
END UNITS
LAYER Metal1
  TYPE ROUTING ;
  DIRECTION HORIZONTAL ;
  PITCH 0.56 ;
  OFFSET 0.28 ;
  WIDTH 0.23 ;
  SPACING 0.23 ;
END Metal1
LAYER Via1
  TYPE CUT ;
END Via1
LAYER Metal2
  TYPE ROUTING ;
  DIRECTION VERTICAL ;
  PITCH 0.56 ;
  OFFSET 0.28 ;
  WIDTH 0.28 ;
  SPACING 0.28 ;
END Metal2
LAYER Via2
  TYPE CUT ;
END Via2
LAYER Metal3
  TYPE ROUTING ;
  DIRECTION HORIZONTAL ;
  PITCH 0.56 ;
  OFFSET 0.28 ;
  WIDTH 0.28 ;
  SPACING 0.28 ;
END Metal3
LAYER Via3
  TYPE CUT ;
END Via3
LAYER Metal4
  TYPE ROUTING ;
  DIRECTION VERTICAL ;
  PITCH 0.56 ;
  OFFSET 0.28 ;
  WIDTH 0.28 ;
  SPACING 0.28 ;
END Metal4
VIA via1 DEFAULT
  LAYER Metal1 ;
    RECT -0.13 -0.13 0.13 0.13 ;
  LAYER Via1 ;
    RECT -0.11 -0.11 0.11 0.11 ;
  LAYER Metal2 ;
    RECT -0.14 -0.14 0.14 0.14 ;
END via1
VIA via2 DEFAULT
  LAYER Metal2 ;
    RECT -0.14 -0.14 0.14 0.14 ;
  LAYER Via2 ;
    RECT -0.11 -0.11 0.11 0.11 ;
  LAYER Metal3 ;
    RECT -0.14 -0.14 0.14 0.14 ;
END via2
VIA via3 DEFAULT
  LAYER Metal3 ;
    RECT -0.14 -0.14 0.14 0.14 ;
  LAYER Via3 ;
    RECT -0.11 -0.11 0.11 0.11 ;
  LAYER Metal4 ;
    RECT -0.14 -0.14 0.14 0.14 ;
END via3
END LIBRARY
"""

CELL_LEF = """VERSION 5.8 ;
MACRO SYN_INV
  CLASS CORE ;
  ORIGIN 0 0 ;
  SIZE 2.24 BY 3.92 ;
  PIN A
    DIRECTION INPUT ;
    USE SIGNAL ;
    PORT
      LAYER Metal1 ;
        RECT 0.70 1.26 0.98 2.10 ;
    END
  END A
  PIN Y
    DIRECTION OUTPUT ;
    USE SIGNAL ;
    PORT
      LAYER Metal1 ;
        RECT 1.26 1.26 1.54 2.10 ;
    END
  END Y
  OBS
    LAYER Metal1 ;
      RECT 0.00 0.00 2.24 0.17 ;
      RECT 0.00 3.75 2.24 3.92 ;
      RECT 0.14 0.60 0.42 3.30 ;
  END
END SYN_INV
MACRO SYN_INVP
  CLASS CORE ;
  ORIGIN 0 0 ;
  SIZE 2.24 BY 3.92 ;
  PIN A
    DIRECTION INPUT ;
    USE SIGNAL ;
    PORT
      LAYER Metal1 ;
        RECT 0.70 1.26 0.98 2.10 ;
    END
  END A
  PIN Y
    DIRECTION OUTPUT ;
    USE SIGNAL ;
    PORT
      LAYER Metal1 ;
        RECT 1.26 1.26 1.54 2.10 ;
    END
  END Y
  PIN VDD
    DIRECTION INOUT ;
    USE POWER ;
    PORT
      LAYER Metal1 ;
        RECT 0.00 3.62 2.24 3.92 ;
    END
  END VDD
  PIN VSS
    DIRECTION INOUT ;
    USE GROUND ;
    PORT
      LAYER Metal1 ;
        RECT 0.00 0.00 2.24 0.30 ;
    END
  END VSS
  OBS
    LAYER Metal1 ;
      RECT 0.14 0.60 0.42 3.30 ;
  END
END SYN_INVP
END LIBRARY
"""

UNIT = 2000
CELL_W = 4480     # 2.24 um
CELL_H = 7840     # 3.92 um
SLOT_W = 2 * CELL_W  # half-filled rows leave space for routing


def write_pdk(directory: Path) -> SimpleNamespace:
    directory.mkdir(parents=True, exist_ok=True)
    tech = directory / "synthetic_tech.lef"
    cells = directory / "synthetic_cells.lef"
    tech.write_text(TECH_LEF, encoding="utf-8")
    cells.write_text(CELL_LEF, encoding="utf-8")
    return SimpleNamespace(name="synthetic", tech_lef_path=tech, cell_lef_path=cells)


def placed_def(rows: int, cols: int, *, seed: int = 0, long_fraction: float = 0.05,
               max_fanout: int = 3, reach: int = 3, supplies: bool = False) -> str:
    """A rows x cols grid of SYN_INV with mostly local, some long nets.

    ``supplies`` uses SYN_INVP (real VDD/VSS rail pins) in N/FS rows, so the
    router sees standard-cell supply nets.
    """
    rng = random.Random(seed)
    names = {(r, c): f"u_{r}_{c}" for r in range(rows) for c in range(cols)}
    lines = ["VERSION 5.8 ;", "DESIGN synthetic ;", f"UNITS DISTANCE MICRONS {UNIT} ;",
             f"DIEAREA ( 0 0 ) ( {cols * SLOT_W + CELL_W} {rows * CELL_H} ) ;",
             f"COMPONENTS {rows * cols} ;"]
    for (r, c), name in names.items():
        if supplies:
            flip = r % 2 == 1
            y = (r + 1) * CELL_H if flip else r * CELL_H
            lines.append(f"- {name} SYN_INVP + PLACED ( {c * SLOT_W + CELL_W // 2} {y} ) "
                         f"{'FS' if flip else 'N'} ;")
        else:
            lines.append(f"- {name} SYN_INV + PLACED ( {c * SLOT_W + CELL_W // 2} {r * CELL_H} ) N ;")
    lines.append("END COMPONENTS")
    free_inputs = set(names)
    nets = []
    drivers = list(names)
    rng.shuffle(drivers)
    for r, c in drivers:
        fanout = rng.randint(1, max_fanout)
        sinks = []
        for _ in range(fanout):
            if not free_inputs:
                break
            if rng.random() < long_fraction:
                pick = rng.choice(sorted(free_inputs))
            else:
                near = [(rr, cc) for rr in range(r - reach, r + reach + 1)
                        for cc in range(c - reach, c + reach + 1)
                        if (rr, cc) in free_inputs and (rr, cc) != (r, c)]
                if not near:
                    continue
                pick = rng.choice(near)
            free_inputs.discard(pick)
            sinks.append(pick)
        if sinks:
            nets.append(((r, c), sinks))
    lines.append(f"NETS {len(nets)} ;")
    for i, (driver, sinks) in enumerate(nets):
        terms = " ".join([f"( {names[driver]} Y )"] + [f"( {names[s]} A )" for s in sinks])
        lines.append(f"- n{i} {terms} + USE SIGNAL ;")
    lines.append("END NETS")
    lines.append("END DESIGN")
    return "\n".join(lines) + "\n"
