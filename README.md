# Elf Calculator Solver

My work on Kaggle Santa 2026: reach every target number with as few operations as possible, using 48 registers.

## Approach

- Write a target as `T = x*q + r` or `T = x*q - r`
- Search numbers that are one or two operations away (meet in the middle)
- Keep "hub" values that divide several remaining targets

## Results

| Version | Total steps |
|---|---|
| My first version | 586,806 |
| `elf_16.py`, my Python heuristic | 212,753 |
| Final submission | 183,387 |

The final score came from a faster C++ version of `solver.py`, merged with the heuristic results. `solver.py` and the C++ version were written with AI assistance.

## Run

Requires Python 3 and NumPy. Download the competition data from Kaggle. Put the code in a subfolder and `puzzles.csv` one level above it.

```bash
python3 solver.py ../sample_submission.csv out.csv 15 6
```

The arguments are the starting submission, the output file, seconds per puzzle, and the number of processes.
