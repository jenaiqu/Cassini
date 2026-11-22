import ast
import sys
import tokenize
from pathlib import Path

SKIP = frozenset({".venv", "venv", "__pycache__", ".git", "node_modules"})


def problems(path: Path) -> list[str]:
    with tokenize.open(path) as source:
        code = source.read()
    lines = len(code.splitlines())
    issues = []
    if lines > 300:
        issues.append(f"{path}: file has {lines} lines (limit 300)")
    for node in ast.walk(ast.parse(code, filename=str(path))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            lines = node.end_lineno - node.lineno + 1
            if lines > 40:
                issues.append(f"{path}:{node.lineno}: {node.name} has {lines} lines (limit 40)")
    return issues


def main(path: Path) -> int:
    if not path.exists():
        print(f"{path}: path does not exist")
        return 2
    if path.is_dir():
        files = (
            file for file in path.rglob("*.py")
            if not SKIP.intersection(file.relative_to(path).parent.parts)
        )
    else:
        files = (path,)
    failed = False
    for file in files:
        if file.suffix != ".py" or not file.is_file():
            continue
        for issue in problems(file):
            print(issue)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")))
