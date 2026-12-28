# Lesson 2.17, part 2: "add comprehensive tests to a legacy codebase" is open-ended, so it gets a
# dynamic plan, not a chain: map the structure, rank by impact, then re-plan as you learn.
# Steps 1-2 are deterministic and run offline on any Python tree; step 3 hands the ranked plan to
# Claude Code (plan mode) and step 4 re-ranks when a dependency turns up.
import ast
import sys
from pathlib import Path

MONEY_WORDS = ("refund", "amount", "price", "total", "limit", "fils", "aed")


def map_structure(root, skip=("tests", "decomposition", "sessions", "__pycache__")):
    """Step 1: modules, their functions, what they import from each other, and existing tests."""
    root = Path(root)
    modules = {}
    for p in sorted(root.rglob("*.py")):
        if any(part in skip or part.startswith(".") for part in p.relative_to(root).parts):
            continue
        tree = ast.parse(p.read_text())
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                # absolute "from hooks import x" -> hooks; relative "from .money import x" -> money
                imports.add(node.module.split(".")[-1] if node.level else node.module.split(".")[0])
            elif isinstance(node, ast.Import):
                imports |= {a.name.split(".")[0] for a in node.names}
        modules[p.stem] = {"path": str(p.relative_to(root)),
                           "functions": [n.name for n in tree.body if isinstance(n, ast.FunctionDef)],
                           "imports": imports, "source": p.read_text().lower()}
    local = set(modules)
    for m in modules.values():
        m["imports"] &= local
    tested = {p.stem.removeprefix("test_") for p in root.rglob("test_*.py")}
    for name, m in modules.items():
        m["fan_in"] = sum(name in other["imports"] for other in modules.values())
        m["money"] = sum(m["source"].count(w) for w in MONEY_WORDS)
        m["has_tests"] = name in tested
    return modules


def rank(modules):
    """Step 2: high-impact first. Many dependants, money handling, no tests yet."""
    def impact(item):
        name, m = item
        return (not m["has_tests"]) * 10 + m["fan_in"] * 3 + min(m["money"], 10)
    ordered = sorted(modules.items(), key=impact, reverse=True)
    return [{"module": n, "path": m["path"], "impact": impact((n, m)), "fan_in": m["fan_in"], "money_refs": m["money"],
             "has_tests": m["has_tests"], "functions": m["functions"],
             "depends_on": sorted(m["imports"])} for n, m in ordered if m["functions"]]


def replan(plan, discovered):
    """Step 4: something learned while testing changes the order. `discovered` maps a module to
    modules that must be covered (or faked) first. Prerequisites move ahead of what needs them."""
    order = [p["module"] for p in plan]
    for module, needs in discovered.items():
        for need in needs:
            if need in order and module in order and order.index(need) > order.index(module):
                order.remove(need)
                order.insert(order.index(module), need)
    by_name = {p["module"]: p for p in plan}
    return [by_name[m] for m in order]


def claude_code_prompt(plan, limit=4):
    """Step 3: the hand-off. Goals and a quality bar, the first slice only, and an instruction to
    report back what it discovers so the plan can change."""
    top = "\n".join(f"{i}. {p['module']} ({p['path']}): "
                    f"fan-in {p['fan_in']}, money refs {p['money_refs']}"
                    for i, p in enumerate(plan[:limit], 1))
    return ("Goal: characterisation tests for the highest-impact untested modules, so later refactors "
            "cannot silently change behaviour.\nStart with these, in order:\n" + top +
            "\nQuality bar: each test pins current behaviour (including edge cases you find), runs offline, "
            "and fails if the behaviour changes. Do not fix bugs you find; list them.\n"
            "Before writing tests for a module, tell me any module it depends on that must be faked or "
            "covered first. I will re-plan from that.")


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parents[2] / "support-agent")
    plan = rank(map_structure(root))
    print(f"{'module':22} impact fan_in money tests depends_on")
    for p in plan:
        print(f"{p['module']:22} {p['impact']:>6} {p['fan_in']:>6} {p['money_refs']:>5} {str(p['has_tests']):>5} {p['depends_on']}")
    print("\n--- prompt for Claude Code (plan mode) ---\n" + claude_code_prompt(plan))
