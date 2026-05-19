"""Email-drafting tool descriptors."""

from integrations.email.send import *  # noqa: F401,F403

email_tools = [
    {
        "name": "draft_email_by_llm",
        "description": "Draft an email using LLM based on provided context.",
        "input_schema": {
            "email_context": "string",
            "recipient_emails": "List[string]",
            "cc_emails": "Optional[List[string]]",
        },
        "fn": draft_email_by_llm,
    },
]
