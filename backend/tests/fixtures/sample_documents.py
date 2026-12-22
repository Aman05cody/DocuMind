"""Self-authored deterministic fixture content; no third-party document data."""
import io
import zipfile
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

N = NameObject
CONTENT_TYPES = b"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
DOC_XML = b"""<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Research Methods</w:t></w:r></w:p>
<w:p><w:r><w:t>Observations were recorded every Monday.</w:t></w:r></w:p>
<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Results</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Sample A</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>42 readings</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""


def docx(xml=DOC_XML, extras=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("word/document.xml", xml)
        for name, data in (extras or {}).items():
            z.writestr(name, data)
    return stream.getvalue()


def pdf(texts=("The lake monitoring team meets on Monday.", "The sensor records temperature every hour."), encrypted=False):
    writer = PdfWriter()
    font = DictionaryObject({N("/Type"):N("/Font"),N("/Subtype"):N("/Type1"),N("/BaseFont"):N("/Helvetica")})
    font_ref = writer._add_object(font)
    for text in texts:
        page = writer.add_blank_page(width=612, height=792)
        page[N("/Resources")] = DictionaryObject({N("/Font"):DictionaryObject({N("/F1"):font_ref})})
        if text:
            content = DecodedStreamObject()
            # fixture strings intentionally restricted to ASCII without PDF delimiters
            content.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
            page[N("/Contents")] = writer._add_object(content)
    if encrypted:
        writer.encrypt("test-password")
    stream=io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def samples():
    return {
        "field_notes.pdf": pdf(),
        "methods.docx": docx(),
        "meeting.txt": b"Meeting notes\r\nThe committee approved the water quality study.",
        "guide.md": b"# Setup\nInstall the sensor.\n## Calibration\nUse a reference thermometer.\n",
    }
