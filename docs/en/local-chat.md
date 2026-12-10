# Local LLM and Local Chat

**Local LLM** lets Retis Terminal use the AI models that run on your own computer. **Local Chat** is its chat page. Questions and answers stay on your computer, never go to a cloud model, and cost no points.

## Set it up

1. Install a model server on this computer and download a model in it, for example Ollama or LM Studio. Local LLM finds Ollama, LM Studio, vLLM, llama.cpp, Jan, GPT4All and other servers that work like OpenAI's API.
2. In [Retis MAS Manager](local-components.md#retis-mas-manager), **Install** **Local LLM**. Until a model server is running, its row says **Needs its server**.
3. Open **Settings** (the gear) on its row to change how it works:

| Setting | Default |
| --- | --- |
| Each server it found: use it or not, and its address | — |
| **Models people may use** (empty: every model found) | empty |
| **Keep conversations (days)** | 90 |
| **Answers at a time per server** (others wait in line) | 1 |
| **Longest answer (seconds)** | 300 |
| **Longest wait in line (seconds)** | 600 |
| **Recent messages sent with a question (characters)** | 24,000 |
| **Log questions and answers** | off |
| **Keep the log (days)** | 365 |
| **Embedding model**, for documents | not set |
| **Office library folder** | not set |
| **Tools in answers**: **On**, **Ask before each call**, **Ask once a conversation** or **Off** | On |

The models also appear in other pages, marked as this computer's and free: the model pickers of Taiwan Semiconductor Watch's analysts, AI Phema Designer and RSS Viewer's translation.

## Local Chat

Open **Local Chat** from **New Data Browser** (search `Local Chat`, marked **Local**). It has two tabs: **Chat** and **Admin**.

**Ask a question**

1. Choose a model under **Choose a model**. Models are grouped by computer and server.
2. Type your question and choose **Send** (or press Ctrl+Enter / ⌘+Enter). A question can be up to 20,000 characters.
3. While you wait, the line counts the seconds: **Waiting · {n} ahead**, **Thinking…**, **Writing…** or **Reading the documents…**. **Stop** ends it. Each person has one answer running and one waiting at a time.
4. A model that shows its reasoning has a **Thinking** section above the answer, kept apart from the answer itself. The bottom line shows the tokens used and **Context {n} of {m} tokens**.

**Work with messages**

- An answer has **Copy** and **Answer again**. A question has **Edit**, then **Save and send**. **Delete** removes a message after asking. A message answered more than once shows **‹ 1/2 ›** to switch between versions.
- **New conversation** starts another. The list has **Search conversations**, with **Pinned** ones on top.
- A conversation's header has **Rename**, **Pin** or **Unpin**, **Settings** and **Export** (Markdown you can copy).
- In a conversation's **Settings**: a **Preset**, a **System prompt** (up to 4,000 characters) and the library collections it asks (up to 8).
- **My instructions** (top bar) are your own instructions for every conversation, up to 2,000 characters.
- Conversations are kept on this computer for the days set in Local LLM's settings (90 by default).

**Documents**

- **Attach** a PDF, Word (.docx), text, Markdown or CSV file of up to 10 MB, up to 20 in a conversation.
- With an **Embedding model** set, Local Chat finds the parts of the documents that answer the question, and the answer names them, such as **Sources: [1] report.pdf p. 3**. Without one, a document can only be read whole (**Read whole only**).
- The **Office library folder** holds PDF, Word and text files everyone may ask about. Each folder in it is a collection. Its contents are kept in Local AssetStorage.

**Pictures**

- **Picture** adds up to 4 pictures to a question: PNG, JPEG or WebP, up to 10 MB and 40 megapixels each. You can also paste or drop a picture into the question box. A conversation keeps at most 60 pictures.
- Choose a model marked **pictures** in the model list. A model that can't read pictures says so: **{model} can't read pictures. Choose a model marked “pictures”, or ask without them.**
- Pictures waiting to be sent show as thumbnails above the question box; **×** (**Remove picture**) takes one off. A sent question shows its pictures as thumbnails; click one to enlarge it.
- Pictures stay with their question on this computer and are deleted with it. **Export** and the log note how many pictures a question had, not the pictures.

**Tools**

While it answers, a model that can use tools may search the office library, this conversation's documents and your other conversations, check the time, calculate, and read your open Terminal windows. Every tool only reads. There is no web search.

- Each call shows folded above the answer, like **Thinking**: the tool, what it was asked, and **asking**, **running**, **skipped** or **error**. Unfold it to see what the tool gave back.
- The status line says **Using tools… {n} s**, **Waiting for your OK… {n} s** or **Reading your Terminal… {n} s**.
- Whether a call asks first is set by the administrator in **Tools in answers**. When it asks, choose **Allow** or **Skip** under **Allow this call?**. A call nobody answers in 2 minutes doesn't run.
- To read your Terminal windows, keep the Local Chat page open while the answer is written. The first time, Retis Terminal asks you to allow Local LLM as an AI app, on the same card as for [other AI apps](mcp.md#3-approve-the-connection-in-retis-terminal). Data that a source keeps from AI apps comes back without its values.
- A model that offers nothing after its tools is asked once more without them, so you still get an answer.

## Admin

The **Admin** tab opens only on this computer, or for the computer owner's own Plaza account. It has **Model**, **Now** (what is answering and waiting), **People**, **Presets**, **Library**, **Log** and **Settings**.

- **People:** who has asked, with **Kind** (**This computer**, **Plaza account** or **Paired device**) and where they **Came** from. When this computer's Retis Terminal is signed in to Plaza, its questions are kept under that Plaza account. The first time the computer owner's account asks, what was kept for **This computer** (conversations, documents, pictures and My instructions) becomes that account's.
- **Settings:** Local LLM's settings, **Tools in answers** included.

- **Presets:** prompts people choose for a conversation, each with a temperature (0 to 2) and an answer length. It starts with three: translation, meeting notes and Taiwan official documents. Change or delete them here.
- **Log:** off by default. **Turn the log on** to keep who asked, when, which model, the question and the answer on this computer, for 365 days by default (30 days to 5 years). **Export** shows it as CSV text to copy into a file. While the log is on, Local Chat tells everyone: **The administrator keeps a log of questions and answers on this computer.**

## Use it from a phone

Pair your phone with this computer in Retis MAS Manager and share Local LLM with paired devices. See [Use your components from a phone or tablet](local-components.md#use-your-components-from-a-phone-or-tablet). Questions from the phone go to the models on this computer.
