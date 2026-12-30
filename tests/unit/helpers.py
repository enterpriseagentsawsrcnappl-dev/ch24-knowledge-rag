import io

from app.tools import Principal
from app.seed import DEMO_TENANT


def principal(*roles, principal_id="user-1", tenant=DEMO_TENANT):
    return Principal(tenant_id=tenant, principal_id=principal_id, roles=tuple(roles))


EMPLOYEE = ("employee",)
OWNER = ("knowledge_owner",)
GOVERNANCE = ("data_governance",)


def make_pdf(text: str) -> bytes:
    """A minimal one-page PDF with one text line, built by hand so no PDF library is needed to write it."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(out)


def make_docx(paragraphs: list[tuple[str, str]]) -> bytes:
    """paragraphs: (style, text). Style 'Heading 1' creates a section heading."""
    from docx import Document

    doc = Document()
    for style, text in paragraphs:
        doc.add_paragraph(text, style=style)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
