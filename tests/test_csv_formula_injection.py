import pytest


def test_csv_to_xlsx_keeps_formula_like_values_as_text(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from fileops import FileOps

    source = tmp_path / "untrusted.csv"
    source.write_text(
        'payload\n"=1+1"\n"+SUM(1,1)"\n"-1+2"\n"@SUM(1,1)"\n"  =2+2"\n',
        encoding="utf-8",
    )
    target = tmp_path / "safe.xlsx"

    FileOps().convert(source, target)

    workbook = openpyxl.load_workbook(target, data_only=False)
    try:
        worksheet = workbook["Sheet1"]
        expected = ["=1+1", "+SUM(1,1)", "-1+2", "@SUM(1,1)", "  =2+2"]
        for row_number, value in enumerate(expected, start=2):
            cell = worksheet.cell(row=row_number, column=1)
            assert cell.value == value
            assert cell.data_type == "s"
    finally:
        workbook.close()
