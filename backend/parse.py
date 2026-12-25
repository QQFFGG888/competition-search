"""本地文件解析。上传的目录只作为数据读取，不执行宏或外部链接。"""
import json
import re
import sys
import zipfile
from pathlib import Path

HEADER = re.compile(r"^(?:学科)?(?:竞赛|赛事|比赛|大赛|项目|赛项|竞赛项目|竞赛活动)(?:中英文|中文)?(?:名称|名|全称)$")
MATCH = re.compile(r"挑战赛|竞赛|大赛|锦标赛|比赛|杯|contest|competition|ICPC|MCM|奥林匹克|运动会|挑战计划", re.I)
SKIP = re.compile(r"^(?:注[：:]|说明[：:]|备注|合计|其他.*系列大赛主题竞赛|其他.*排行榜目录|参赛高校单位|.*教指委主办的系列竞赛|第\d+页)|(?:目录|汇总表|分类表|一览表)(?:[（(].*)?$")


def clean(s):
    return re.sub(r"(?<=[一-龥]) +(?=[一-龥])", "", " ".join(str(s or "").split()))


def valid(name):
    return (3 <= len(name) <= 160 and not HEADER.fullmatch(name)
            and not SKIP.search(name) and not name.isnumeric()
            and not re.search(r"https?://|@|[<>]", name, re.I))


def from_text(line):
    line = re.sub(r"^\s*\d{1,5}[.、)）\s]*", "", clean(line))
    line = re.split(r"\s+(?:[ⅠⅡⅢⅣⅤA-D一二三四]+类|\d{4}\s*$)", line)[0]
    return line if MATCH.search(line) and valid(line) else ""


def parse(path):
    names, fragments = [], []
    limit = 0

    def remember(text):
        nonlocal limit
        if text and limit < 60000:
            fragments.append(text[:60000-limit])
            limit += len(text)+1

    def table(rows, column=None):
        for index, raw in enumerate(rows):
            if index >= 10000:
                raise ValueError("表格行数超过限制，请分批导入")
            cells = [clean(c) for c in raw]
            if not any(cells):
                continue
            header = next((i for i, c in enumerate(cells) if HEADER.fullmatch(re.sub(r"\s|[（(].*?[）)]", "", c))), None)
            if header is not None:
                column = header
                continue
            if column is not None and column < len(cells):
                value = cells[column]
                if valid(value):
                    names.append(value)
            else:
                names.extend(n for s in cells if (n := from_text(s)))
        return column

    if path.suffix == ".pdf":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) > 120:
                raise ValueError("PDF 超过 120 页，请拆分")
            column = None
            for page in pdf.pages:
                tables = page.extract_tables()
                lines = (page.extract_text() or "").splitlines()
                before = len(names)
                for rows in tables:
                    column = table(rows, column)
                if len(names) == before:
                    names.extend(n for line in lines if (n := from_text(line)))
                for line in lines:
                    if (MATCH.search(line) or HEADER.search(line) or re.match(r"^\s*\d{1,5}\s", line)) and not re.search(r"@|1[3-9]\d{9}", line):
                        remember(line)
                page.close()
    else:
        with zipfile.ZipFile(path) as archive:
            if len(archive.infolist()) > 3000 or sum(z.file_size for z in archive.infolist()) > 50*1024**2:
                raise ValueError("文档解压后过大，请拆分")
        if path.suffix == ".xlsx":
            import openpyxl
            book = openpyxl.load_workbook(path, data_only=True, read_only=True, keep_links=False)
            try:
                for sheet in book.worksheets:
                    if (sheet.max_column or 0) > 512 or (sheet.max_row or 0) > 10000:
                        raise ValueError("表格超过 10000 行或 512 列，请拆分")
                    table(sheet.iter_rows(values_only=True))
            finally:
                book.close()
        elif path.suffix == ".docx":
            from docx import Document
            doc = Document(path)
            for t in doc.tables:
                table(([c.text for c in row.cells] for row in t.rows))
            names.extend(n for p in doc.paragraphs if (n := from_text(p.text)))
    names = list(dict.fromkeys(names))
    if len(names) > 2000:
        raise ValueError("超过 2000 项，请拆分目录")
    return {"names": names, "text": "\n".join(fragments)}


if __name__ == "__main__":
    try:
        result = parse(Path(sys.argv[1]))
    except Exception:
        result = {"error": "文件无法解析，请检查格式、密码、页数和文件大小"}
    print(json.dumps(result, ensure_ascii=True))
