"""Run the main repo's eval/corpus/verify.py read-only: its VALIDATION.json write is redirected to
cache/VALIDATION.json in the subrepo, and no bytecode is written into the main repo."""
import builtins, os, runpy, sys
sys.dont_write_bytecode = True
SUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.environ.get("MAIN_REPO", "/home/sahil/projects/jsonrag")
V = os.path.join(MAIN, "eval", "corpus", "verify.py")
_open = builtins.open
def guarded(p, mode="r", *a, **k):
    if any(c in mode for c in "wax+"):
        rp = os.path.realpath(str(p))
        if rp.endswith(os.path.join("data", "VALIDATION.json")):
            p = os.path.join(SUB, "cache", "VALIDATION.json")
        elif rp.startswith(os.path.realpath(MAIN) + os.sep) and not rp.startswith(os.path.realpath(SUB)):
            raise PermissionError("refusing to write into the main repo: %s" % rp)
    return _open(p, mode, *a, **k)
builtins.open = guarded
sys.argv = [V]
runpy.run_path(V, run_name="__main__")
# Edit: `json-rag -> jsonrag for consistency`
