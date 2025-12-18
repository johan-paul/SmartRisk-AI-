import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage


def send_email(to_email: str, subject: str, body: str, subtype: str = "plain", inline_images: dict = None) -> dict:
    """
    Send an email with optional inline images.
    - subtype: "plain" or "html"
    - inline_images: {"cid_name": image_bytes}
    """
    sender = os.getenv("EMAIL_SENDER")
    password = os.getenv("EMAIL_PASSWORD")
    smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", 465))

    if not (sender and password):
        return {"status": "disabled", "error": "Email env vars not set"}

    try:
        msg = MIMEMultipart("related")  # allows HTML + images
        msg["From"] = sender
        msg["To"] = to_email
        msg["Subject"] = subject

        # Alternative container for plain/HTML
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(body, subtype, "utf-8"))
        msg.attach(alt)

        # Inline images
        if inline_images:
            for cid, img_bytes in inline_images.items():
                image = MIMEImage(img_bytes)
                image.add_header("Content-ID", f"<{cid}>")   # must match cid in HTML
                image.add_header("Content-Disposition", "inline", filename=cid)
                msg.attach(image)

        with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
            server.login(sender, password)
            server.send_message(msg)

        return {"status": "sent"}
    except Exception as e:
        return {"status": "failed", "error": str(e)}
