"""Generate realistic sample vendor PDFs to drop into the PDF uploader.

Run once:  python samples/make_pdfs.py
Creates:
  samples/pdf_clean_bank_letter.pdf    -> approves
  samples/pdf_name_mismatch.pdf        -> pending (name mismatch edge case)
"""
from pathlib import Path

from fpdf import FPDF

HERE = Path(__file__).resolve().parent


def letter(path: str, holder: str, company: str, iban: str, tax_id: str,
           country: str, email: str):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 12, "BANK CONFIRMATION LETTER", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.ln(4)
    pdf.multi_cell(0, 7,
        "To whom it may concern,\n\nWe confirm the following account is held "
        "with our institution for the named vendor.\n")
    pdf.ln(2)
    rows = [
        ("Company Name", company),
        ("Account Holder", holder),
        ("IBAN", iban),
        ("Bank Country", country),
        ("Tax Reference", tax_id),
        ("Country", country),
        ("Email", email),
    ]
    pdf.set_font("Helvetica", "", 11)
    for label, value in rows:
        pdf.cell(45, 8, f"{label}:", border=0)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, value, ln=True)
        pdf.set_font("Helvetica", "", 11)
    pdf.ln(6)
    pdf.multi_cell(0, 7, "Issued by Global Trust Bank. This letter is valid for 90 days.")
    pdf.output(str(HERE / path))
    print("wrote", path)


if __name__ == "__main__":
    # Clean: account holder matches the company name -> approves.
    letter("pdf_clean_bank_letter.pdf",
           holder="Acme Logistics GmbH", company="Acme Logistics GmbH",
           iban="DE89 3704 0044 0532 0130 00", tax_id="DE123456789",
           country="Germany", email="ap@acme.de")

    # Edge case: the account holder on the letter is a different entity.
    letter("pdf_name_mismatch.pdf",
           holder="BO Holdings Overseas SA", company="Blue Orchid Trading Ltd",
           iban="GB33 BUKB 2020 1555 5555 55", tax_id="GB123456789",
           country="United Kingdom", email="finance@blueorchid.co.uk")

    # Edge case: company name matches the sanctions / denied-parties list
    # ("crimson petro") -> BLOCKER -> REJECTED + human escalation.
    letter("pdf_sanctions_hit.pdf",
           holder="Crimson Petro GmbH", company="Crimson Petro GmbH",
           iban="DE89 3704 0044 0532 0130 00", tax_id="DE123456789",
           country="Germany", email="ops@crimsonpetro.example")
