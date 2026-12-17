import json
import re
import uuid

from config import WORKDIR


LARGE_RESULT_CHAR_LIMIT = 30000
TOOL_RESULT_BATCH_CHAR_LIMIT = 20000
TOOL_RESULT_PREVIEW_LEN = 2000
TOOL_RESULTS_DIR = WORKDIR / ".task_outputs/tool-results/"
TRANSCRIPT_TRIGGER_CNT = 50
TRANSCRIPT_TARGET_CNT = 30
TRANSCRIPTS_DIR = WORKDIR / ".transcripts"


def is_tool(block: dict):
    return block.get("role") == "tool"


def get_content(block: dict):
    return str(block.get("content", ""))


def persist_large_output(tool_use_id: str, output: str):
    TOOL_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = TOOL_RESULTS_DIR / f"{tool_use_id}.txt"
    with open(path, "w", encoding="utf-8") as f:
        f.write(output)
    return path


def persist_transcript(messages: list):
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    path = TRANSCRIPTS_DIR / f"transcript_{uuid.uuid4().hex}.jsonl"
    lines = [json.dumps(msg) + "\n" for msg in messages]
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    return path


def tool_result_budget(messages: list, tool_call_ids: list):
    # 获取最近一次的工具调用结果
    ids = set(tool_call_ids)
    tool_blocks = [msg for msg in messages 
                   if msg["role"] == "tool" and msg["tool_call_id"] in ids]
    
    # 计算工具返回结果的字符总数
    total = sum(len(get_content(block)) for block in tool_blocks)
    
    # 按工具结果长度从大到小排序
    sorted_blocks = sorted(
        tool_blocks, 
        key=lambda block: len(get_content(block)), 
        reverse=True
    )
    for block in sorted_blocks:
        if total <= TOOL_RESULT_BATCH_CHAR_LIMIT:
            break
        
        tool_call_id = block["tool_call_id"]
        output = get_content(block)
        if len(output) <= LARGE_RESULT_CHAR_LIMIT:
            continue
        
        compatced_path = persist_large_output(tool_call_id, output)
        preview = output[:TOOL_RESULT_PREVIEW_LEN]
        compacted_content = (
            f"<persisted-output>\nFull output: {compatced_path}\n"
            f"Preview:\n{preview}\n</persisted-output>"
        )
        block["content"] = compacted_content
        
        total = total - (len(output) - len(compacted_content))
    
    return messages
        
        
def snip_compact(messages: list, active_request: str) -> list:
    if len(messages) < TRANSCRIPT_TRIGGER_CNT:
        return messages
    
    # 截取消息[left,right)
    left = 3
    # 减1是去掉作为摘要的消息
    right = len(messages) - (TRANSCRIPT_TARGET_CNT - left - 1)
    
    if is_tool(messages[left]):
        while left < right and is_tool(messages[left]):
            left += 1
    if is_tool(messages[right]):
        while left < right and is_tool(messages[right]):
            right -= 1
    if left >= right:
        return messages
    
    # 要压缩的部分之前已经压缩了，就不压了
    middle = messages[left].get("content", "")
    if left + 1 == right and isinstance(middle, str) and re.fullmatch(r"\[\d+ messages archived at (.+)\]", middle):
        return messages
    
    transcript_path = persist_transcript(messages)
    marker = {
        "role": "user",
        "content": f"[{right - left} messages archived at {transcript_path}]"
    }
    compacted_messages = [*messages[:left], marker, *messages[right:]]
    
    # 避免压缩时，将第一次之后的用户输入给移除了
    active_request_marker = (
        f"Current user request:\n{active_request}\n\n"
        "Conversation summary (reference only):"
    )
    if not any(msg["role"] == "user" 
               and isinstance(msg["content"], str)
               and (msg["content"] == active_request or active_request_marker in msg["content"] ) 
               for msg in compacted_messages):
        compacted_messages.append({
            "role": "user",
            "content": active_request
        })
    
    return compacted_messages