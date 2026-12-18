from app.agents.code_review import inspect_python_snippets


def test_static_python_inspection_reports_syntax_and_structure_without_execution():
    message = "Review this:\n```python\nimport os\n\ndef main():\n    return os.system('echo no')\n```"
    reports = inspect_python_snippets(message)
    assert len(reports) == 1
    assert "valid Python syntax" in reports[0]
    assert "Functions: main" in reports[0]
    assert "os.system" in reports[0]
    assert "no code was run" in reports[0]


def test_static_python_inspection_reports_syntax_errors():
    reports = inspect_python_snippets("```python\ndef broken(:\n    pass\n```")
    assert "syntax error" in reports[0].lower()


def test_static_python_inspection_ignores_non_python_blocks():
    assert inspect_python_snippets("```javascript\nconst x = 1;\n```") == []
