from app.modules.execution.compiler import CompilerService


def test_parse_javac_diagnostics_extracts_line_and_column():
    compiler = CompilerService()
    sample_output = (
        "/tmp/work/Main.java:5: error: ';' expected\n"
        "        System.out.println(\"Hello\")\n"
        "                                   ^\n"
        "1 error\n"
    )
    diags = compiler._parse_javac(sample_output, "Main.java")
    assert len(diags) == 1
    assert diags[0].file == "Main.java"
    assert diags[0].line == 5
    assert diags[0].column == 36
    assert diags[0].severity == "error"
    assert "';' expected" in diags[0].message


def test_parse_javac_diagnostics_empty_on_clean_build():
    compiler = CompilerService()
    assert compiler._parse_javac("", "Main.java") == []
