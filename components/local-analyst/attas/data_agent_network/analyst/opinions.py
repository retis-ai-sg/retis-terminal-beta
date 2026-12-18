"""What an analyst's opinion is and how a Persona's reply is read as one: the part of contracts.py Local Analyst runs."""
import json

from jsonschema import Draft202012Validator, FormatChecker


LABELS = ["positive", "negative", "neutral", "mixed", "unknown"]
TEXT = {"type": "string", "minLength": 1, "maxLength": 300}
SENTIMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"enum": LABELS},
        "score": {"type": ["number", "null"], "minimum": -1, "maximum": 1},
        "confidence": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
    },
    "required": ["label", "score", "confidence"], "additionalProperties": False,
}
OPINION_SCHEMA = {
    "type": "object",
    "properties": {
        "comment": {"type": "string", "minLength": 1, "maxLength": 20000},
        "sentiment": SENTIMENT_SCHEMA,
        "subject_sentiments": {"type": "array", "maxItems": 20, "items": {
            **SENTIMENT_SCHEMA,
            "properties": {**SENTIMENT_SCHEMA["properties"], "subject": TEXT},
            "required": [*SENTIMENT_SCHEMA["required"], "subject"],
        }},
    },
    "required": ["comment", "sentiment"], "additionalProperties": False,
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def check(schema, value):
    # jsonschema treats NaN as a number; reject it at the serialization boundary.
    encode(value)
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(value)
    return value


def opinion(value, *, scale=1):
    for _ in range(5):
        if not isinstance(value, dict):
            break
        if value.get("error") or value.get("status") in {"failed", "error", "unavailable"}:
            raise ValueError("Persona returned an error.")
        if "comment" in value:
            break
        child = next((value[k] for k in ("conversation", "result", "outgoing_text", "answer", "text")
                      if k in value), None)
        if child is None:
            break
        value = child
    if isinstance(value, str):
        if len(value) > 100000:
            raise ValueError("Persona reply exceeds the structured opinion limit.")
        text = value.strip()
        if text.startswith("```json\n") and text.endswith("```"):
            text = text[8:-3].strip()
        elif text.startswith("```\n") and text.endswith("```"):
            text = text[4:-3].strip()
        value = json.loads(text)
    schema = OPINION_SCHEMA
    if scale == 100:
        # A separate method contract changes the incoming units. Stored score
        # keeps the original -1..1 semantics for existing consumers.
        import copy
        value = copy.deepcopy(value)
        schema = copy.deepcopy(OPINION_SCHEMA)
        schema["properties"]["sentiment"]["properties"]["score"].update(minimum=-100, maximum=100)
        schema["properties"].pop("subject_sentiments")
    check(schema, value)
    if not value["comment"].strip():
        raise ValueError("Persona comment is empty.")
    for item in [value["sentiment"], *value.get("subject_sentiments", [])]:
        if item["label"] == "unknown" and item["score"] is not None:
            raise ValueError("Unknown sentiment must have a null score.")
        score = item["score"]
        if score is not None and ((item["label"] == "positive" and score <= 0)
                                  or (item["label"] == "negative" and score >= 0)
                                  or (item["label"] == "neutral" and score != 0)):
            raise ValueError("Sentiment label and score disagree.")
    subjects = [item["subject"] for item in value.get("subject_sentiments", [])]
    if len(set(subjects)) != len(subjects) or any(not subject.strip() for subject in subjects):
        raise ValueError("Subject sentiments need distinct nonblank subjects.")
    if scale == 100:
        value["sentiment_value"] = value["sentiment"]["score"]
        if value["sentiment"]["score"] is not None:
            value["sentiment"]["score"] /= 100
    return value
