"""The usual model servers on this computer and the address of each, and Local LLM's settings: data alone.

`phemacast.pulsers.local_models` asks these servers; a build that only describes them, such as Local LLM's settings in
scripts/build_components.py, reads them from here, without the pulser's libraries (Anthropic's SDK, httpx, FastAPI).
Local LLM reads the same settings (`settings()`) and its Local Chat admin page writes them
(phemacast/pulsers/local_chat.py), so Retis MAS Manager's form and that page always agree.
"""
from __future__ import annotations

from typing import Any, Mapping

# Each server's usual address on this computer.
KNOWN_SERVERS = (
    {'id': 'ollama', 'name': 'Ollama', 'port': 11434},
    {'id': 'lmstudio', 'name': 'LM Studio', 'port': 1234},
    {'id': 'vllm', 'name': 'vLLM', 'port': 8000},
    {'id': 'llamacpp', 'name': 'llama.cpp', 'port': 8080},  # also llamafile, LocalAI and mlx_lm.server by default
    {'id': 'jan', 'name': 'Jan', 'port': 1337},
    {'id': 'gpt4all', 'name': 'GPT4All', 'port': 4891},
    {'id': 'textgen', 'name': 'Text Generation WebUI', 'port': 5000},  # also TabbyAPI; macOS AirPlay answers 403 here
    {'id': 'koboldcpp', 'name': 'KoboldCpp', 'port': 5001},
    {'id': 'xinference', 'name': 'Xinference', 'port': 9997},
    {'id': 'docker', 'name': 'Docker Model Runner', 'port': 12434, 'path': '/engines/v1'},
    {'id': 'sglang', 'name': 'SGLang', 'port': 30000},
    {'id': 'exo', 'name': 'exo', 'port': 52415},
)


def default_url(known: Mapping[str, Any]) -> str:
    """A known server's usual address on this computer."""
    return f"http://127.0.0.1:{known['port']}{known.get('path', '/v1')}"


LOOPBACK_URL = r'https?://(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?'
MODEL_NAME = r'[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,199}'
# Local Chat's settings (Alvin, 2026-12-05, Office LLM plan): the Manager's form shows them, and the admin page changes
# them at once. The log is off until the owner turns it on.
CHAT_SETTINGS = (
    {'id': 'allowed_models', 'type': 'list', 'max_items': 32, 'max_length': 200, 'default': [], 'pattern': MODEL_NAME,
     'names': {'en': 'Models people may use', 'zh-Hant': '可使用的模型'},
     'descriptions': {'en': 'Local Chat offers only these models, one per line. Empty: every model found.',
                      'zh-Hant': '本機對話只提供這些模型，每行一個。留空則提供找到的所有模型。'}},
    {'id': 'history_days', 'type': 'number', 'integer': True, 'minimum': 1, 'maximum': 3650, 'default': 90,
     'names': {'en': 'Keep conversations (days)', 'zh-Hant': '對話保留天數'},
     'descriptions': {'en': "Each person's conversations, on this computer.", 'zh-Hant': '每個人的對話，保存在這台電腦上。'}},
    {'id': 'answers_per_server', 'type': 'number', 'integer': True, 'minimum': 1, 'maximum': 8, 'default': 1,
     'names': {'en': 'Answers at a time per server', 'zh-Hant': '每台伺服器同時回答數'},
     'descriptions': {'en': 'Others wait in line.', 'zh-Hant': '其他人依序等候。'}},
    {'id': 'longest_answer', 'type': 'number', 'integer': True, 'minimum': 10, 'maximum': 3600, 'default': 300,
     'names': {'en': 'Longest answer (seconds)', 'zh-Hant': '最長回答時間（秒）'},
     'descriptions': {'en': 'An answer still writing then stops.', 'zh-Hant': '超過時間仍在回答就會停止。'}},
    {'id': 'longest_wait', 'type': 'number', 'integer': True, 'minimum': 10, 'maximum': 3600, 'default': 600,
     'names': {'en': 'Longest wait in line (seconds)', 'zh-Hant': '最長排隊時間（秒）'},
     'descriptions': {'en': 'A question still waiting then gives up.', 'zh-Hant': '超過時間仍在排隊的問題會放棄。'}},
    {'id': 'context_chars', 'type': 'number', 'integer': True, 'minimum': 1000, 'maximum': 400000, 'default': 24000,
     'names': {'en': 'Recent messages sent with a question (characters)', 'zh-Hant': '每次提問附帶的近期訊息（字元）'},
     'descriptions': {'en': "As much of the conversation as the model's context allows.",
                      'zh-Hant': '在模型的上下文長度內附帶的對話內容。'}},
    {'id': 'log_on', 'type': 'boolean', 'default': False,
     'names': {'en': 'Log questions and answers', 'zh-Hant': '記錄問題與回答'},
     'descriptions': {'en': 'Who asked, when, which model, the question and the answer, on this computer. Local Chat says '
                            'so while it is on.',
                      'zh-Hant': '在這台電腦上記錄提問者、時間、模型、問題與回答。開啟時本機對話會顯示提示。'}},
    {'id': 'log_days', 'type': 'number', 'integer': True, 'minimum': 1, 'maximum': 3650, 'default': 365,
     'names': {'en': 'Keep the log (days)', 'zh-Hant': '紀錄保留天數'}},
    # Phase 4 (Alvin, 2026-12-09, "config in settings"): whether a model may call tools while it answers, and whether
    # each call waits for the person's OK (phemacast/llm_chat/tools.py). Every tool only reads.
    {'id': 'chat_tools', 'type': 'choice', 'default': 'on',
     'options': [{'value': 'on', 'names': {'en': 'On', 'zh-Hant': '開啟'}},
                 {'value': 'ask', 'names': {'en': 'Ask before each call', 'zh-Hant': '每次呼叫前詢問'}},
                 {'value': 'ask_once', 'names': {'en': 'Ask once a conversation', 'zh-Hant': '每個對話詢問一次'}},
                 {'value': 'off', 'names': {'en': 'Off', 'zh-Hant': '關閉'}}],
     'names': {'en': 'Tools in answers', 'zh-Hant': '回答時使用工具'},
     'descriptions': {'en': 'A model that can use tools may search the office library, the conversation\'s documents and '
                            'the person\'s own conversations, tell the time, calculate, and read the person\'s open Terminal '
                            'windows through their Terminal. Every tool only reads. Ask: each call waits for the '
                            'person\'s OK.',
                      'zh-Hant': '能使用工具的模型可搜尋辦公室文件庫、對話的文件與使用者自己的對話、查看時間、計算，並透過使用者的終端機讀取其開啟的視窗。'
                                 '所有工具都只讀取。詢問：每次呼叫都要等使用者同意。'}},
)
# Local Chat's documents (Alvin, 2026-12-09, phase 3), set in Retis MAS Manager only: the embedding model that turns
# passages into vectors (a model a server on this computer already has; nothing is downloaded), and the office
# library's folder (each folder in it a collection).
LIBRARY_SETTINGS = (
    {'id': 'embedding_model', 'type': 'text', 'max_length': 200, 'default': '', 'pattern': MODEL_NAME,
     'names': {'en': 'Embedding model', 'zh-Hant': '嵌入模型'},
     'descriptions': {'en': 'For documents in Local Chat: an embedding model a model server on this computer has, such '
                            'as nomic-embed-text or bge-m3. Empty: a document is read only when it fits whole.',
                      'zh-Hant': '供本機對話的文件使用：這台電腦上模型伺服器已有的嵌入模型，例如 nomic-embed-text 或 bge-m3。'
                                 '留空則只在文件能整份放入時才讀取。'}},
    # Chosen in the MAS Manager's folder browser, never typed (Alvin, 2026-12-14: "browse the folder no manual input").
    {'id': 'library_folder', 'type': 'folder', 'max_length': 400, 'default': '',
     'names': {'en': 'Office library folder', 'zh-Hant': '辦公室文件庫資料夾'},
     'descriptions': {'en': 'PDF, Word and text files everyone may ask about in Local Chat; each folder in it is a '
                            'collection. Kept in Local AssetStorage. Clear: no library.',
                      'zh-Hant': '大家可在本機對話中詢問的 PDF、Word 與文字檔；其中每個資料夾是一個集合。內容保存在本機資產儲存。'
                                 '清除則不使用文件庫。'}},
)


def settings() -> tuple:
    """Local LLM's settings: one row per usual model server (asked or not, and its address), then the servers added by
    address, the default model, and Local Chat's. The page shows each server's state beside its row (the pulser's
    health details)."""
    fields = []
    for server in KNOWN_SERVERS:
        group = {'id': server['id'], 'names': {'en': server['name']}}
        fields.append({'id': server['id'] + '_on', 'type': 'boolean', 'default': True, 'group': group,
                       'names': {'en': 'Use', 'zh-Hant': '使用'}})
        fields.append({'id': server['id'] + '_url', 'type': 'text', 'max_length': 200, 'pattern': LOOPBACK_URL,
                       'default': default_url(server), 'group': group, 'names': {'en': 'Address', 'zh-Hant': '位址'}})
    fields.append({'id': 'servers', 'type': 'list', 'max_items': 8, 'max_length': 200, 'default': [], 'pattern': LOOPBACK_URL,
                   'names': {'en': 'Other model servers', 'zh-Hant': '其他模型伺服器'},
                   'descriptions': {'en': 'OpenAI-compatible servers on this computer that are not listed above, one address per '
                                          'line, such as http://127.0.0.1:9000/v1.',
                                    'zh-Hant': '上方未列出、這台電腦上的 OpenAI 相容伺服器，每行一個位址，例如 http://127.0.0.1:9000/v1。'}})
    fields.append({'id': 'model', 'type': 'text', 'max_length': 200, 'default': '', 'pattern': MODEL_NAME,
                   'names': {'en': 'Default model', 'zh-Hant': '預設模型'},
                   'descriptions': {'en': 'Used when a call names no model, such as qwen3:8b. Empty: the first model found.',
                                    'zh-Hant': '呼叫未指定模型時使用，例如 qwen3:8b。留空則使用找到的第一個模型。'}})
    return (*fields, *(dict(field) for field in CHAT_SETTINGS), *(dict(field) for field in LIBRARY_SETTINGS))
