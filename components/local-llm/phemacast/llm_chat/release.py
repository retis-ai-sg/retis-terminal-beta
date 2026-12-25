"""The Local Chat view (本機對話): its immutable release, its Phema, and how Local LLM serves them.

The view has two pages in one release. The chat page (view/chat.js) lists the person's own conversations beside the one
chosen, with a model picker grouped by server, and a message box; its answer comes in piece by piece (it reads
`llm_chat_read` every 0.4 s). The admin page (view/admin.js) shows its tab only when its operations answer, which Retis
MAS Manager allows for this computer, Admin devices and the computer owner's own account. Both talk to Local LLM
through one reference, `local-chat` (contracts.py). Their lists are phemacast's list-detail kit, put before the view's
own script.

The chat page draws its own input fields (AGENTS.md "AI apps can reach data entry", the Local Chat exception, widened by
Alvin on 2026-12-09, "Allow them"): the message box, a conversation's name, an edited question, its system prompt and
the person's own instructions. An AI app reaches each through the actions below, which run the steps a click takes:
`ask`, `rename_conversation`, `edit_question`, `set_system_prompt` and `set_instructions`. Deleting a message, removing a
document and deleting a conversation are never declared. Phase 4 (Alvin, 2026-12-09, "attach_image (Recommended)"): a
picture for the next question is reached through `attach_image`; removing a picture and the OK a tool call may wait for
are never declared. Release 0.3 #5 (Alvin, 2026-12-22, "Approve the note"): the Memory page (view/memory.js) draws a
fact's kind and text, reached through `add_memory`; `find_memory` and `open_memory` read it only while the person shares
their memory with AI apps. Deleting a fact, Undo, Forget everything and the two switches are never declared, and a
question an AI app asks teaches memory nothing. The import page (view/import.js, release 0.3 #10) draws no field and
declares no action: no AI app lists, opens or keeps other apps' files. The admin page's only fields are a preset's name, prompt,
temperature and answer length, and it declares no AI actions:
# ai-actions: none, the admin page's choices (which models, presets, stopping answers, deleting a person's history, the library, the log and its export, the settings) are the computer owner's own

Local LLM (scripts/run_local_llm.py) ships the release and the Phema as a local resource (`/local/v2/views/`,
`/local/v2/phemas/local-chat`), the way Local RSS ships its RSS Viewer. The release is plain script, built without
esbuild, so it can be captured on a user's computer.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from phemacast.agent_view import list_detail
from phemacast.agent_view import list_detail_script
from phemacast.agent_view.contracts import CAPABILITY
from phemacast.agent_view.release import ViewRelease
from phemacast.core.composition_permissions import KEY as PERMISSIONS
from phemacast.core import phema_picture
from phemacast.core.layout import GRAMMAR, from_layout
from prompits.core.capabilities import digest

from .contracts import ENVELOPE, PHEMA_ID, PULSE, REFERENCE, VIEW_ID

PACKAGE = Path(__file__).resolve().parent
LOCAL_PREFIX = '/local/v2/views/'
RENDERER = {'id': CAPABILITY['id'], 'version': CAPABILITY['version']}
# A Terminal keeps its own copy of a Phema a component ships and takes a new one only when this goes up. 2: phases 1 to
# 3 added operations to the envelope the Phema's reference carries. 3: phase 4's pictures and tools, and the envelope's
# `supplied_data`.
PHEMA_REVISION = 3
TITLE = 'Local Chat'
DESCRIPTION = ("Chat with the models on this computer: each person's own conversations, kept on this computer, and the "
               "administrators' page.")
MESSAGES = {TITLE: {'zh-Hant': '本機對話'},
            DESCRIPTION: {'zh-Hant': '與這台電腦上的模型對話：每個人自己的對話都保存在這台電腦上，另有管理頁。'}}
PARAMETERS: dict = {}
# The longest one call waits: a question's start, a page of conversations, the admin page's export.
CALL_SECONDS = 120
SCRIPTS = ('markdown.js', 'admin.js', 'import.js', 'memory.js', 'chat.js')


def _action(identity, title, description, effect, properties, required=()):
    return {'id': identity, 'title': title, 'description': description, 'effect': effect,
            'inputSchema': {'type': 'object', 'additionalProperties': False, 'properties': deepcopy(properties),
                            **({'required': list(required)} if required else {})},
            'outputSchema': {'type': 'object'}, 'maxPoints': 0, 'confirm': 'auto', 'sourceModes': ['parameters']}


# A file an AI app attaches (attach_file): as the Terminal's file pick sends one, in parts of FILE_PART bytes
# (phemacast/agent_view/confined/text_file.mjs, Local LLM's PART_BYTES), up to the 10 MB Local LLM takes.
FILE_BYTES, FILE_PART = 10 * 1024 * 1024, 180_000
MODEL = {'type': 'string', 'minLength': 1, 'maxLength': 200,
         'description': 'A model, by its name as the model picker shows it.'}
QUESTION = {'type': 'string', 'minLength': 1, 'maxLength': 20000, 'description': 'The question.'}
# What an AI app may ask the chat page to do (manifest extension phemacast:ai-actions). The page's own code runs each
# with the steps a click takes, so Local LLM answers as it does for the person: one answer at a time per model server,
# in the person's own history. Nothing here costs points: the models are on this computer. Never declared: deleting a
# conversation or a message, removing a document, and everything on the admin page.
AI_ACTIONS = (
    _action('ask', 'Ask a model on this computer',
            'Asks the chosen model, or the one named, in the open conversation (or a new one), as typing the question '
            'and pressing Send does, and answers when the answer is written: its text (up to 20000 characters), the '
            'model and its state (done, stopped or error, with why).', 'run',
            {'message': {'type': 'string', 'minLength': 1, 'maxLength': 20000, 'description': 'The question.'},
             'model': MODEL, 'new_conversation': {'type': 'boolean', 'description': 'Ask in a new conversation.'}},
            ['message']),
    # Alvin, 2026-12-09 ("mcp should be provided before release"): Stop and attaching a file the person picked were
    # out of an AI app's reach (MCP gap 7).
    _action('stop_answer', 'Stop the answer',
            "Stops the open conversation's answer while it is being written, as Stop does: what is written so far "
            'stays. Answers whether one was stopped.', 'edit', {}),
    _action('new_conversation', 'Start a new conversation',
            'Opens a new, empty conversation, as New conversation does. It is kept once its first question is asked.',
            'view', {}),
    _action('choose_model', 'Choose a model',
            'Chooses the model the next question goes to, as the model picker does. Answers the model, its server and '
            'the computer.', 'view', {'model': MODEL}, ['model']),
    # Phase 1 (2026-12-09): versions, names, pins and export. Deleting a message is never declared.
    _action('answer_again', 'Answer again',
            "Asks the open conversation's last question again, as Answer again does: the new answer is another version "
            'beside the earlier ones, and comes back when it is written.', 'run', {}),
    _action('edit_question', 'Edit a question and send it',
            "Changes one of the open conversation's questions and sends it, as Edit then Save and send do: the conversation "
            'goes on from the new version, and the answer comes back when it is written.', 'run',
            {'text': QUESTION, 'question': {'type': 'integer', 'minimum': 1, 'maximum': 1000,
                                            'description': 'Which question, counted from the first (1); the last when left out.'}},
            ['text']),
    _action('choose_version', 'Show another version',
            "Shows another version of one of the open conversation's messages, as ‹ and › do.", 'view',
            {'message': {'type': 'integer', 'minimum': 1, 'maximum': 2000,
                         'description': 'The message, counted from the first shown (1).'},
             'version': {'type': 'integer', 'minimum': 1, 'maximum': 200, 'description': 'The version, from 1.'}},
            ['message', 'version']),
    _action('rename_conversation', 'Rename the conversation', 'Gives the open conversation a new name, as Rename does.',
            'edit', {'title': {'type': 'string', 'minLength': 1, 'maxLength': 80, 'description': 'The new name.'}},
            ['title']),
    _action('pin_conversation', 'Pin the conversation',
            'Pins the open conversation at the top of the list, or unpins it, as Pin and Unpin do.', 'edit',
            {'pinned': {'type': 'boolean', 'description': 'False unpins it.'}}),
    _action('export_conversation', 'Export the conversation',
            'The open conversation as Markdown, as Export shows it: its file name, and its text (up to 200000 '
            'characters).', 'read', {}),
    # Phase 2: a conversation's system prompt and preset, and the person's own instructions.
    _action('set_system_prompt', 'Set the system prompt',
            "Sets the open conversation's own system prompt (or the new one's), as Settings does. Empty: none.", 'edit',
            {'text': {'type': 'string', 'maxLength': 4000, 'description': 'The system prompt.'}}, ['text']),
    _action('choose_preset', 'Choose a preset',
            "Chooses one of the administrator's presets for the open conversation (or the new one), as Settings does. "
            'Empty: none.', 'edit',
            {'preset': {'type': 'string', 'maxLength': 40, 'description': "The preset's name."}}, ['preset']),
    _action('set_instructions', 'Set my instructions',
            "Sets the person's own instructions for all their conversations, as My instructions does. Empty: none. "
            'What Local Chat remembers about the person is on the Memory page.', 'edit',
            {'text': {'type': 'string', 'maxLength': 2000, 'description': 'The instructions.'}}, ['text']),
    # Phase 3: documents and the office library. Removing a document is never declared.
    _action('use_library', 'Ask against library collections',
            "Chooses the office library's collections the open conversation (or the new one) asks against, as Settings "
            'does. Empty: none.', 'edit',
            {'collections': {'type': 'array', 'maxItems': 8, 'description': 'Collection names, as Settings lists them.',
                             'items': {'type': 'string', 'minLength': 1, 'maxLength': 200}}}, ['collections']),
    _action('attach_text', 'Attach text as a document',
            'Keeps text as a Markdown or text document of the open conversation (or a new one), as attaching a file '
            'does: the model reads it whole when it fits, else the passages nearest each question, and cites it.',
            'edit', {'name': {'type': 'string', 'minLength': 1, 'maxLength': 120,
                              'description': 'Its name; .md is added unless it ends .md, .txt or .csv.'},
                     'text': {'type': 'string', 'minLength': 1, 'maxLength': 80000, 'description': 'The text.'}},
            ['name', 'text']),
    _action('attach_file', 'Attach a file',
            'Attaches a PDF, Word (.docx), text, Markdown or CSV file of up to 10 MB to the open conversation (or a new '
            'one), as choosing a file does: the model reads it whole when it fits, else the passages nearest each '
            'question, and cites it. Send it one part a call, in order, each part the next 180000 bytes as base64: the '
            'first with the name and size, each later one with the upload the answer before it gave. Until the last, '
            'the answer names the next part; the last answers the document.', 'edit',
            {'name': {'type': 'string', 'minLength': 1, 'maxLength': 200,
                      'description': "The first part's: the file's name, ending .pdf, .docx, .md, .txt or .csv."},
             'size': {'type': 'integer', 'minimum': 1, 'maximum': FILE_BYTES,
                      'description': "The first part's: the whole file's size in bytes."},
             'part': {'type': 'integer', 'minimum': 0, 'maximum': -(-FILE_BYTES // FILE_PART) - 1,
                      'description': 'Which part, from 0: the bytes from part × 180000, up to 180000 of them.'},
             'data': {'type': 'string', 'minLength': 4, 'maxLength': FILE_PART * 4 // 3, 'pattern': '^[A-Za-z0-9+/]*={0,2}$',
                      'description': "The part's bytes, base64."},
             'upload': {'type': 'string', 'minLength': 1, 'maxLength': 64,
                        'description': "Every later part's: the upload the answer to the part before it named."}},
            ['part', 'data']),
    # Phase 4: a picture for the next question. Removing one, and a tool call's OK, are never declared.
    _action('attach_image', 'Attach a picture',
            'Adds a picture to the next question in the open conversation (or a new one), as Picture does: PNG, JPEG or '
            'WebP, base64, at most 1024 pixels on its longest side; up to four a question. `ask` then sends them with '
            'the question, to a model that reads pictures.', 'edit',
            {'data': {'type': 'string', 'minLength': 16, 'maxLength': 280000,
                      'description': "The picture's bytes, base64 (PNG, JPEG or WebP)."}}, ['data']),
    *list_detail.ai_actions('conversations', 'conversations', sorts=('title', 'updated')),
    # Release 0.3 #5: the Memory page. Its list answers only while the person shares their memory with AI apps; deleting,
    # Undo, Forget everything and the switches are never declared.
    _action('add_memory', 'Add to memory',
            'Adds something the person wants Local Chat to remember about them, as New memory then Save do on the Memory '
            'page: one of the kinds the page lists (note for anything else), in up to 200 characters. Never a password, key, '
            'or card, account or ID number.', 'edit',
            {'kind': {'type': 'string', 'minLength': 1, 'maxLength': 40,
                      'description': 'A kind as the Memory page names it, such as note.'},
             'text': {'type': 'string', 'minLength': 1, 'maxLength': 200, 'description': 'What to remember.'}},
            ['kind', 'text']),
    *list_detail.ai_actions('memory', 'memories', sorts=('text', 'updated')),
)
# Each AI action's title in the Terminal's other languages, worded as the page's own buttons (view/chat.js: 對話,
# 新對話, 選擇模型), so the Allow card and the "changed" note read in the person's language.
AI_TITLES = {
    'Ask a model on this computer': {'zh-Hant': '詢問這台電腦上的模型', 'zh-Hans': '询问这台电脑上的模型',
                                     'ja': 'このコンピュータのモデルに質問', 'es': 'Preguntar a un modelo de este equipo',
                                     'fr': 'Interroger un modèle de cet ordinateur'},
    'Start a new conversation': {'zh-Hant': '開始新對話', 'zh-Hans': '开始新对话', 'ja': '新しい会話を始める',
                                 'es': 'Empezar una conversación nueva', 'fr': 'Commencer une nouvelle conversation'},
    'Choose a model': {'zh-Hant': '選擇模型', 'zh-Hans': '选择模型', 'ja': 'モデルを選ぶ',
                       'es': 'Elegir un modelo', 'fr': 'Choisir un modèle'},
    'Answer again': {'zh-Hant': '重新回答', 'zh-Hans': '重新回答', 'ja': 'もう一度回答', 'es': 'Responder de nuevo',
                     'fr': 'Répondre à nouveau'},
    'Edit a question and send it': {'zh-Hant': '編輯問題並送出', 'zh-Hans': '编辑问题并发送', 'ja': '質問を編集して送信',
                                    'es': 'Editar una pregunta y enviarla', 'fr': 'Modifier une question et l’envoyer'},
    'Show another version': {'zh-Hant': '顯示另一個版本', 'zh-Hans': '显示另一个版本', 'ja': '別のバージョンを表示',
                             'es': 'Mostrar otra versión', 'fr': 'Afficher une autre version'},
    'Rename the conversation': {'zh-Hant': '重新命名對話', 'zh-Hans': '重命名对话', 'ja': '会話の名前を変更',
                                'es': 'Renombrar la conversación', 'fr': 'Renommer la conversation'},
    'Pin the conversation': {'zh-Hant': '釘選對話', 'zh-Hans': '置顶对话', 'ja': '会話をピン留め',
                             'es': 'Fijar la conversación', 'fr': 'Épingler la conversation'},
    'Export the conversation': {'zh-Hant': '匯出對話', 'zh-Hans': '导出对话', 'ja': '会話を書き出す',
                                'es': 'Exportar la conversación', 'fr': 'Exporter la conversation'},
    'Set the system prompt': {'zh-Hant': '設定系統提示', 'zh-Hans': '设置系统提示', 'ja': 'システムプロンプトを設定',
                              'es': 'Definir el mensaje del sistema', 'fr': 'Définir l’invite système'},
    'Choose a preset': {'zh-Hant': '選擇預設提示', 'zh-Hans': '选择预设提示', 'ja': 'プリセットを選ぶ',
                        'es': 'Elegir un preajuste', 'fr': 'Choisir un préréglage'},
    'Set my instructions': {'zh-Hant': '設定我的指示', 'zh-Hans': '设置我的指示', 'ja': '自分の指示を設定',
                            'es': 'Definir mis instrucciones', 'fr': 'Définir mes instructions'},
    'Ask against library collections': {'zh-Hant': '選擇詢問的文件庫集合', 'zh-Hans': '选择询问的文件库集合',
                                        'ja': 'ライブラリのコレクションを選ぶ', 'es': 'Elegir colecciones de la biblioteca',
                                        'fr': 'Choisir des collections de la bibliothèque'},
    'Stop the answer': {'zh-Hant': '停止回答', 'zh-Hans': '停止回答', 'ja': '回答を停止', 'es': 'Detener la respuesta',
                        'fr': 'Arrêter la réponse'},
    'Attach a file': {'zh-Hant': '附加檔案', 'zh-Hans': '附加文件', 'ja': 'ファイルを添付', 'es': 'Adjuntar un archivo',
                      'fr': 'Joindre un fichier'},
    'Attach text as a document': {'zh-Hant': '將文字附加為文件', 'zh-Hans': '将文字附加为文件', 'ja': 'テキストを文書として添付',
                                  'es': 'Adjuntar texto como documento', 'fr': 'Joindre du texte comme document'},
    'Attach a picture': {'zh-Hant': '附加圖片', 'zh-Hans': '附加图片', 'ja': '画像を添付', 'es': 'Adjuntar una imagen',
                         'fr': 'Joindre une image'},
    # The list-detail kit's find and open actions (list_detail.ai_actions), titled from the list's name.
    'Find conversations': {'zh-Hant': '尋找對話', 'zh-Hans': '查找对话', 'ja': '会話を探す',
                           'es': 'Buscar conversaciones', 'fr': 'Rechercher des conversations'},
    'Open one of the conversations': {'zh-Hant': '開啟一個對話', 'zh-Hans': '打开一个对话', 'ja': '会話を1つ開く',
                                      'es': 'Abrir una de las conversaciones', 'fr': 'Ouvrir l’une des conversations'},
    'Add to memory': {'zh-Hant': '加入記憶', 'zh-Hans': '加入记忆', 'ja': 'メモリーに追加', 'es': 'Añadir a la memoria',
                      'fr': 'Ajouter à la mémoire'},
    'Find memories': {'zh-Hant': '尋找記憶', 'zh-Hans': '查找记忆', 'ja': 'メモリーを探す', 'es': 'Buscar recuerdos',
                      'fr': 'Rechercher des souvenirs'},
    'Open one of the memories': {'zh-Hant': '開啟一項記憶', 'zh-Hans': '打开一项记忆', 'ja': 'メモリーを1つ開く',
                                 'es': 'Abrir uno de los recuerdos', 'fr': 'Ouvrir l’un des souvenirs'},
}


class PlainRelease(ViewRelease):
    """A release of plain script: the kit, then the answers' Markdown, the admin page, the Memory page and the chat page, as they are, so
    no build tools are needed where it is captured."""

    def build(self, dependencies, directory):
        files = [Path(self.sources) / name for name in SCRIPTS]
        text = '\n'.join([list_detail_script.plain_script(), *(path.read_text(encoding='utf-8') for path in files)])
        return text.encode('utf-8'), [list_detail.SCRIPT, *files]


def release(prefix: str = LOCAL_PREFIX) -> PlainRelease:
    return PlainRelease(view_id=VIEW_ID, sources=PACKAGE / 'view', entry='chat.js',
                        styles=(str(list_detail.STYLE), str(PACKAGE / 'view/local-chat.css')), prefix=prefix,
                        html='<main id="local-chat"></main>', owner='Local LLM',
                        bindings=({'id': REFERENCE, 'schemaDigest': digest(ENVELOPE)},),
                        implementation=(str(PACKAGE / 'release.py'), str(PACKAGE / 'contracts.py')),
                        ai_actions=AI_ACTIONS, ai_titles=AI_TITLES)


def phema(publisher: str, view: Optional[PlainRelease] = None, owner: str = '') -> Dict[str, Any]:
    """The Local Chat Phema: the view, as tall as its window."""
    view = view or release()
    references = [{'id': REFERENCE, 'kind': 'pulse', 'target': {'agentId': publisher, 'pulse': PULSE}, 'inputs': {},
                   'interaction': {'inputSchema': deepcopy(ENVELOPE)}, 'refresh': {'trigger': 'manual'},
                   'maxAgeSeconds': 0, 'timeoutSeconds': CALL_SECONDS, 'onFailure': 'retain'}]
    document = {'id': PHEMA_ID, 'name': TITLE, 'description': DESCRIPTION,
                'extensions': {'phemacast:ui': {'version': 1, 'defaultLocale': 'en', 'messages': deepcopy(MESSAGES)}},
                'design': {'schemaVersion': GRAMMAR, 'id': PHEMA_ID, 'title': TITLE, 'params': deepcopy(PARAMETERS),
                           'dataRequirements': [],
                           # The rows stretch with the window (snapToGrid), so the view reaches its bottom edge.
                           'layout': {'id': 'local-chat-layout', 'type': 'grid', 'columns': 12, 'snapToGrid': True, 'children': [
                               {'id': 'local-chat', 'title': TITLE, 'renderer': deepcopy(RENDERER),
                                'position': {'column': 1, 'row': 1, 'columnSpan': 12, 'rowSpan': 1},
                                'media': view.reference(publisher)}]}}}
    permissions = {'version': '1', 'references': [{'id': REFERENCE, 'effect': 'action', 'classification': 'private',
                                                   'maxPoints': 0}],
                   'dataFlows': [], 'mediaOrigins': [], 'localOrigins': [], 'requirements': [], 'privateFields': [],
                   'plugins': [], 'childAuthority': {}}
    return from_layout(document, owner=owner, references=references, capabilities=[{'id': PERMISSIONS, 'version': '1.0.0'}],
                       extensions={'phemacast:source_mode': 'parameters', PERMISSIONS: permissions})


def local_publication(pulser: Any, config: Dict[str, Any], folder: Path) -> Tuple[Dict[str, Path], Dict[str, Any]]:
    """For Local LLM: capture the release in `folder` (outside the checkout), list it on the card, and give the views
    and Phemas install_pulser_local serves. The publisher is the local resource's own id."""
    from phemacast.network.service import endpoint
    publisher = 'local-' + config['resourceId']
    view = release(LOCAL_PREFIX)
    directory, manifest = view.capture(publisher, endpoint(config)['url'].rstrip('/'), Path(folder), dependencies=None)
    view.advertise(pulser.agent_card, manifest)
    return ({manifest['release']: directory},
            {PHEMA_ID: {'name': TITLE, 'revision': PHEMA_REVISION, 'phema': phema(publisher, view),
                        # The picture of what it shows, which the Terminal's Phema chooser draws before it is opened.
                        'picture': phema_picture.beside(__file__, PHEMA_ID)}})
