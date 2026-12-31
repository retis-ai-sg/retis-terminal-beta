# Local LLM and Local Chat

**Local LLM** lets Retis Terminal use the AI models that run on your own computer. **Local Chat** is its chat page. Questions and answers stay on your computer and cost no points, unless you choose a cloud model on your own key (see [Cloud models on your own keys](#cloud-models-on-your-own-keys)).

## Set it up

1. Install a model server on this computer and download a model in it, for example Ollama or LM Studio. Local LLM finds Ollama, LM Studio, vLLM, llama.cpp, Jan, GPT4All and other servers that work like OpenAI's API, and its settings list only the servers that answer on this computer and the models each one has.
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
| **Acting in the Terminal**: **Ask in the Terminal** or **Off** | Ask in the Terminal |
| **Models that may act** (empty: none) | empty |
| **Memory**: whether each person may use it | Each person chooses |

The models also appear in other pages, marked as this computer's and free: the model pickers of Taiwan Semiconductor Watch's analysts, AI Phema Designer and RSS Viewer's translation.

## Cloud models on your own keys

Local LLM can also use the models of Anthropic, OpenAI, xAI, Amazon Bedrock and OpenRouter, on your own key with each.

1. In Local LLM's **Settings**, open the **Cloud** tab and choose the vendor. Each says **No key** until you set one.
2. Type your key in that vendor's fields (Amazon Bedrock also needs its **Region**) and save. Once the key answers, the vendor shows **Found · N models**, or says the key was refused or the vendor wasn't reached.
3. Its models join the model menus, after this computer's own. Local Chat marks them **cloud** and says beside the model that a question goes to that company.

- **Your key stays here.** It is kept in Local LLM's settings on this computer, never shown again, and sent only to that vendor's own host. It never goes to Retis, another agent, a paired device or a log.
- **Your vendor account pays.** Answers from a cloud model cost no points; the vendor bills your account with them.
- **A question to a cloud model leaves your computer** and goes to that company, with the conversation's recent messages, under its own terms. Questions to this computer's models still stay here.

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
- The **Office library folder** holds PDF, Word and text files everyone may ask about. Each folder in it is a collection. Choose it with **Choose…** beside the field, which opens a folder browser; a folder can't be typed. Its contents are kept in Local AssetStorage.

**Pictures**

- **Picture** adds up to 4 pictures to a question: PNG, JPEG or WebP, up to 10 MB and 40 megapixels each. You can also paste or drop a picture into the question box. A conversation keeps at most 60 pictures.
- Choose a model marked **pictures** in the model list. A model that can't read pictures says so: **{model} can't read pictures. Choose a model marked “pictures”, or ask without them.**
- Pictures waiting to be sent show as thumbnails above the question box; **×** (**Remove picture**) takes one off. A sent question shows its pictures as thumbnails; click one to enlarge it.
- Pictures stay with their question on this computer and are deleted with it. **Export** and the log note how many pictures a question had, not the pictures.

**Tools**

While it answers, a model that can use tools may search the office library, this conversation's documents and your other conversations, check the time, calculate, read your open Terminal windows, and look for news in your data sources. These tools only read. The administrator can also let a model [act in your Terminal](#let-a-model-act-in-your-terminal).

- Each call shows folded above the answer, like **Thinking**: the tool, what it was asked, and **asking**, **running**, **skipped** or **error**. Unfold it to see what the tool gave back.
- The status line says **Using tools… {n} s**, **Waiting for your OK… {n} s** or **Reading your Terminal… {n} s**.
- Whether a call asks first is set by the administrator in **Tools in answers**. When it asks, choose **Allow** or **Skip** under **Allow this call?**. A call nobody answers in 2 minutes doesn't run.
- To read your Terminal windows, keep the Local Chat page open while the answer is written. The first time, Retis Terminal asks you to allow Local LLM as an AI app, on the same card as for [other AI apps](mcp.md#3-approve-the-connection-in-retis-terminal). Data that a source keeps from AI apps comes back without its values.
- A model that offers nothing after its tools is asked once more without them, so you still get an answer.
- News comes from the sources your Retis Terminal lists: one on this computer first, then the site's. The answer links each story it used.

### Let a model act in your Terminal

A model that may act can open a page, set its parameters, use its controls and actions, choose its data source, and arrange or name windows. No model may act until the administrator chooses it: in **Admin**, choose **Models**, then the model, then **Let it act in the Terminal**.

1. Ask for what you want, such as `Open a quote page for 2330.TW and put it beside this one`. Keep the Local Chat page open while the answer is written.
2. Before each change, Retis Terminal shows a card that says what Local LLM asks to do. Choose **Allow** or refuse it there. Meanwhile Local Chat says **Waiting for your OK in the Terminal… {n} s**. A card nobody answers in 45 seconds changes nothing.

![Local Chat asked to open a page, waiting for your OK in the Terminal](../images/local-chat-acts.webp)

A model never deletes or sends anything, schedules anything, trades, or touches keys or sign-in. It also doesn't start work that may cost points, such as a backtest: start it yourself in the window. A page it opens or changes loads as if you had opened it, so a panel that costs points costs the same.

To stop it, choose **Stop letting it act** on the model, or set **Acting in the Terminal** to **Off** in **Settings**.


### Memory

Local Chat can remember what you tell it about yourself, such as what you hold, the risk you accept, the markets you follow and your goals, so you don't have to say it again. It is off until you turn it on.

1. Under a conversation, Local Chat asks once: choose **Turn memory on**, or **Not now**. You can also turn it on or off any time in the **Memory** tab.
2. Ask as usual, such as `I hold 2,000 shares of 2330 and I accept little risk. Should I add more this month?`. After the answer, the model that answered picks out what you said about yourself, when nobody is waiting for it.
3. **Remembered:** under the answer shows what it kept, such as **Holding · Holds 2,000 shares of 2330**. **Undo** removes it, and Local Chat doesn't learn it again.
4. Your next questions carry what it remembers. A model that needs more reads it with the **Memory** tool.

It learns only from your own questions: never from answers, documents, pictures, tool results or long pasted text, and never from what an AI app asks for you. Anything that looks like a password, key, or card, account or ID number is refused. It keeps a **Note** only when you say so, such as `Remember: our reports go out on Fridays`.

The **Memory** tab lists everything kept, newest first. Choose one to change its kind or text, or **Delete** it. **New memory** adds one you type. **Forget everything** deletes it all. Memory keeps up to 200 things.

![The Memory tab: the things kept, and the chosen one with its kind, text and where it came from](../images/local-chat-memory.webp)

- It stays on the computer that runs the models, for you alone: nobody else who uses Local Chat sees it, the administrator included.
- AI apps get it only if you choose **Share with AI apps**.
- The administrator can turn **Memory** off for everyone in **Settings**. What you kept stays until you delete it.

#### Import from another app

If you use Hermes, OpenClaw, Claude Code or Codex on the computer that runs Local LLM, Local Chat can bring in what they keep about you.

1. In the **Memory** tab, choose **Import from another app**. It lists the files it found by name, size and date. None is read yet.
2. Choose a file and press **Open**. Its text shows in parts.
3. Press **Keep this** on each part you want, and choose where it goes: **Memory** (up to 200 characters), **Long note** (up to 4,000) or **My instructions**.
4. Press **Keep {n} parts**.

![Import from another app: the files found, by name and app, and the chosen one with its size and date](../images/local-chat-import.webp)

- A model is told a long note's title only, and reads its text when it needs it. A model that can't use tools sees only the title. You can keep up to 40 long notes.
- A skill comes in as text to read. Local Chat never runs it.
- Claude Code's notes about a project are listed when you open that project.
- Local Chat never opens these apps' settings, keys or sign-ins, never changes their files, and won't keep a part that looks like it holds a password or key.
- It works only at that computer, for its owner: not from a paired phone, and not for AI apps. It isn't available on Windows yet. A folder you moved from its usual place isn't found.

## Admin

The **Admin** tab opens only on this computer, or for the computer owner's own Plaza account. It has **Models**, **Now** (what is answering and waiting), **People**, **Presets**, **Library**, **Log** and **Settings**.

- **People:** who has asked, with **Kind** (**This computer**, **Plaza account** or **Paired device**) and where they **Came** from. When this computer's Retis Terminal is signed in to Plaza, its questions are kept under that Plaza account. The first time the computer owner's account asks, what was kept for **This computer** (conversations, documents, pictures, My instructions and memory) becomes that account's. **Delete history** deletes that person's memory too.
- **Settings:** Local LLM's settings, **Tools in answers** included.
- **Presets:** prompts people choose for a conversation, each with a temperature (0 to 2) and an answer length. It starts with three: translation, meeting notes and Taiwan official documents. Change or delete them here.
- **Log:** off by default. **Turn the log on** to keep who asked, when, which model, the question and the answer on this computer, for 365 days by default (30 days to 5 years). **Export** shows it as CSV text to copy into a file. While the log is on, Local Chat tells everyone: **The administrator keeps a log of questions and answers on this computer.**

## Use it from a phone

Pair your phone with this computer in Retis MAS Manager and share Local LLM with paired devices. See [Use your components from a phone or tablet](local-components.md#use-your-components-from-a-phone-or-tablet). Questions from the phone go to the models on this computer.
