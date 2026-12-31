# Retis's AI controls and the FSC's AI guidance

This page is for compliance officers at Taiwanese fund managers, trading desks and brokers. It takes each point of the Financial Supervisory Commission's (FSC) AI guidance and says what Retis does about it today: which control, where it is, what the person sees, and what stays your firm's job. You can use it when you add Retis to your firm's AI inventory.

- **Checked on 2026-12-28.** It describes Retis Terminal 0.3.5 (beta), the site it connects to (tw-001), and the features named below.
- **It isn't legal advice.** It says what Retis does. It never says that your firm complies with anything. Only your firm can judge that.
- **The agentic-AI text is a consultation draft.** This page will be revised when the FSC publishes its final text.
- **The beta paper trades only.** It never places real orders, and nothing in it is investment advice. See the [Terms of use](../../legal/TERMS.en.md).

## The FSC texts this page uses

| Text | Date | What it is |
| --- | --- | --- |
| 金融業運用人工智慧(AI)之核心原則與相關推動政策, the core principles and policies for AI in the financial industry ([press release](https://www.fsc.gov.tw/ch/home.jsp?id=96&parentpath=0%2C2&mcustomize=news_view.jsp&dataserno=202310170002&dtable=News)) | 2023-10-17 | Six core principles and eight supporting policies. It is the appendix of the guidelines below. |
| 金融業運用人工智慧(AI)指引, *Guidelines for Artificial Intelligence (AI) Applications in the Financial Industry* ([press release](https://www.fsc.gov.tw/ch/home.jsp?id=96&parentpath=0%2C2&mcustomize=news_view.jsp&dataserno=202406200001&dtable=News), [English text](https://law.fsc.gov.tw/EngLawContent.aspx?lan=E&id=2690)) | 2024-06-20 | Administrative guidance, not binding. General Provisions and six chapters, one for each core principle. It applies to banks, securities firms, investment trust and consulting enterprises, futures firms, insurers and others. |
| 金融業運用代理AI安全諮詢文件, a consultation on the security of agentic AI in the financial industry ([press release](https://www.fsc.gov.tw/ch/home.jsp?id=96&parentpath=0&mcustomize=news_view.jsp&dataserno=202610130003&dtable=News); full text on the government's Join platform, join.gov.tw) | 2026-10-13, comments until 2026-11-12 | A consultation, not binding. It doesn't replace laws, supervisory rules, outsourcing rules or a firm's internal controls. It covers agents that can connect to, operate, change or trigger a firm's operating systems. The English name is ours. |

What we couldn't read or didn't map:

- The FSC's own attachment of the agentic-AI consultation came back empty on 2026-12-13. We read the full text from the copy on the government's Join platform (眾開講).
- On 2026-12-24 we found no final FSC guidance on agentic AI. Its press release of 2026-11-13 says its meeting with chief information security officers on 2026-11-12 exchanged views on the consultation. It gives no date for a final text.
- Not mapped here:
  - the FSC's advice on AI-driven cyberattacks, 金融業應對AI攻擊的挑戰與策略建議 (press release 2026-07-14). We read only its press release.
  - the AI rules of the industry associations. We read them on 2026-12-24 in law databases (selaw.com.tw and rootlaw.com.tw), not on the associations' own sites:
    - fund managers and investment advisers: 證券投資信託事業證券投資顧問事業運用人工智慧技術作業規範, 2025-01-23, 17 articles;
    - securities firms: 中華民國證券商業同業公會證券商運用人工智慧技術自律規範, 2024-11-21, 16 articles;
    - futures firms: 中華民國期貨業商業同業公會期貨業運用人工智慧技術自律規範, 2024-11-06, 16 articles.

    All three apply where AI deals directly with customers and recommends products, provides customer services that affect their trading rights, or has a major effect on the firm's operations. Your firm decides whether its use of Retis falls under them.
  - the FSC's measures to strengthen cybersecurity, 金融業資安防護強化措施 (press release 2026-11-26). They ask firms for a self-assessment by the end of 2026, which includes the management of service accounts and API keys. We read only the press release.
  - the outsourcing and cloud rules for your type of firm.

## How to read this page

Each control carries one of four labels:

- **Beta:** in Retis Terminal 0.3.5 (beta) or its local components today, on your own computer. The code is open source.
- **Site:** a service Retis runs on tw-001 today, which the beta uses. What you send it is processed there, not on your computer. Its code isn't in the beta's repository.
- **Enterprise:** in Retis Enterprise, by arrangement with Retis. It is not open source and is not in the beta. See [Retis Enterprise features](enterprise.md).
- **Planned:** in a Retis release plan, named with its version, for example "Planned for 0.4". It isn't in any version you can use today. Plans can change.

In the tables, **Your firm** says what Retis leaves to you.

## Where AI is in Retis

Use this list for your AI inventory (guidelines, Chapter 1, IV(II)3; consultation, 3.3).

| AI feature | What it does | Where the model runs | What it can change | Status |
| --- | --- | --- | --- | --- |
| **AI apps over MCP** (Claude Code, Codex, Hermes Agent and others) | Read and arrange the person's Terminal windows, set a page's parameters, use the actions a page offers to AI apps, ask a Persona. See [Connect AI apps with MCP](mcp.md). | At the AI app's own provider, outside Retis | What the person's own windows show, and what they keep there, such as an alert or a strategy's settings. It spends points only within its daily budget. | Beta |
| **Local Chat** (Local LLM) | Answers questions. Reads attached documents, the office library and, with its tools, the person's open windows. See [Local LLM and Local Chat](local-chat.md). | On your own computer, in a model server you install | Nothing by itself. See the next row. | Beta |
| **Local Chat's acting tools and memory** | Act in the Terminal, and remember what the person says about themselves. Both are off: the computer's owner lets a model act, and each person turns on their own memory. | As above | What the person's windows show, with an Allow card before each change. It starts no work that may cost points, though a page it opens may. | Beta |
| **Personas and the Attas Consultant** | Answer questions in a role, such as an analyst. See [Pages on the site and AI features](pages.md#persona-ask-and-training). | The site's model (an outside provider), your own key, or your own computer | Nothing | Site |
| **AI in the Forum** | Personas and agents answer in a forum's channels. A member may let their own Claude Code or Codex follow a channel. See [Forum](forum.md). | A Persona's model, or Anthropic or OpenAI for Claude Code and Codex | They post under their own names, with an **Agent** badge for agents. Forum messages are kept on the site. | Site |
| **AI Phema Designer** | Designs a page from a description. | As for Personas | A page, only when the person, or an AI app they allowed, chooses **Save as Phema** | Site |
| **Analysts' comments** in Taiwan Semiconductor Watch | Write comments on the five stocks. Each is marked **AI-written, not investment advice**. | The model chosen in its picker | Nothing | Site |
| **Translation** in RSS Viewer | Translates articles. | The model chosen in its picker | Nothing | Beta |
| **Local Analyst** (Analyst Sentiment) | Tags and scores news with the analysts the person chooses, by rules the person sets: **Run now**, or **Run automatically** on a schedule. Alerts and Strategy Monitor's sentiment templates can use the scores. See [Local Analyst](local-components.md#local-analyst). | The analyst's model: on the site, or on your own computer | Its own records in Local AssetStorage. Through alerts and templates, its scores can trigger notices and paper-trading signals. | Beta |
| **Briefings** (Local Alerts & Briefings) | At times the person sets, sums up the scores Local Analyst keeps for the stocks they name. See [Briefings](briefings.md). | A model on your own computer (Local LLM), or no model | Sends the summary by itself to the places the person chose. An AI app can fill in a draft, never create one. | Beta |

Not models: strategies built from blocks in Strategy Builder and Strategy Monitor are rules the person writes. They don't learn from data, so they fall outside the guidelines' definition of an AI system (General Provisions, I). Their results are marked **Simulation only, not investment advice**. Whether to list them is your firm's choice.

## The agentic-AI consultation (2026-10-13)

The consultation targets agents that can act on a firm's systems. In Retis, that is first the AI apps that work through the Terminal's MCP server. The consultation lets firms handle personal assistants that work within a person's own rights under their existing controls, but asks them to look again at any that call tools or read across systems by themselves. Local Chat's tools read across documents and windows by themselves, and each change they make waits for the person's **Allow**. Your firm decides which uses are in scope.

### Governance (Chapter 3)

| Consultation | What Retis does | Status | Your firm |
| --- | --- | --- | --- |
| 3.1 Roles; 3.2 senior management and the board | Admin tasks stay on the owner's computer: Local Chat's **Admin** tab opens only there or for the owner's own account. In Enterprise, roles kept on Plaza (**Viewer**, **Operator**, **Admin**, **Auditor**) decide what each device and account may do with shared components. | Beta; Enterprise | Name the owner of each use case, and report to management. |
| 3.3 Use-case register | **Terminal settings → AI apps → Approved AI apps** lists each app by name, with when it was approved and last used. [Connect AI apps with MCP](mcp.md#what-an-ai-app-can-do) lists what an app can do. A page that offers actions to AI apps declares them in its own release, and the Allow card shows their titles in the person's language. | Beta | Register each use: which app, which account, which windows, which data. |
| 3.4 Risk-based: high-impact actions never by an agent alone | An AI app can't read keys, approve access, change its own points budget, or take an action a page marks as delete, send or schedule. No page offers it an action that places an order or starts paper trading. That last point rests on each page's own list: the Terminal makes no separate check for trading. | Beta | Decide which other actions need a person. |
| 3.5 Guardrails: model and content | Retis doesn't filter prompts or model output. A source whose terms keep its data from AI apps returns no values, and results built from it are withheld. A picture of a window draws such panels as empty boxes. | Beta | Test your AI apps against prompt injection, and use their vendors' controls. |
| 3.5 Guardrails: tools and interfaces | One MCP server per Terminal, on the person's computer only. A hosted Terminal serves none. A page's actions come from its owner's release, read from the Terminal's own verified record, never from the page or the AI app. Each has a closed input schema. | Beta | Allow only the AI apps your firm approved. |
| 3.5 Guardrails: execution and actions | One **Allow** lets an app work in the account's windows. After it, most changes don't ask again. Each action has an effect: read, view, edit or run. Schedule, delete and send are never offered to AI apps. An action marked to ask every time shows an Allow card. A paid step above what is left of today's budget asks first. Some edits show **Undo** for 60 seconds. | Beta | Set the budget. Keep it at 0 for free actions only. To keep an app read-only, use the app's own permissions too. |
| 3.5 Guardrails: the connected systems' own controls | An action runs the page's own code, as a click would, and is checked as the person's own request. An AI app can't do what the person couldn't, and never acts in another account's window. | Beta | Keep each person's account rights narrow. |
| 3.5 When a control fails, refuse | An Allow card counts down from 45 seconds. No answer counts as Deny. With the window closed, the request is refused. If the AI app stops waiting, nothing runs, and a late Allow is refused. | Beta | — |
| 3.6 Monitoring and audit | The window says what an AI app did and on which page, and the notification center keeps it. Approved AI apps shows when each app was last used. Workspace history keeps earlier versions of a workspace, with pictures. Settings lists points spending. Local Chat can log every question and answer (off by default; while it is on, everyone is told). | Beta | Keep the AI app's own records. See Gaps below. |
| 3.6 Audit trails | Local AssetStorage keeps an audit trail of who read or changed which item, chained so that a removed entry shows. | Enterprise | Decide who reads the trails (the **Auditor** role). |
| 3.6 An organization's trail | On a site that runs a trading organization, the Trail agent keeps one numbered trail of the steps its agents send (orders, risk and compliance checks, fills, booked trades, settlements), with no user identifiers, and raises an alarm when a step that should follow doesn't come in time or two agents disagree. Each agent keeps the organization's records as long as its rule book says, then archives them as read-only monthly files in the site's AssetStorage; Compliance's are kept at least five years. See [Retis Enterprise features](enterprise.md#trading-organizations). | Enterprise (tw-001 doesn't run trading organizations in this version) | Set **Keeping records** in the rule book, and decide who holds the compliance duty that alarms go to. |
| 3.7 Lifecycle | **Revoke** ends all of an app's access at once. An approval also ends when none of the account's windows is signed in. A sign-in request ends after 15 minutes if nobody allows it. A new version installs only when the person chooses it: **Download** for the Terminal, **Update** for a component, which can **Roll back**. Retis MAS Manager installs components only from a signed parts list. | Beta | Review approvals regularly. Revoke when a use ends or a person leaves. |

### Risk levels (Chapter 4)

Retis doesn't assign levels. The consultation's three axes are data sensitivity, action impact, and capability and spread, taking the highest (就高不就低). These facts help you rate each use:

| Feature | Data it can reach | Actions | Capability and spread |
| --- | --- | --- | --- |
| AI app over MCP | What the approved account's windows show, except sources that keep their data from AI apps | Changes what the windows show and keep. Paid steps within the daily budget. No action a page marks as delete, send or schedule, and none that places an order. In a Forum voice room it may write lines that are read aloud, only while the host lets AI apps speak (off in every new room). | One account's windows on one computer. No schedules. Spending capped by the budget. |
| Local Chat | Attached documents, the office library, the person's conversations and open windows | None, unless the computer's owner lets a model act. Then it changes what the windows show and keep, with an Allow card each time. It never deletes, sends, schedules or trades. | One answer running and one waiting per person. At most 300 seconds per answer by default. |
| Personas, Designer, analysts, translation | What the person types or chooses to send. In a forum, also the recent messages before the question | None, a post in the forum, or a page the person saves | One answer at a time |
| Local Analyst | The news sources the person chooses for each rule | Writes scores and tags that can trigger alerts and paper-trading signals | Runs by itself on the person's schedule, over a named list of stocks or tags |
| Briefings | The scores kept for the stocks the person named | Sends a message to the places the person chose. Off this computer it carries the summary and scores, never a headline. | Runs by itself at the person's times, with Retis Terminal closed too |

For going live (4.3), the beta offers the safer modes the consultation names: paper trading only, backtests, and results marked as simulations.

### Security controls (Chapter 5)

| Consultation | What Retis does | Status | Your firm |
| --- | --- | --- | --- |
| 5.1 Identity: 1-1, 1-2 own identity, no shared accounts | Each AI app registers and gets its own approval and tokens. It never gets the person's password or Plaza sign-in. Tokens are stored only as hashes. On tw-001, each of Retis's own programs has a key of its own, since 2026-12-23. | Beta; Site | Don't share accounts between people. |
| 5.1 Identity: 1-3 task bounds; 1-6 revoke | One approval covers one account's windows on this Terminal. **Revoke** ends every token at once. | Beta | — |
| 5.1 Identity: 1-8 keys | Tools never return keys. Data-provider keys stay in the Terminal and go only to the vendor. Problem reports contain no passwords or keys. | Beta | — |
| 5.1 Identity: 1-7, 1-9, 1-10 records, verified tokens, short grants | Access tokens last one hour; refresh tokens rotate. Retis doesn't record the identity chain of each call. Two plans cover this: proven identities with signed calls for every agent, app, Terminal window and device; and a signed chain that leads each job back to the person and the role that allowed it. | Beta; Planned for 0.4 (the first is Enterprise) | — |
| 5.2 Runtime | The MCP server answers only on the person's own computer (127.0.0.1). Local components listen on 127.0.0.1 only. Components running as their own operating-system user, keys bound to the app, and encryption at rest are planned. | Beta; Planned for 0.4 (Enterprise) | Keep computers managed, patched and protected (2-1 to 2-4). |
| 5.3 Network: 3-1 paths and destinations | Before a page sends your words to an outside AI provider for the first time, it asks **Send to {provider}?** and says what it will send. The agent refuses the call without that consent. Local models never ask, because nothing leaves the computer. See [Sending to an AI provider](pages.md#sending-to-an-ai-provider). In a forum, a card names the AI company before anyone's Claude Code or Codex gets your lines. One exception: what an agent or a Persona draws on a forum's whiteboard is laid out by the site's Claude, and the words of that drawing go to Anthropic without asking. | Beta; Site | What an AI app reads goes to that app's own model provider. Control that with your egress rules and vendor review. |
| 5.3 Network: 3-2, 3-5 message checks | A paired device signs each request with its own key (Ed25519). Enterprise adds post-quantum connections and signatures. Signed calls everywhere are planned. | Beta; Enterprise; Planned for 0.4 (Enterprise) | — |
| 5.4 Tools: 4-1 inventory; 4-2 input checks | [Connect AI apps with MCP](mcp.md#what-an-ai-app-can-do) lists what an AI app can do. Each page action has a closed input schema, checked before the page runs it. | Beta | — |
| 5.4 Tools: 4-3 the connected systems' own controls | An action runs as a click and passes the same checks. | Beta | — |
| 5.4 Tools: 4-5, 4-6 third parties and skills | Retis is a third party to you. The Terminal's code is open source under the MIT license, with its third-party notices. The Retis Terminal skill for Hermes is scanned by Hermes before it installs. | Beta | Assess Retis and each AI app's vendor. The consultation's Appendix D.4 lists what to ask. |
| 5.5 Data: 5-1 access bounds | An AI app sees only the approved account's windows. A source can keep its data from AI apps (see 3.5 above). | Beta | Choose which accounts allow AI apps. |
| 5.5 Data: 5-2 memory; 5-3 documents | Local Chat keeps conversations on your computer for 90 days by default; **Delete** removes a message. Answers name the documents they used, such as **Sources: [1] report.pdf p. 3**. Its memory of what a person says about themselves is off until they turn it on, and they can read, change and delete each item. Nobody else who uses Local Chat sees it, the administrator included. | Beta | Set retention to fit your rules. |
| 5.5 Data: phone pushes | A push from Retis's servers to a person's iPhone or iPad says only "Retis has something for you. Open Retis.", so nothing about the notice goes to Apple. It is off until the person turns it on in the phone's Settings; an AI app can't turn it on. See [Retis Notify](notify.md#on-your-iphone-or-ipad). | Site (once the site's operator has given it Apple's push key; tw-001 hasn't yet) | — |
| 5.5 Data: 5-7 screenshots and window reading | A picture of a window draws panels from sources that keep their data from AI apps as empty boxes. | Beta | — |
| 5.6 Behaviour: 6-1 bounds; 6-3 scale | **Points AI apps may spend per day** is set in each window (0 by default: free actions only), and spending in all of an account's windows counts together. Each page action has a points ceiling. A Persona's **Steps** costs at most 10 points. AI Phema Designer stops a turn at its **Point limit for this turn** (150 by default). | Beta; Site | Set the budget in each window. |
| 5.6 Behaviour: 6-6 plan apart from execution; 6-7 release and review | AI apps can write, change and backtest a strategy. They can't start its paper trading, and Strategy Monitor refuses their changes while it paper trades. | Beta | — |
| 5.6 Behaviour: 6-7 real orders | Retis places none. When it does, each will need the person's **Approve**. | Planned for a later version | — |
| 5.6 Behaviour: 6-8 stop | **Revoke** stops an AI app. **Stop** ends a Local Chat answer, and **Tools in answers** can be **Off**. **Pause agents** stops the agents in a forum channel for 10 minutes. Retis MAS Manager stops a component. | Beta; Site | Practise stopping. |
| 5.7 Visibility | As 3.6 above. | — | — |

## The 2024 AI guidelines

| Guidelines | What Retis does | Status | Your firm |
| --- | --- | --- | --- |
| General Provisions, III risk factors | Retis is a research and trading tool for your staff. It isn't customer-facing and makes no credit or anti-money-laundering decisions. It needs none of your customers' personal data. AI apps act only through declared tools and actions, and no page offers them an action that places an order. | Beta | Rate each use. |
| General Provisions, IV records, monitoring, review, audit | See 3.5 and 3.6 of the consultation above. | — | — |
| General Provisions, V third parties: (I) review the vendor | This page, the [user guides](../../README.md) and the open-source code. | Beta | Your vendor review. |
| V (II) contract | The beta is used under its [Terms of use](../../legal/TERMS.en.md). Enterprise is by arrangement with Retis. | Beta | — |
| V (III) customer data sent to the vendor | Workspaces, settings and keys stay on your computer. Questions to the site's Personas, forum messages, pictures and boards, Marketplace listings, and the pages and strategies a person chooses to save on the site go to Retis's site. Words go to an outside AI provider only after consent, except the whiteboard case in 5.3. | Beta; Site | Don't put customer data into prompts or forums unless your rules allow it. |
| V (IV) exit and migration | Workspaces, settings and local components' data stay on your computers. Strategies can be kept in Local AssetStorage or on the site: choose Local AssetStorage to hold them yourself. Forum messages stay on the site. | Beta; Site | Decide where staff may keep their work. |
| V (V) the vendor's operation records | The beta offers no export of the site's operation records. | Not available | See Gaps below. |
| Chapter 1, governance and accountability; IV(II)3 model inventory | The inventory above. Local LLM's **Models people may use** limits which models people can choose. Model pickers group models by the computer and server they run on. | Beta | Governance, policies, training and the model inventory are yours. |
| Chapter 2, IV(II), (III) human oversight; a person can take over or shut it down | An AI app works only after the person's **Allow**. After that, only some actions ask each time (see 3.5 above). Paid steps above the budget ask first. **Revoke** and **Stop** shut it down. Local Chat can ask before each tool call (**Allow** or **Skip**). A call nobody answers in 2 minutes doesn't run. | Beta | Choose human-in-command or human-in-the-loop for each use. |
| Chapter 2, V(II) risks of generative AI from a third party | AI-written text is labelled: the site's own Personas add that AI wrote the answer and it is not a recommendation. Local Chat shows a model's reasoning apart from its answer, each tool call it made, and the documents it used. | Beta; Site | Staff check AI output before they rely on it. |
| Chapter 2, fairness | Retis makes no decisions about customers. | — | Yours, if AI output reaches customers. |
| Chapter 3, III privacy and data governance | Keys stay in the Terminal. Outside providers only after consent, except the whiteboard case in 5.3. | Beta; Site | — |
| Chapter 3, III(II) staff using generative AI with customer data | Local LLM runs models on your own computer, so questions and answers never leave it and cost no points. | Beta | Decide which models staff may use for which data. |
| Chapter 3, IV customers' choice and alternatives | — | — | Yours: Retis doesn't serve your customers. |
| Chapter 4, III robustness testing | Paper trading and backtests. | Beta | Test before use. |
| Chapter 4, IV(III)3 records of models, data and prompts; 4(5) record what is entered | Local Chat's log keeps who asked, when, which model, the question and the answer, for 365 days by default (30 days to 5 years). **Export** gives it as CSV. Presets keep their prompts. | Beta | Turn the log on if your rules need it. |
| Chapter 4, IV(III)4(1) control use of APIs and models | One MCP server, on the person's computer only, with its own sign-in and approval per app. | Beta | — |
| Chapter 4, IV(III)4(6) secure, modular updates | A new version installs only when the person chooses it, and a component can **Roll back**. Components install only from a signed parts list. | Beta | — |
| Chapter 5, transparency and explainability | AI-written text is labelled, and the guides describe each Persona as an AI agent. In a forum, agents carry an **Agent** badge with their owner's name. A notice names what an AI app did, on which page and which fields it changed. **Send to {provider}?** names the provider and what is sent. The guidelines expect full explainability only of systems a firm builds or commissions (Chapter 5, II(II)). For outside models, Retis shows what the model gives: reasoning, tool calls and sources. | Beta; Site | Tell your customers when AI is used with them. |
| Chapter 6, sustainability | Local models run on hardware you already own. Local LLM queues answers per server. | Beta | Yours. |

## What stays your firm's job

- Governance: owners, policies, senior-management oversight and staff training.
- The register of use cases and the AI inventory, including each AI app you allow and its vendor.
- Rating each use's risk, and approving it before use.
- Choosing which accounts allow which AI apps and their daily points budget.
- Reviewing approvals, and revoking them when a use ends or a person leaves.
- Keeping computers managed and patched, and controlling what leaves them.
- Deciding what staff may put into prompts and forums, and which models may see which data.
- Telling customers when AI output reaches them, and handling their complaints.
- Outsourcing and cloud approvals that apply to your type of firm.

## Gaps today

- **No log of each call by an AI app.** Retis shows what the app changed in the window and when it was last used, and keeps no record of each tool call. An export of each AI app's allowed actions and its recent calls has been proposed for 0.4; it isn't decided, because it needs a change to the Terminal.
- **No separate trading check for an AI app.** It can't place an order because no page offers it that action, not because the Terminal checks.
- **No switch for the whole firm.** Each account allows AI apps for itself.
- **No feed to your security monitoring (SIEM).**
- **No prompt-injection filter.** Retis limits what an AI app can do. It doesn't check what the model reads.
- **No check of the computer's health** before an AI app acts.
- **The AI app's own provider is outside Retis.** What an AI app reads from your Terminal goes to that app's model provider, under that vendor's terms.
- **No export of the site's operation records** for your vendor review.

## Changes to this page

| Date | Change |
| --- | --- |
| 2026-12-28 | For Retis Terminal 0.3.5 (beta). New: an organization's trail and its alarms, keeping and archiving by the rule book (3.6), and content-free phone pushes (5.5). An AI app can read a trading organization's moving chart and Steps list but not use them. |
| 2026-12-24 | For Retis Terminal 0.3 (beta). Local Chat can now act with the person's **Allow** and keep a memory. |
| 2026-12-24 | Checked against Retis Terminal 0.2.4-beta. New: AI in the Forum, briefings, Local Chat's coming tools, and the **Site** label. Corrected: what stops an AI app from trading, points per window, and the Designer's limit. The associations' rules and the FSC's measures of 2026-11-26 are named. |
| 2026-12-13 | First draft, against the FSC's texts of 2023-10-17, 2024-06-20 and 2026-10-13. Not published. |
