"""把 .docx 抽成纯文本（docx 就是个 zip，正文在 word/document.xml）。

不引第三方库：只用标准库。段落按 <w:p> 切，超链接文字与表格单元格都保留。
"""

from __future__ import annotations

import re
import sys
import zipfile
from xml.etree import ElementTree as ET

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def docx_text(path: str) -> str:
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    body = root.find("w:body", NS)
    out: list[str] = []

    def para_text(p) -> str:
        chunks = []
        for node in p.iter():
            tag = node.tag.split("}")[-1]
            if tag == "t" and node.text:
                chunks.append(node.text)
            elif tag == "tab":
                chunks.append("\t")
            elif tag == "br":
                chunks.append("\n")
        return "".join(chunks)

    def walk(el, depth: int = 0) -> None:
        tag = el.tag.split("}")[-1]
        if tag == "p":
            text = para_text(el)
            if text.strip():
                # 列表缩进：看有没有编号属性
                pr = el.find("w:pPr", NS)
                style = ""
                if pr is not None:
                    st = pr.find("w:pStyle", NS)
                    if st is not None:
                        style = st.get(f"{{{NS['w']}}}val") or ""
                prefix = "  " * depth
                if style.lower().startswith("list"):
                    prefix += "- "
                out.append(prefix + text)
                return
            out.append("")
            return
        if tag == "tbl":
            for row in el.findall("w:tr", NS):
                cells = [para_text(c).replace("\n", " ").strip()
                         for c in row.findall("w:tc", NS)]
                out.append("| " + " | ".join(cells) + " |")
            out.append("")
            return
        for child in el:
            walk(child, depth)

    walk(body)
    return "\n".join(out)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\helphand\Desktop\方案\参考项目.docx"
    text = docx_text(src)
    dst = sys.argv[2] if len(sys.argv) > 2 else r"D:\DeepSeek\紫薇斗数\_tools\参考项目.txt"
    with open(dst, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"{len(text)} 字符 → {dst}")