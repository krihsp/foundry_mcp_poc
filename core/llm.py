
import os
from openai import AzureOpenAI
from dotenv import load_dotenv
import httpx
import time
from core.logger import get_logger

load_dotenv()  # Load environment variables from .env file

_logger = get_logger("llm")

def gpt_4o(messages):
    # Load environment variables
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    deployment = os.getenv("MODEL_DEPLOYMENT_NAME")
    subscription_key = os.getenv("AZURE_OPENAI_API_KEY")
    version = os.getenv("MODEL_API_VERSION")

    _logger.info(
        "LLM call start  |  model=%s  |  messages=%d",
        deployment,
        len(messages),
    )
    gpt_4o_start_time = time.perf_counter()

    # Initialize Azure OpenAI client with key-based authentication
    client = AzureOpenAI(
        azure_endpoint=endpoint,
        api_key=subscription_key,
        api_version=version,
        http_client = httpx.Client(verify=False, timeout=600.0)
    )

    try:
        # Generate the completion
        completion = client.chat.completions.create(
            model=deployment,
            messages=messages,
            temperature=0.7,
            top_p=0.95,
            frequency_penalty=0,
            presence_penalty=0,
            stop=None,
            stream=False
        )

        result = completion.choices[0].message.content

        gpt_4o_end_time = time.perf_counter()
        latency_ms = round((gpt_4o_end_time - gpt_4o_start_time) * 1000, 2)

        usage = completion.usage
        _logger.info(
            "LLM call complete  |  model=%s  |  latency_ms=%.2f  |  prompt_tokens=%s  |  completion_tokens=%s",
            deployment,
            latency_ms,
            getattr(usage, "prompt_tokens", "n/a"),
            getattr(usage, "completion_tokens", "n/a"),
        )
        return result

    except Exception as e:
        gpt_4o_end_time = time.perf_counter()
        latency_ms = round((gpt_4o_end_time - gpt_4o_start_time) * 1000, 2)
        _logger.error(
            "LLM call FAILED  |  model=%s  |  latency_ms=%.2f  |  error=%s",
            deployment, latency_ms, e, exc_info=True,
        )
        raise

    # result = json.loads(completion.to_json())

    # result = result["choices"][0]["message"]["content"]
    # result = result.strip("```json").strip("")

    # gpt_4o_end_time = time.perf_counter()
    # gpt_4o_latency = gpt_4o_end_time - gpt_4o_start_time

    # usage = completion.usage

    # cost_info = cost_tracker.track_call(
    #     model=deployment,
    #     prompt_tokens=usage.prompt_tokens,
    #     completion_tokens=usage.completion_tokens
    # )

    # llm_input_query_encoded = [
    #     base64.b64encode(json.dumps(item, ensure_ascii=False).encode("utf-8")).decode("ascii")
    #     for item in messages
    # ]

    # # Insert tracking info into Cosmos DB
    # try:
    #     last_id = get_last_id(
    #         cosmos_db_init_key(database_name="scem-a-cos-vsa-tracker-001", container_name="llm_cost")
    #     )

    #     cost_before_current_call = get_llm_cost_before_call(
    #         cosmos_db_init_key(database_name="scem-a-cos-vsa-tracker-001", container_name="llm_cost")
    #     )
        
    #     if last_id and isinstance(last_id, str):
    #         suffix_digits = ""
    #         for ch in reversed(last_id):
    #             if ch.isdigit():
    #                 suffix_digits = ch + suffix_digits
    #                 # print("Suffix digits:", suffix_digits)
    #             else:
    #                 break

    #         if suffix_digits:
    #             prefix = last_id[: -len(suffix_digits)]
    #             next_num = int(suffix_digits) + 1
    #             new_id = f"{prefix}{next_num:0{len(suffix_digits)}d}"
    #         else:
    #             new_id = f"{last_id}_1"
    #     elif last_id and isinstance(last_id, int):
    #         new_id = str(last_id + 1)
    #     else:
    #         new_id = "VSALLMCOST000001"

    #     tracking_item = {
    #                 "id": new_id,
    #                 "model": deployment,
    #                 "prompt_tokens": usage.prompt_tokens,
    #                 "llm_latency_seconds": round(gpt_4o_latency, 6),
    #                 "llm_input_query": llm_input_query_encoded,
    #                 "llm_response": str(base64.b64encode(result.encode("utf-8")).decode("ascii")),
    #                 "completion_tokens": usage.completion_tokens,
    #                 "call_cost_usd": cost_info["call_cost_usd"],
    #                 "cost_before_current_call": cost_before_current_call,
    #                 "cost_after_call": cost_before_current_call + cost_info["call_cost_usd"]
    #             }
    #     tracking_info_insert_result = insert_tracking_info(tracking_item, container_name="llm_cost")
    # except Exception as e:
    #     print("Error inserting tracking info into Cosmos DB:", e)

    return result


# hostname = "iewcpwtr01.sce.eix.com"
# current_cpu_utilization = "95%"
# server_owner = "John Doe"
# incident_number = "INC1234567"

# user_query = f"Server Name: {hostname}, Current CPU Utilization: {current_cpu_utilization}. Server Owner: {server_owner}. Write an email to inform John Doe about the high CPU utilization on his server and suggest possible actions to mitigate the issue and also ask for downtime approval to restart the server. The incident number is {incident_number}."
# gpt_4o_messages = [
#     {"role": "system", "content": strings.EMAIL_AGENT_SYSTEM_PROMPT},
#     {"role": "user", "content": user_query}
# ]
# gpt_4o(gpt_4o_messages)