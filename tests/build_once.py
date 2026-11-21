"""Build a read-only fixture value once for the whole session, across pytest-xdist workers.

Under xdist every worker runs its own session, so a session-scoped fixture is rebuilt once per worker. A fixture
whose value pickles and is only read calls `build_once` instead: the first worker to take the lock builds the value
and pickles it in the session's shared temp root, and the other workers load the pickle. Serially (no xdist) it just
calls `build()`.

A test file imports it by name, the way it imports `wire_faults`: `from build_once import build_once`.
"""

import hashlib
import os
import pickle

from filelock import FileLock


def build_once(tmp_path_factory, key, build):
    """Return build()'s value, building it once per session; the value must be picklable and never mutated.

    key names the value; two fixtures share a build only by passing the same key.
    """
    basetemp = tmp_path_factory.getbasetemp()
    # xdist gives each worker its own basetemp (<root>/popen-gw0); the parent is the root every worker shares.
    if "PYTEST_XDIST_WORKER" not in os.environ:
        return build()
    name = hashlib.sha256(key.encode()).hexdigest()[:16]
    shared = basetemp.parent
    pickled = shared / f"build_once-{name}.pkl"
    # The pickle is written whole and moved into place, so an existing one is complete: load it without the lock,
    # or the workers would queue for each load.
    if pickled.exists():
        return pickle.loads(pickled.read_bytes())
    with FileLock(str(shared / f"build_once-{name}.lock")):
        if pickled.exists():  # another worker built it while this one waited
            return pickle.loads(pickled.read_bytes())
        value = build()
        partial = pickled.with_suffix(".tmp")
        partial.write_bytes(pickle.dumps(value))
        partial.replace(pickled)
    return value
