"""常规解析失败时，从 PDF 页面或 Office 文档中的文本节点恢复材料。"""
import base64
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from defusedxml.ElementTree import fromstring


def recover(path):
    if path.suffix==".pdf":
        import pypdfium2 as pdfium
        pdf=pdfium.PdfDocument(path)
        if not 1<=len(pdf)<=120:
            raise ValueError
        images=[]
        for i in range(min(len(pdf),6)):
            page=pdf[i]
            bitmap=page.render(scale=min(2.5,1800/max(page.get_size())))
            buffer=io.BytesIO()
            bitmap.to_pil().convert("RGB").save(buffer,format="JPEG",quality=88)
            images.append(base64.b64encode(buffer.getvalue()).decode("ascii"))
            bitmap.close()
            page.close()
        return {"images":images,"partial":len(pdf)>6}
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>3000 or sum(t.file_size for t in z.infolist())>50*1024**2:
            raise ValueError
        lines=[]
        for name in z.namelist():
            if not re.fullmatch(r"word/document.xml|xl/sharedStrings.xml|xl/worksheets/sheet\d+.xml",name):
                continue
            for node in fromstring(z.read(name)).iter():
                if node.tag.endswith("}t") and node.text:
                    lines.append(node.text)
        return {"text":"\n".join(lines)[:60000]}


if __name__=="__main__":
    try:
        print(json.dumps(recover(Path(sys.argv[1]))))
    except Exception:
        print("{}")
