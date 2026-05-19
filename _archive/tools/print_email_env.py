import os, json
print(json.dumps({
    'VERSAAPP_SENDER_EMAIL': os.getenv('VERSAAPP_SENDER_EMAIL'),
    'SENDER_EMAIL': os.getenv('SENDER_EMAIL'),
    'EMAIL_SENDER': os.getenv('EMAIL_SENDER'),
    'SMTP_SERVER': os.getenv('SMTP_SERVER'),
    'SMTP_PORT': os.getenv('SMTP_PORT')
}))
