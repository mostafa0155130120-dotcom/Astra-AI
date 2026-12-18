import ast
import re


_CODE_BLOCK = re.compile(r"```(?:python|py)\s*\n(.*?)\n```", re.IGNORECASE | re.DOTALL)
_RISKY_CALLS = {"eval", "exec", "compile", "__import__"}
_RISKY_MODULE_CALLS = {
    ("os", "system"),
    ("os", "popen"),
    ("subprocess", "Popen"),
    ("subprocess", "run"),
    ("pickle", "loads"),
}


class _CodeFacts(ast.NodeVisitor):
    def __init__(self):
        self.imports = set()
        self.functions = []
        self.classes = []
        self.calls = set()

    def visit_Import(self, node):
        self.imports.update(alias.name.split(".")[0] for alias in node.names)
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        if node.module:
            self.imports.add(node.module.split(".")[0])
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.functions.append(node.name)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        self.functions.append(node.name)
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        self.classes.append(node.name)
        self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name):
            self.calls.add((None, node.func.id))
        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            self.calls.add((node.func.value.id, node.func.attr))
        self.generic_visit(node)


def inspect_python_snippets(message: str) -> list[str]:
    """Inspect explicitly fenced Python snippets without executing them."""
    reports = []
    for index, match in enumerate(_CODE_BLOCK.finditer(message or ""), start=1):
        source = match.group(1)
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            reports.append(
                f"Snippet {index}: Python syntax error at line {exc.lineno}: {exc.msg}. "
                "This is a parser result; the code was not executed."
            )
            continue

        facts = _CodeFacts()
        facts.visit(tree)
        summary = [
            f"Snippet {index}: valid Python syntax ({len(source.splitlines())} lines).",
            f"Imports: {', '.join(sorted(facts.imports)) if facts.imports else 'none'}.",
            f"Functions: {', '.join(facts.functions[:20]) if facts.functions else 'none'}.",
            f"Classes: {', '.join(facts.classes[:20]) if facts.classes else 'none'}.",
        ]
        risky = []
        for module, name in sorted(facts.calls, key=lambda item: (item[0] or "", item[1])):
            if (module is None and name in _RISKY_CALLS) or (module, name) in _RISKY_MODULE_CALLS:
                risky.append(f"{module + '.' if module else ''}{name}")
        if risky:
            summary.append(
                "Review-required dynamic/process calls found: " + ", ".join(risky) +
                ". These are review signals, not proof of a vulnerability."
            )
        summary.append("Static syntax/structure inspection only; no code was run.")
        reports.append("\n".join(summary))
    return reports

