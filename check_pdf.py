import PyPDF2

for pdf_file in ["test_hazelnut.pdf", "test_argan_compact.pdf", "test_argan_minimal.pdf"]:
    reader = PyPDF2.PdfReader(pdf_file)
    print(f"--- {pdf_file} ---")
    print(f"Pages: {len(reader.pages)}")
    for i, p in enumerate(reader.pages):
        text = p.extract_text().strip()
        preview = text[:100].replace('\n', ' ')
        safe_preview = preview.encode('ascii', 'replace').decode('ascii')
        print(f"  Page {i+1} ({len(text)} chars): {safe_preview}")
