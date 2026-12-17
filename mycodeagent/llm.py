from openai import OpenAI
from config import API_KEY, BASE_URL, MODEL


client = OpenAI(api_key=API_KEY, base_url=BASE_URL)


def call_llm(tools, messages):
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=tools,
        tool_choice="auto",
        parallel_tool_calls=True,
    )
    return response.choices[0].message


def jsonify_tool_calls(tool_calls):
    if tool_calls:
        return [call.model_dump(mode="json", exclude_none=True) for call in tool_calls]
    return None
