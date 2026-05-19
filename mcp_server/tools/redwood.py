"""Redwood scheduler tool descriptors."""

from integrations.redwood.apis import *  # noqa: F401,F403

redwood_tools = [
    {
        "name": "redwood_get_job_definition",
        "description": "Fetches the details of the job definition and provides the result in string.",
        "input_schema": {"job_definition": "string"},
        "fn": redwood_get_job_definition,
    },
    {
        "name": "redwood_hold_job",
        "description": "Puts the specified job on hold and provides the result in string.",
        "input_schema": {"job_id": "integer"},
        "fn": redwood_hold_job,
    },
    {
        "name": "redwood_release_job",
        "description": "Releases the specified job from hold and provides the result in string.",
        "input_schema": {"job_id": "integer"},
        "fn": redwood_release_job,
    },
    {
        "name": "redwood_submit_job",
        "description": "Submits a job to Redwood and provides the result in string.",
        "input_schema": {"job_definition": "string"},
        "fn": redwood_submit_job,
    },
    {
        "name": "submit_job_chain_adhoc_schedule",
        "description": "Submit a job chain ad-hoc schedule in Redwood.",
        "input_schema": {
            "partition_data": "string",
            "queue": "string",
            "requested_start_time": "string",
        },
        "fn": submit_job_chain_adhoc_schedule,
    },
]
