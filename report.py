"""Text-only PDF reports. User content is hex-encoded as WinAnsi text."""

import textwrap

from engine import score


def render(pages):
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        (
            "<< /Type /Pages /Count %s /Kids [%s] >>"
            % (len(pages), " ".join(f"{5 + 2 * i} 0 R" for i in range(len(pages))))
        ).encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    for index, page in enumerate(pages):
        ops = [
            "0.09 0.21 0.45 rg 0 788 595 54 re f",
            "1 1 1 rg BT /B 15 Tf 42 810 Td (DataMedic   /   Dataset health) Tj ET",
            f"0.28 0.36 0.5 rg BT /F 9 Tf 42 25 Td (Page {index + 1} of {len(pages)}) Tj ET",
        ]
        for y, size, bold, text in page:
            escaped = text.encode("cp1252", "replace").hex()
            shade = "0.10 0.29 0.69" if bold else "0.09 0.16 0.26"
            font = "B" if bold else "F"
            ops.append(f"{shade} rg BT /{font} {size} Tf 42 {y} Td <{escaped}> Tj ET")
        stream = "\n".join(ops).encode("ascii")
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F 3 0 R /B 4 0 R >> >> /Contents %d 0 R >>"
                % (6 + index * 2)
            ).encode()
        )
        objects.append(
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
        )
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(b"%d 0 obj\n" % index + obj + b"\nendobj\n")
    xref = len(out)
    out.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.extend(b"%010d 00000 n \n" % offset)
    out.extend(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref)
    )
    return bytes(out)


def pdf(name, d, t, result, weights, metrics, plans, held=0):
    pages = [[]]
    y = 764

    def line(s, style="BodyText"):
        nonlocal y
        size = {"Title": 18, "Heading1": 16, "Heading2": 14, "Heading3": 11}.get(
            style, 10
        )
        bold = style != "BodyText"
        if bold:
            y -= 6
        for text in textwrap.wrap(str(s), width=820 // size):
            if y < 55:
                pages.append([])
                y = 760
            pages[-1].append((y, size, bold, text))
            y -= size + 5
        y -= 3

    def table(rows):
        for index, row in enumerate(rows):
            line(
                "    |    ".join(map(str, row)), "Heading3" if not index else "BodyText"
            )

    line("DataMedic   /   Dataset health report", "Title")
    line(
        f"{name}   |   {len(d):,} rows   |   {d.shape[1]} columns   |   Target: {t}   |   Held out: {held}"
    )
    parts = result["parts"]
    line(f"Health score   {score(parts, weights)} / 100", "Heading1")
    table(
        [["Component", "Score", "Weight"]]
        + [
            [k, "Unavailable" if v is None else f"{v:.2f}%", weights[k]]
            for k, v in parts.items()
        ]
    )
    line(
        "Weighted mean of available components. Flags are leads for review, not confirmed errors."
    )
    if plans:
        line("Applied operations", "Heading2")
        for acts, drops in plans:
            line(", ".join(acts + ["Removed " + c for c in drops]))
    if metrics:
        line("Random forest on reserved records", "Heading2")
        table(
            [["Metric", "Original", "Cleaned"]]
            + [
                [k, f"{v:.2%}", f"{metrics['Cleaned'][k]:.2%}"]
                for k, v in metrics["Original"].items()
            ]
        )
        line(
            "Precision, recall and F1 are macro averages. Repeated evaluation can bias results."
        )
    line(f"Findings ({len(result['issues'])})", "Heading2")
    for item in result["issues"]:
        line("{Severity} / {Check} / {Column} ({Count})".format(**item), "Heading3")
        line(item["Advice"])
        if item["Records"]:
            line("First record IDs: " + ", ".join(map(str, item["Records"][:12])))
    for note in result["notes"]:
        line(note)
    return render(pages)
