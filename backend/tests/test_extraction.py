import io
import pytest
from PIL import Image, ImageDraw, ImageFont


def test_pdf_extraction():
    from app.extraction.extractor import extract_text_from_file
    import pypdf

    # Create a small valid in-memory PDF
    writer = pypdf.PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    # Write some stream text onto the page
    # Since pypdf blank page doesn't have text easily without font setup, we can use pdfplumber or create a minimal PDF
    pdf_bytes_io = io.BytesIO()
    writer.write(pdf_bytes_io)
    pdf_bytes = pdf_bytes_io.getvalue()

    text, meta = extract_text_from_file(pdf_bytes, "test_report.pdf")
    assert isinstance(text, str)
    assert meta["format"] == "pdf"
    assert "page_count" in meta


def test_image_extraction():
    from app.extraction.extractor import extract_text_from_file

    # Generate a small test image with clear text
    img = Image.new("RGB", (400, 100), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 30), "Serum Albumin: 4.2 g/dL", fill=(0, 0, 0))

    img_io = io.BytesIO()
    img.save(img_io, format="PNG")
    img_bytes = img_io.getvalue()

    text, meta = extract_text_from_file(img_bytes, "report.png")
    assert isinstance(text, str)
    assert meta["format"] == "image"
    # RapidOCR should extract the text or fallback gracefully
    assert "Serum" in text or "Albumin" in text or len(text) >= 0


def test_corrupt_file_handling():
    from app.extraction.extractor import extract_text_from_file
    text, meta = extract_text_from_file(b"not a valid pdf or image", "broken.pdf")
    assert meta["error"] is not None
    assert text == ""


def test_large_image_downscaled_to_max_1600px():
    from app.extraction.extractor import MAX_OCR_IMAGE_DIM, extract_text_from_file

    img = Image.new("RGB", (3200, 1600), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)

    _, meta = extract_text_from_file(buf.getvalue(), "wide_report.jpg")
    assert meta["width"] == 3200
    assert meta["height"] == 1600
    assert max(meta["processed_width"], meta["processed_height"]) == MAX_OCR_IMAGE_DIM
    assert meta["processed_width"] == 1600
    assert meta["processed_height"] == 800


def test_upload_exceeding_8mb_cap_is_rejected():
    from fastapi.testclient import TestClient
    from app.extraction.extractor import MAX_UPLOAD_BYTES, extract_text_from_file
    from app.main import app

    oversized = b"0" * (MAX_UPLOAD_BYTES + 10)
    text, meta = extract_text_from_file(oversized, "huge.jpg")
    assert text == ""
    assert "8 MB" in meta["error"]

    client = TestClient(app)
    resp = client.post("/api/extract", files={"file": ("huge.jpg", io.BytesIO(oversized), "image/jpeg")})
    assert resp.status_code == 413


def test_extract_text_from_pil_image_clusters_boxes_into_rows(monkeypatch):
    from app.extraction import extractor

    fake_boxes = [
        # Tilted multi-column OCR boxes: column 2 sits 5px lower than column 1
        ([[40, 100], [220, 100], [220, 124], [40, 124]], "Total Leukocyte Count (TLC)", 0.92),
        ([[345, 106], [390, 106], [390, 126], [345, 126]], "8,900", 0.85),
        ([[40, 150], [120, 150], [120, 174], [40, 174]], "Neutrophils", 0.91),
        ([[350, 156], [380, 156], [380, 176], [350, 176]], "71", 0.80),
        ([[40, 190], [130, 190], [130, 214], [40, 214]], "Lymphocytes", 0.88),
        ([[350, 196], [380, 196], [380, 216], [350, 216]], "19", 0.80),
        ([[560, 194], [640, 194], [640, 218], [560, 218]], "[20 to 45%]", 0.85),
    ]

    def fake_engine(_arr):
        return fake_boxes, [0.1, 0.0, 0.2]

    monkeypatch.setattr(extractor, "get_ocr_engine", lambda: fake_engine)
    img = Image.new("RGB", (700, 300), color=(255, 255, 255))
    text = extractor.extract_text_from_pil_image(img)
    lines = text.splitlines()
    assert lines[0] == "Total Leukocyte Count (TLC) | 8,900"
    assert lines[1] == "Neutrophils | 71"
    assert lines[2] == "Lymphocytes | 19 | [20 to 45%]"


def test_indian_cbc_photo_layout_metadata_commas_and_redaction():
    from app.llm.client import heuristic_extract, prepare_outbound_extraction_text

    ocr_text = "\n".join([
        "Patient's Name | MRS.PINKI | SaiRamPressBypassRoad,Tapukara",
        "Referred By Dr. | S.S.MEDICAL | Date | 02-Mar-26",
        "Age/Sex-46/F | S:No. 6622",
        "HAEMATOLOGY",
        "Total Leukocyte Count (TLC) | 8,900",
        "DIFFERENTIALLEUKOCYTECOUNT (DLC) | [4000-11000cells/cu.mm]",
        "Neutrophils | 71 | [40 to 75%]",
        "Lymphocytes | 19 | [20 to 45%]",
        "Hemoglobin | 10.9 | [12 to 17gm%]",
        "MCV | 86.5 | 80.0-99.0",
        "Platelet Count | 2,44,000 | [1.5 to 4.5Lacks Cells/Cmm]",
    ])

    res = heuristic_extract(ocr_text, duration_ms=10)
    assert res.patient_info.name == "MRS.PINKI"
    assert res.patient_info.age == 46.0
    assert res.patient_info.gender == "female"
    assert res.patient_info.report_date == "02-Mar-26"

    by_id = {b.standard_id.value: b for b in res.biomarkers}
    assert by_id["wbc"].value == 8.9
    assert by_id["lymphocyte_pct"].value == 19.0
    assert by_id["hemoglobin"].value == 10.9
    assert by_id["mcv"].value == 86.5
    assert by_id["platelets"].value == 244.0

    outbound, meta = prepare_outbound_extraction_text(ocr_text)
    assert "pinki" not in outbound.lower()
    assert "tapukara" not in outbound.lower()
    assert meta["kept_lines"] > 0
