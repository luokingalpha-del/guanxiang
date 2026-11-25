"""把 PKT 的 wiki 页面 HTML 拉平成纯文本（校对用的临时步骤，产物不入库）。

为什么要单独一步：`parse_pkt.py` 按行切「标题 → Divinatory Meanings → Reversed」，
而行结构来自页面渲染后的文本，所以必须先去标签、去空行，才能稳定切分。
不用 BeautifulSoup/lxml：只是去标签，正则够用，免得为一次性脚本引依赖。
"""

import re
import sys

SRC = r"_tools\pkt_part3.html"
OUT = r"_tools\pkt_part3.txt"


def main() -> None:
    html = open(SRC, encoding="utf-8").read()
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", "\n", body)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    text = re.sub(r"\n{2,}", "\n", text)
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"已拉平：{len(text.splitlines())} 行 → {OUT}")


if __name__ == "__main__":
    sys.exit(main())
