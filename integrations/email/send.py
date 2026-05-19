import os

from prompts.strings import *
try:
    from core.llm import gpt_4o
except Exception:
    gpt_4o = None

import smtplib
import json
from typing import List
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    load_dotenv = lambda *a, **k: None
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

import re

load_dotenv()

def send_email(recipient_emails: List[str], subject: str, body: str, cc_emails: List[str] = []) -> dict:
    """
    Send an email to specified recipients.
    Args:
        recipient_emails (List[str]): List of recipient email addresses.
        subject (str): Subject of the email.
        body (str): Body of the email in HTML format.
        cc_emails (Optional[List[str]]): Optional list of CC email addresses.
    Returns:
        dict: Status of the email sending operation.
    """
    cc_emails = cc_emails or []

    # Create the email message
    msg = MIMEMultipart()
    msg["From"] = os.getenv("VERSAAPP_SENDER_EMAIL")
    msg["To"] = ", ".join(recipient_emails)
    if cc_emails:
        msg["Cc"] = ", ".join(cc_emails)
    else:
        msg["Cc"]  = ""
    msg["Subject"] = subject

    # Attach the email body
    # Ensure signature is VersaApp (append if not present)
    def _ensure_signature_html(bhtml: str) -> str:
        try:
            if not bhtml:
                return bhtml or ''
            # Replace common LLM placeholders like [Your Name] with configured sender name
            sender_name = os.getenv("VERSAAPP_SENDER_NAME") or os.getenv("VERSAAPP_SENDER") or "VersaApp"
            try:
                bhtml = bhtml.replace("[Your Name]", sender_name).replace("[your name]", sender_name).replace("[Your name]", sender_name).replace("[YOUR NAME]", sender_name)
            except Exception:
                pass

            low = bhtml.lower()
            # If signature already contains VersaApp, assume it's present and return
            if 'versaapp' in low:
                return bhtml

            # If LLM included 'Best regards' but did not include a name, try to inject sender_name
            if 'best regards' in low:
                try:
                    # Replace patterns like: Best regards,</p>\s*<p>[Your Name]</p>
                    bhtml = re.sub(r'(?i)(best regards[,\s]*</p>\s*<p>\s*)(\[.*?name.*?\])(\s*</p>)', lambda m: m.group(1) + sender_name + m.group(3), bhtml)
                    low = bhtml.lower()
                    if 'versaapp' in low:
                        return bhtml
                except Exception:
                    pass

            signature = '<p>Best regards,<br/>VersaApp</p>'
            if '</body>' in low:
                idx = low.rfind('</body>')
                return bhtml[:idx] + signature + bhtml[idx:]
            if '</html>' in low:
                idx = low.rfind('</html>')
                return bhtml[:idx] + signature + bhtml[idx:]
            return bhtml + signature
        except Exception:
            return bhtml

    body = _ensure_signature_html(body)
    msg.attach(MIMEText(body, "html"))

    try:
        # Connect to the SMTP server
        smtp_server = os.getenv("SMTP_SERVER") or os.getenv("EMAIL_SERVER") or ''
        smtp_port = os.getenv("SMTP_PORT") or os.getenv("EMAIL_PORT") or ''
        try:
            smtp_port_int = int(smtp_port) if smtp_port else 587
        except Exception:
            smtp_port_int = 587

        server = smtplib.SMTP(smtp_server, smtp_port_int, timeout=30)
        try:
            server.starttls()
        except Exception:
            # Some local SMTP servers don't support STARTTLS
            pass

        # Optional auth
        smtp_user = os.getenv("SMTP_USER") or os.getenv("EMAIL_USER") or ''
        smtp_pass = os.getenv("SMTP_PASSWORD") or os.getenv("EMAIL_PASSWORD") or os.getenv("SMTP_PASS") or ''
        if smtp_user and smtp_pass:
            try:
                server.login(smtp_user, smtp_pass)
            except Exception:
                pass

        # Send the email
        all_recipients = recipient_emails + cc_emails
        server.sendmail(os.getenv("VERSAAPP_SENDER_EMAIL"), all_recipients, msg.as_string())

        # Disconnect from the server
        try:
            server.quit()
        except Exception:
            pass

        print("Email sent successfully!")
        return {"status": "success", "message": "Email sent successfully."}
    except Exception as e:
        print(f"Failed to send email: {e}")
        return {"status": "error", "message": f"Failed to send email: {e}"}



def draft_email_by_llm(email_context: str, recipient_emails: List[str], cc_emails: List[str] = []) -> dict:
    """
    Draft an email using LLM based on provided context and instructions.
    Args:
        email_context (str): Context and instructions for drafting the email.
    Returns:
        str: Drafted email content.
    """
    # If LLM helper isn't available, try to parse a JSON email_context and send directly
    if gpt_4o is None:
        try:
            parsed = json.loads(email_context)
            subject = parsed.get('subject') or parsed.get('Email Subject') or parsed.get('Subject') or 'No Subject'
            body = parsed.get('body') or parsed.get('Email Body') or ''
            return send_email(recipient_emails=recipient_emails, subject=subject, body=body, cc_emails=cc_emails)
        except Exception:
            return {"status": "error", "message": "LLM helper not available"}

    # Ask the LLM to return JSON containing subject and an HTML-formatted body
    user_content = (
        f"{email_context}\n\nPlease return a JSON object with keys 'Email Subject' and 'Email Body'. "
        "The 'Email Body' must be an HTML-formatted string suitable as the HTML body of an email. "
        "Use <p> for paragraphs and <ul>/<ol>/<table> where appropriate. Do NOT return Markdown or include <script> tags. "
        "Do NOT include a closing sign-off (e.g., 'Best regards' or a name) or placeholders like [Your Name]; "
        "we will append the 'VersaApp' signature when sending."
    )

    messages = [
        {"role": "system", "content": EMAIL_AGENT_SYSTEM_PROMPT},
        {"role": "user", "content": user_content}
    ]
    response: str = gpt_4o(messages)

    if "```json" in response:
        response = response.replace("```json", "").replace("```", "")

    result = json.loads(response)

    subject = result.get("Email Subject", "No Subject")
    body = result.get("Email Body", "No Body")

    result = send_email(
        recipient_emails=recipient_emails,
        subject=subject,
        body=body,
        cc_emails=cc_emails
    )
    return result
