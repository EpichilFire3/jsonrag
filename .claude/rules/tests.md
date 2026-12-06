---
paths:
  - "tests/**"
---

# Test arrangements

From docs/MISTAKES.md, `arrangement-misses-condition` (17 sightings).

A test whose name or docstring claims a condition (an empty directory, a cache miss, a stop that
fires, a file that exists) must reach that condition and check that it did, before it asserts the
outcome. A condition argued from the code rather than seen in the run is the usual way this goes
wrong: the test then passes or fails for a reason other than the one it names.

- Check the arrangement first: assert the directory is empty, the cache missed, the stop fired.
- Build the arranged state from what this checkout defines, never by subtracting from shared
  machine state. `~/.cache/jsonrag` is shared by every checkout and branch, so it can hold files
  this checkout does not know about (#169).
- Steer a clock, cache key or corpus through the seam the code under test actually reads.
