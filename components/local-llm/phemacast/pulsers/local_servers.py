"""The usual model servers on this computer and the address of each, and Local LLM's settings: data alone.

The settings list only what Local LLM finds on this computer while it runs (release 0.3.5): the servers that answer
at their address, and the models they have, in the MAS Manager's listed rows and menus (prompits.components.settings).
They also take the owner's own keys for cloud model vendors (`CLOUD_VENDORS`, Alvin, 2026-12-29, the exception in
AGENTS.md): a vendor is listed once its key is set and it answers, with the models it lists for that key.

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
    # each call waits for the person's OK (phemacast/llm_chat/tools.py). These tools only read; the ones that act in the
    # person's Terminal are `chat_actions` and `action_models`, and web search is `web_search` (release 0.3 #4).
    {'id': 'chat_tools', 'type': 'choice', 'default': 'on',
     'options': [{'value': 'on', 'names': {'en': 'On', 'zh-Hant': '開啟'}},
                 {'value': 'ask', 'names': {'en': 'Ask before each call', 'zh-Hant': '每次呼叫前詢問'}},
                 {'value': 'ask_once', 'names': {'en': 'Ask once a conversation', 'zh-Hant': '每個對話詢問一次'}},
                 {'value': 'off', 'names': {'en': 'Off', 'zh-Hant': '關閉'}}],
     'names': {'en': 'Tools in answers', 'zh-Hant': '回答時使用工具'},
     'descriptions': {'en': 'A model that can use tools may search the office library, the conversation\'s documents and '
                            'the person\'s own conversations, tell the time, calculate, and read the person\'s open Terminal '
                            'windows and news through their Terminal. These tools only read. Ask: each call waits for '
                            'the person\'s OK. Off: no tools at all.',
                      'zh-Hant': '能使用工具的模型可搜尋辦公室文件庫、對話的文件與使用者自己的對話、查看時間、計算，並透過使用者的終端機讀取其開啟的視窗與新聞。'
                                 '這些工具只讀取。詢問：每次呼叫都要等使用者同意。關閉：完全不使用工具。'}},
    # Release 0.3 #4 (Alvin, 2026-12-17, "Approve, use Brave"; docs/plans/release-0.3-4-local-chat-acts.md). Acting is
    # never "on": the person's Terminal asks about each change (D9).
    {'id': 'chat_actions', 'type': 'choice', 'default': 'ask',
     'options': [{'value': 'ask', 'names': {'en': 'Ask in the Terminal', 'zh-Hant': '在終端機詢問'}},
                 {'value': 'off', 'names': {'en': 'Off', 'zh-Hant': '關閉'}}],
     'names': {'en': 'Acting in the Terminal', 'zh-Hant': '在終端機中操作'},
     'descriptions': {'en': 'The models you let act may open pages, set parameters, use controls and arrange windows in '
                            'the person\'s Terminal. The person allows each change on a card there. Never deletes, sends, '
                            'schedules or trades.',
                      'zh-Hant': '您允許操作的模型可在使用者的終端機開啟頁面、設定參數、使用控制項與排列視窗。每次變更都由使用者在終端機的卡片上同意。'
                                 '絕不刪除、傳送、排程或交易。'}},
    {'id': 'action_models', 'type': 'list', 'max_items': 32, 'max_length': 200, 'default': [], 'pattern': MODEL_NAME,
     'names': {'en': 'Models that may act', 'zh-Hant': '可操作終端機的模型'},
     'descriptions': {'en': 'Only these models may act in the Terminal, one per line. Empty: none.',
                      'zh-Hant': '只有這些模型可在終端機中操作，每行一個。留空則沒有任何模型可操作。'}},
    {'id': 'web_search', 'type': 'choice', 'default': 'off',
     'options': [{'value': 'off', 'names': {'en': 'Off', 'zh-Hant': '關閉'}},
                 {'value': 'ask', 'names': {'en': 'Ask before each search', 'zh-Hant': '每次搜尋前詢問'}},
                 {'value': 'on', 'names': {'en': 'On', 'zh-Hant': '開啟'}}],
     'names': {'en': 'Web search', 'zh-Hant': '網路搜尋'},
     'descriptions': {'en': 'Uses each person\'s own search key, kept in their Terminal. The words searched for go to the '
                            'search provider.',
                      'zh-Hant': '使用每個人自己的搜尋金鑰，金鑰只保存在其終端機。搜尋的字詞會傳送給搜尋服務商。'}},
    # Release 0.3 #5 (Alvin, 2026-12-22, "Approve the note"): whether people may let Local Chat remember what they tell
    # it about themselves. Each person still turns it on for themselves.
    {'id': 'chat_memory', 'type': 'choice', 'default': 'on',
     'options': [{'value': 'on', 'names': {'en': 'Each person chooses', 'zh-Hant': '由每個人自行選擇'}},
                 {'value': 'off', 'names': {'en': 'Off', 'zh-Hant': '關閉'}}],
     'names': {'en': 'Memory', 'zh-Hant': '記憶'},
     'descriptions': {'en': 'Each person may let Local Chat remember what they tell it about themselves, learned by the '
                            'model on this computer and kept here for that person alone. Off: nothing is learned or used; '
                            'what is kept stays until each person deletes it.',
                      'zh-Hant': '每個人可讓本機對話記住自己說過的事，由這台電腦上的模型整理，只為本人保存在這台電腦。關閉：不再學習也不使用；'
                                 '已保存的內容會保留，直到本人刪除。'}},
)
# Local Chat's documents (Alvin, 2026-12-09, phase 3), set in Retis MAS Manager only: the embedding model that turns
# passages into vectors (a model a server on this computer already has; nothing is downloaded), and the office
# library's folder (each folder in it a collection).
LIBRARY_SETTINGS = (
    # A menu of the embedding models the servers found have (release 0.3.5), as the default model is.
    {'id': 'embedding_model', 'type': 'choice', 'max_length': 200, 'default': '', 'pattern': MODEL_NAME,
     'options_from': {'source': 'component'},
     'options': [{'value': '', 'names': {'en': 'None', 'zh-Hant': '不使用'}}],
     'names': {'en': 'Embedding model', 'zh-Hant': '嵌入模型'},
     'descriptions': {'en': 'For documents in Local Chat: an embedding model a model server on this computer has, such '
                            'as nomic-embed-text or bge-m3. None: a document is read only when it fits whole.',
                      'zh-Hant': '供本機對話的文件使用：這台電腦上模型伺服器已有的嵌入模型，例如 nomic-embed-text 或 bge-m3。'
                                 '不使用則只在文件能整份放入時才讀取。'}},
    # Chosen in the MAS Manager's folder browser, never typed (Alvin, 2026-12-14: "browse the folder no manual input").
    {'id': 'library_folder', 'type': 'folder', 'max_length': 400, 'default': '',
     'names': {'en': 'Office library folder', 'zh-Hant': '辦公室文件庫資料夾'},
     'descriptions': {'en': 'PDF, Word and text files everyone may ask about in Local Chat; each folder in it is a '
                            'collection. Kept in Local AssetStorage. Clear: no library.',
                      'zh-Hant': '大家可在本機對話中詢問的 PDF、Word 與文字檔；其中每個資料夾是一個集合。內容保存在本機資產儲存。'
                                 '清除則不使用文件庫。'}},
)


SERVER_ID = r'[a-z][a-z0-9-]{0,39}'
# The servers Local LLM found on this computer (release 0.3.5, Alvin, 2026-12-29: "the model provider should be detected
# and only installed provider and models should be listed in settings"): a list Local LLM fills while it runs, one row
# per usual server that answers at its address, and one the owner saved a choice for that isn't found now. The owner
# switches each on or off and moves it to another address here; one at an address of its own is added below.
MODEL_SERVERS = {
    'id': 'model_servers', 'type': 'records', 'listed': True, 'max_items': len(KNOWN_SERVERS), 'title': 'server',
    'names': {'en': 'Model servers', 'zh-Hant': '模型伺服器'},
    'descriptions': {'en': 'The model servers Local LLM finds on this computer. None found: start one, such as Ollama or '
                           'LM Studio, or add its address below.',
                     'zh-Hant': '本機 LLM 在這台電腦上找到的模型伺服器。若找不到：請啟動一個，例如 Ollama 或 LM Studio，'
                                '或在下方加入它的位址。'},
    'fields': [{'id': 'server', 'type': 'text', 'max_length': 40, 'pattern': SERVER_ID,
                'names': {'en': 'Server', 'zh-Hant': '伺服器'}},
               {'id': 'on', 'type': 'boolean', 'default': True, 'names': {'en': 'Use', 'zh-Hant': '使用'}},
               {'id': 'url', 'type': 'text', 'max_length': 200, 'pattern': LOOPBACK_URL,
                'names': {'en': 'Address', 'zh-Hant': '位址'},
                'descriptions': {'en': 'Its address on this computer.', 'zh-Hant': '它在這台電腦上的位址。'}}],
}


# Cloud model vendors (release 0.3.5, Alvin, 2026-12-29: "also add other cloud providers with key, including Anthropic,
# OpenAI, Grok, AWS, and OpenRoute"), each on the owner's own key, typed on the Cloud tab and kept as a `secret` setting:
# it goes only to `host`, over HTTPS. Each speaks Chat Completions at `base` (Anthropic through its OpenAI SDK
# compatibility, Amazon Bedrock through bedrock-mantle with a Bedrock API key, in the Region chosen) and lists its models
# at `<base>/models`. `tokens`: the field an answer's length goes in; `window`: the context a model gets when its list
# doesn't say.
CLOUD_VENDORS = (
    {'id': 'anthropic', 'name': 'Anthropic', 'base': 'https://api.anthropic.com/v1', 'tokens': 'max_tokens', 'window': 200_000},
    {'id': 'openai', 'name': 'OpenAI', 'base': 'https://api.openai.com/v1', 'tokens': 'max_completion_tokens', 'window': 128_000},
    {'id': 'xai', 'name': 'xAI (Grok)', 'base': 'https://api.x.ai/v1', 'tokens': 'max_completion_tokens', 'window': 128_000},
    {'id': 'bedrock', 'name': 'Amazon Bedrock', 'base': 'https://bedrock-mantle.{region}.api.aws/v1', 'tokens': 'max_tokens',
     'window': 128_000},
    {'id': 'openrouter', 'name': 'OpenRouter', 'base': 'https://openrouter.ai/api/v1', 'tokens': 'max_tokens', 'window': 128_000},
)
REGION = r'[a-z]{2}(-[a-z]+)+-[0-9]{1,2}'
DEFAULT_REGION = 'us-east-1'


def cloud_host(vendor: Mapping[str, Any], region: str = DEFAULT_REGION) -> str:
    """The one host a vendor's key goes to."""
    return vendor['base'].format(region=region).split('/')[2]


VENDOR_ID = r'[a-z][a-z0-9-]{0,39}'
# The cloud vendors whose key is set, as Local LLM finds them while it runs: whether each answers the key, and how many
# models it lists for it. The owner switches each on or off here; a key is typed below it.
CLOUD_LIST = {
    'id': 'cloud_vendors', 'type': 'records', 'listed': True, 'max_items': len(CLOUD_VENDORS), 'title': 'vendor',
    'names': {'en': 'Cloud vendors', 'zh-Hant': '雲端廠商'},
    'descriptions': {'en': 'Choose a vendor to type your own key for it; each lists its models for that key. A question '
                           'to one of their models goes to that company, and your account with it pays.',
                     'zh-Hant': '選擇廠商後輸入您自己的金鑰；各廠商會列出該金鑰可用的模型。向這些模型提問時，問題會傳送到該公司，'
                                '費用由您在該公司的帳戶支付。'},
    'fields': [{'id': 'vendor', 'type': 'text', 'max_length': 40, 'pattern': VENDOR_ID,
                'names': {'en': 'Vendor', 'zh-Hant': '廠商'}},
               {'id': 'on', 'type': 'boolean', 'default': True, 'names': {'en': 'Use', 'zh-Hant': '使用'}}],
}


def cloud_settings() -> list:
    """The Cloud tab: the five vendors, each with its key box (write-only) in its own fields when it is chosen (Alvin,
    2026-12-29: "cloud key should input in right pane when selected"), and Amazon Bedrock's with its Region."""
    fields = [dict(CLOUD_LIST)]
    for vendor in CLOUD_VENDORS:
        host = cloud_host(vendor, '<region>')
        product = 'Amazon Bedrock API' if vendor['id'] == 'bedrock' else vendor['name'].split(' (')[0] + ' API'
        fields.append({'id': vendor['id'] + '_key', 'type': 'secret', 'max_length': 400,
                       'in_entry': {'records': CLOUD_LIST['id'], 'when': {'vendor': vendor['id']}},
                       'names': {'en': vendor['name'] + ' key', 'zh-Hant': vendor['name'] + ' 金鑰'},
                       'descriptions': {'en': f'Your own {product} key. It goes only to {host}.',
                                        'zh-Hant': f'您自己的 {product} 金鑰，只會傳送到 {host}。'}})
    fields.append({'id': 'bedrock_region', 'type': 'text', 'max_length': 30, 'pattern': REGION, 'default': DEFAULT_REGION,
                   'in_entry': {'records': CLOUD_LIST['id'], 'when': {'vendor': 'bedrock'}},
                   'names': {'en': 'Amazon Bedrock Region', 'zh-Hant': 'Amazon Bedrock 區域'},
                   'descriptions': {'en': 'The AWS Region of your Bedrock models, such as us-east-1.',
                                    'zh-Hant': '您的 Bedrock 模型所在的 AWS 區域，例如 us-east-1。'}})
    return fields


def settings() -> tuple:
    """Local LLM's settings: the model servers found (a list Local LLM fills while it runs), the servers added by
    address, the default model (a menu of the models installed), and Local Chat's. The page shows each server's state
    beside its row (the pulser's health details)."""
    fields = [dict(MODEL_SERVERS)]
    fields.append({'id': 'servers', 'type': 'list', 'max_items': 8, 'max_length': 200, 'default': [], 'pattern': LOOPBACK_URL,
                   'names': {'en': 'Other model servers', 'zh-Hant': '其他模型伺服器'},
                   'descriptions': {'en': 'OpenAI-compatible servers on this computer that are not found above, one address per '
                                          'line, such as http://127.0.0.1:9000/v1.',
                                    'zh-Hant': '上方未找到、這台電腦上的 OpenAI 相容伺服器，每行一個位址，例如 http://127.0.0.1:9000/v1。'}})
    # A menu of the models the servers found have (Local LLM lists them while it runs); a model saved that no server has
    # now stays chosen, shown as not found.
    fields.append({'id': 'model', 'type': 'choice', 'max_length': 200, 'default': '', 'pattern': MODEL_NAME,
                   'options_from': {'source': 'component'},
                   'options': [{'value': '', 'names': {'en': 'First model found', 'zh-Hant': '找到的第一個模型'}}],
                   'names': {'en': 'Default model', 'zh-Hant': '預設模型'},
                   'descriptions': {'en': 'Used when a call names no model.', 'zh-Hant': '呼叫未指定模型時使用。'}})
    # Four tabs (release 0.3.5): the servers and the default model, the cloud vendors and their keys, Local Chat's, and its
    # documents'. On a tab of its own each list takes the form's whole width, the list beside the chosen row.
    return (*({**field, 'section': SECTIONS['servers']} for field in fields),
            *({**field, 'section': SECTIONS['cloud']} for field in cloud_settings()),
            *({**field, 'section': SECTIONS['chat']} for field in CHAT_SETTINGS),
            *({**field, 'section': SECTIONS['documents']} for field in LIBRARY_SETTINGS))


SECTIONS = {'servers': {'id': 'servers', 'names': {'en': 'Model servers', 'zh-Hant': '模型伺服器'}},
            'cloud': {'id': 'cloud', 'names': {'en': 'Cloud', 'zh-Hant': '雲端'}},
            'chat': {'id': 'chat', 'names': {'en': 'Local Chat', 'zh-Hant': '本機對話'}},
            'documents': {'id': 'documents', 'names': {'en': 'Documents', 'zh-Hant': '文件'}}}
