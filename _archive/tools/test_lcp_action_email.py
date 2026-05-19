#!/usr/bin/env python3
import sys
import os
import json

# Ensure repo root is importable
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lcp import lcp_execute as exe

# Monkeypatch the LLM helper to avoid external calls
def stub_call_llm(message, category, extra=None):
    return json.dumps({
        "Email Subject": "[STUB] Test Subject",
        "Email Body": f"This is a stubbed body. Extra: {extra}\nMessage snippet: {str(message)[:200]}"
    })

exe.call_llm = stub_call_llm
# Use repository email helper that reads SMTP config from .env
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

def direct_send(recipient_emails, subject, body, cc_emails=None):
    cc_emails = cc_emails or []
    sender = os.getenv('VERSAAPP_SENDER_EMAIL') or os.getenv('SENDER_EMAIL') or os.getenv('EMAIL_SENDER') or ''
    smtp_server = os.getenv('SMTP_SERVER') or ''
    smtp_port = int(os.getenv('SMTP_PORT') or 0)

    msg = MIMEMultipart()
    msg['From'] = sender
    msg['To'] = ", ".join(recipient_emails)
    msg['Subject'] = subject
    if cc_emails:
        msg['Cc'] = ", ".join(cc_emails)
    msg.attach(MIMEText(body, 'html'))

    try:
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        all_recipients = recipient_emails + cc_emails
        server.sendmail(sender, all_recipients, msg.as_string())
        server.quit()
        return {'status': 'success', 'message': 'Email sent'}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}

exe.send_email_fn = direct_send

node_trigger = {'id':'node_trigger','index':0,'type':'trigger_api','config':{'inputMap':'{}'}}
node_email = {
    'id':'node_email',
    'index':1,
    'type':'action_email',
    'config':{
        'to':'krish.prasad@sce.com',
        'cc':'',
        'subject':'Test Subject',
        'body':'Please notify {name} about the incident.',
        'send': True
    }
}

payload = {'workflow': {'nodes':[node_trigger, node_email]}}
result = exe.execute_workflow(payload, runtime_data={'name':'Alice'}, stop_on_error=False)
print(json.dumps(result, indent=2, ensure_ascii=False))
