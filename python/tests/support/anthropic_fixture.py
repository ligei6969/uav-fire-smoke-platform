"""Anthropic response builder reused from claude-code-from-scratch.

Source: steps/mock_anthropic.py, _message_from_turn.
Copyright (c) 2025 Windy3f3f3f3f. MIT License; see THIRD_PARTY_NOTICES.md.
Only the pure response builder is imported, without HTTP servers or file logging.
"""


def _message_from_turn(turn, model, req_index):
    content = []
    if turn.get("text"):
        content.append({"type": "text", "text": turn["text"]})
    for j, t in enumerate(turn.get("tools", [])):
        content.append({"type": "tool_use", "id": f"toolu_mock_{req_index}_{j}",
                        "name": t["name"], "input": t.get("input", {})})
    stop_reason = "tool_use" if turn.get("tools") else "end_turn"
    usage = turn.get("usage", {"input_tokens": 100, "output_tokens": 20})
    return {"id": f"msg_mock_{req_index}", "type": "message", "role": "assistant",
            "model": model, "content": content, "stop_reason": stop_reason,
            "stop_sequence": None, "usage": usage}
