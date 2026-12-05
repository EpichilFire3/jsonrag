"""Replay launcher (scratch, not part of the harness): runs the locked harness from this clone. The harness
derives the main repo path as two levels above the subrepo, which is wrong for a clone at <subrepo>/replay,
so this sets the corpus paths to the main repo before handing over to harness/run.py unchanged."""
import os
import runpy
import sys

MAIN = "/home/sahil/projects/jsonrag"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(MAIN, "eval", "corpus"))
sys.path.insert(0, os.path.join(HERE, "harness"))
import common  # noqa: E402

common.MAIN = MAIN
common.CORPUS = os.path.join(MAIN, "eval", "corpus")
common.GURU = os.path.join(common.CORPUS, "data", "w-guru")
assert common.SUB == HERE, common.SUB
sys.argv = [os.path.join(HERE, "harness", "run.py")] + sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
# Edit: `json-rag -> jsonrag for consistency`
