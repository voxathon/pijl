"""Temporary source-faithful terminal-order probe; remove before handoff."""
from pathlib import Path
from time import monotonic
from itertools import permutations
import os
import pijl_silicon.route as r
