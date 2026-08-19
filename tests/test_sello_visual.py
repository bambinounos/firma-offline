"""Genera un PDF de prueba con el sello de firma para verificar la apariencia."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fitz

import firma_offline.apariencia as ap


def generar_sello_aislado(
    salida: Path,
    firmante: str = "FELIX OSWALDO ZAVALA ARELLANO",
    rect: tuple = (100, 100, 390, 212),
    posicion_qr: str = "izquierda",
    tamano_texto: float | None = None,
):
    # Crear un PDF en blanco A4 con PyMuPDF
    temp_pdf = salida.with_suffix(".tmp.pdf")
    doc = fitz.open()
    doc.new_page(width=595, height=842)
    doc.save(temp_pdf)
    doc.close()

    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import fields, signers
    from asn1crypto import keys as asn1_keys
    from asn1crypto import x509 as asn1_x509
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from pyhanko_certvalidator.registry import SimpleCertificateStore
    import datetime

    # Generar un certificado autofirmado de prueba
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, firmante),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("localhost")]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    asn1_cert = asn1_x509.Certificate.load(cert.public_bytes(serialization.Encoding.DER))
    asn1_key = asn1_keys.PrivateKeyInfo.load(
        key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    registro = SimpleCertificateStore()
    signer = signers.SimpleSigner(
        signing_cert=asn1_cert,
        signing_key=asn1_key,
        cert_registry=registro,
    )

    payload = ap.construir_payload_qr(
        firmante=firmante,
        razon=ap.RAZON_DEFAULT,
        ubicacion=ap.UBICACION_DEFAULT,
        fecha=ap.fecha_para_qr(datetime.datetime.now()),
        validar_con=ap.URL_VALIDACION,
    )

    lineas = ap.partir_nombre(firmante)
    if tamano_texto is None:
        tamano_qr_calc, tamano_texto = ap.ajustar_layout_sello(
            rect, lineas, pie=ap.PIE_DEFAULT, proporcion_nombre=ap.PROPORCION_NOMBRE,
            posicion_qr=posicion_qr,
        )
        print(f"tamano_qr ajustado: {tamano_qr_calc:.1f}, tamano_texto: {tamano_texto:.1f}")
    else:
        tamano_qr_calc = ap.lado_qr_para(ap.PROPORCION_QR_DEFECTO)

    lado_qr = ap.calcular_lado_qr(
        payload, rect, posicion_qr, ap.PROPORCION_QR_DEFECTO, len(lineas)
    )
    print(f"lado_qr final: {lado_qr:.1f} pt")

    estilo = ap.estilo_qr(
        pie=ap.PIE_DEFAULT,
        tamano_qr=tamano_qr_calc,
        posicion_qr=posicion_qr,
        tamano_texto=tamano_texto,
    )
    params = ap.params_apariencia(firmante, payload, pie=ap.PIE_DEFAULT)

    with open(temp_pdf, "rb") as fh_in, open(salida, "wb") as fh_out:
        writer = IncrementalPdfFileWriter(fh_in)
        spec = fields.SigFieldSpec(
            sig_field_name="Firma1", on_page=0, box=rect
        )
        meta = signers.PdfSignatureMetadata(
            field_name="Firma1",
            reason=ap.RAZON_DEFAULT,
            location=ap.UBICACION_DEFAULT,
            name=firmante,
        )
        pdf_signer = signers.PdfSigner(
            meta,
            signer=signer,
            stamp_style=estilo,
            new_field_spec=spec,
        )
        pdf_signer.sign_pdf(writer, output=fh_out, appearance_text_params=params)

    temp_pdf.unlink(missing_ok=True)
    print(f"PDF guardado en {salida}")


def pdf_a_png(pdf_path: Path, png_path: Path, zoom: float = 4):
    doc = fitz.open(pdf_path)
    page = doc[0]
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat)
    pix.save(png_path)
    doc.close()
    print(f"Imagen guardada en {png_path}")


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent / "salida"
    base.mkdir(exist_ok=True)

    # Recuadro grande para ver bien el detalle
    pdf_grande = base / "test_sello_grande.pdf"
    png_grande = base / "test_sello_grande.png"
    generar_sello_aislado(pdf_grande, rect=(100, 100, 390, 212))
    pdf_a_png(pdf_grande, png_grande, zoom=4)

    # Recuadro pequeño 114x43 (preferencias por defecto)
    pdf_peq = base / "test_sello_pequeno.pdf"
    png_peq = base / "test_sello_pequeno.png"
    generar_sello_aislado(pdf_peq, rect=(100, 100, 214, 143))
    pdf_a_png(pdf_peq, png_peq, zoom=8)
