"""ui/index.src.html + 디자인 CSS(ui/rag_base.css, ui/rag_theme.css) → app/index.html"""
import os
here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, "index.src.html"), encoding="utf-8").read()
brand = open(os.path.join(here, "..", "app", "vendor", "pretendard", "brand-inline.css"), encoding="utf-8").read()  # 머리 제목 글꼴(tools/make_brand_font.py)
css = brand + open(os.path.join(here, "rag_base.css"), encoding="utf-8").read() + "\n" + open(os.path.join(here, "rag_theme.css"), encoding="utf-8").read()
out = src.replace("/*RAG_CSS*/", css)
open(os.path.join(os.path.dirname(here), "app", "index.html"), "w", encoding="utf-8").write(out)
print("app/index.html", len(out))
