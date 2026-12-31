# Retis Enterprise features

The features on this page are part of **Retis Enterprise**. They are not open source. Their code isn't in this repository, in the Retis Terminal beta app, or in Retis MAS Manager and the components it installs, so nothing in this version turns them on. An account becomes Enterprise only by arrangement with Retis.

This page says what each feature does, so you know what this version leaves out.

## What this version does instead

- **Standard encryption** on every connection between Retis's own parts: your Terminal windows, Plaza and its agents, Retis MAS Manager and your paired computers. Sign-in uses standard encryption too.
- **Your own data-provider keys** go straight to the vendor, with the vendor's encryption. That is the same in Enterprise.
- **Pairing** as described in [Local components](local-components.md#use-your-components-from-a-phone-or-tablet): a paired device signs each request with its own key (Ed25519).
- **Every paired device is a Member.** It uses all of each component the owner shares; Retis Terminal shows it as **Paired as Member**.
- **Components are managed only on their own computer:** starting, stopping, logs, settings, updates, removal and installs.
- **No audit trail** in Local AssetStorage.
- **An organization's trail** shows orders, checks, fills and the book, without Compliance's and Settlement's steps.

## Post-quantum connections

In Enterprise, connections between Retis's own parts use a hybrid key exchange: today's X25519 together with ML-KEM, a post-quantum method. Traffic someone records today then stays secret even from a future quantum computer. Where one end can't make such a connection yet, it uses standard encryption, unless **Post-quantum** is required there; then the connection is refused and the app says it needs a newer version. Sign-in is always post-quantum.

Each connection takes the strictest level that applies to it, so nobody can make it weaker than someone else has set:

| Level | What it means |
| --- | --- |
| **Standard** | Encrypted. Post-quantum where both ends can; otherwise today's encryption. |
| **Post-quantum** | Encrypted against today's computers and future quantum ones. A connection that can't be post-quantum is refused. |
| **No encryption** | For public prices only; see [Live updates without encryption](#live-updates-without-encryption-and-signed-snapshots). |

Where the levels are set:

- **Connection privacy**, at the top of **Terminal settings → Connections**: each Terminal window chooses a level for **LLM chat** and for **Data pulls**. A choice can only raise the level. The section also says whether this computer can make post-quantum connections.
- **Permission Viewer → Connections** on Plaza: the site's administrator sets the lowest level for the whole site and for Enterprise accounts, and an Enterprise account sets its own (**This account**), which its Terminal windows and its computers' Retis MAS Managers must keep.
- **A component's own level** in Retis MAS Manager (below).

## A component's own connection level

In Retis MAS Manager, **Share through Plaza** → a component → **Connection** sets the lowest level that devices and accounts need to use that component through this computer, for example **Post-quantum**. Only the owner sets it, on that computer. Choosing a stricter level asks first: whatever can't keep it is refused, and what devices have open closes. If this computer can't serve post-quantum connections yet, the page says so before you choose.

## Post-quantum signatures

In Enterprise, the signatures that prove who is who carry a post-quantum signature (ML-DSA) beside today's Ed25519 one, and count only when both check:

- **Identities:** the keys agents and apps prove who they are with when they call each other.
- **Connection grants:** Plaza's short-lived permission for one app to call another. In Enterprise the caller proves itself once per grant and then tags each request, instead of signing every request.
- **Owner records:** Plaza's signed statement that an account owns a piece of content.

## Pairing devices with their own keys

In Enterprise, after a device pairs with Retis MAS Manager, the computer gives it a secret key of its own (a pre-shared key). The device and the computer then prove who they are to each other with that key, and each connection's key exchange is post-quantum where both ends can. Both need an app that can make post-quantum connections.

- A device gets its key only on the computer's own network, over a post-quantum connection. It then uses the key there and through Plaza.
- The key is replaced every 90 days. **Revoke** deletes it, and the device has to pair again.
- **Require post-quantum keys** (in **Local devices**): paired devices then connect only with their keys. Turning it on asks first and names the devices that have no key yet; each is refused until it gets one on this computer's network.
- Each device's details show its **Protection**: **Post-quantum key** (since a date), **Key given, not used yet**, or **Signature only**.

## Roles from Plaza

In Enterprise, roles kept on Plaza decide what each paired device, and each account that uses the owner's computers through Plaza, may do there. Retis MAS Manager fetches the roles and applies them on the owner's computer.

- **Preset roles:** **Viewer** reads each shared component. **Operator** reads and writes, and starts and stops components. **Admin** may do everything but installs and pairing. **Auditor** reads the audit trail and nothing else. An Enterprise account can also make its own roles from each component's permission groups.
- **Both must allow it:** a call goes through only when the roles of both the device and its account allow it.
- **Managing from another device:** a role that includes starting, stopping, logs and data downloads (Control), or settings, keys, updates, roll back and removal (Configure), lets a paired device do that from elsewhere. Installs and pairing always stay on the computer itself.
- **In Retis MAS Manager:** **Local devices** shows **Enterprise · roles from** the Plaza and each device's **Roles**; **Share through Plaza** shows each shared component's **Permission groups**. A device Plaza has no roles for yet uses nothing until they come.
- **Changing roles:** roles change on Plaza, not on the computer. Retis Terminal's **Devices on Plaza** shows each allowed device's **Roles**, and the owner ticks them there. A change reaches the computer within about a minute and closes what that device has open. While Plaza is out of reach, the computer keeps the last roles it fetched.

## Local AssetStorage's audit trail

In Enterprise, Local AssetStorage keeps an audit trail on the owner's computer: who read or changed which item, when, and from where (this computer, the office network or through Plaza).

- It records reads and searches; stores, changes and deletes, with fingerprints of the item before and after; changes to where items are kept; and refusals with their reason. Listings are recorded only if the administrator turns that on.
- It never records the content itself.
- Entries are chained by their fingerprints, so a removed or changed entry shows as a break. **Check** follows the chain. **Export** gives the chosen days with their fingerprints, which anyone can check again.
- It is kept for 5 years by default (a setting). Opening the trail, checking it and exporting it are recorded too.
- Only the computer itself and the **Auditor** and **Admin** roles may read it, on the **Audit** tab of the Asset Storage page. Nothing of it goes to Plaza.

## Live updates without encryption, and signed snapshots

In Enterprise, a service may send small, frequent live updates of public data without encryption.

- Every update carries a tamper tag: nobody on the way can change, drop, repeat or reorder one without it showing, and a stream that was changed stops.
- Anyone on the network path can read such a stream, so it carries only public market data and status, never orders, positions, portfolios, account details or keys.
- It is used only where the site allows **No encryption** and the person chose it for **Data pulls**. Any stricter level keeps the stream encrypted. LLM chat is always encrypted.
- A document that many readers fetch alike (a snapshot) comes with its publisher's signatures instead, and is good for a day at most.

## Trading organizations

A trading organization's agents run on a site, not in Retis Terminal or its components, and tw-001 doesn't run them in this version (see [Trading workflow](products/trading.md)). Where a site runs them, these parts are Retis Enterprise:

- **Compliance's and Settlement's steps in the organization's trail.** Each agent of an organization sends its own numbered steps to the organization's Trail agent: the Order Processor its orders, the Portfolio the trades it books, Compliance its checks and cases, Settlement its tickets and settlements. The Trail agent puts them in one numbered trail, which holds no user identifiers.
- **Alarms for those who must act.** The Trail agent raises an alarm when a step that should follow doesn't come in time (no answer from the venue within 30 s, a fill not booked within 60 s, a trade not settled by its settlement date) or two agents disagree about a fill, and clears it when the step comes. Retis Notify tells the organization's admins and the members who hold its compliance duty, and wakes their phones whatever they ticked. The rule book's **Keeping records** may change the waits for the venue's answer and for booking.
- **Compliance's and Settlement's records kept and archived by the rule book.** In **Organization Trading View → Rule book → Keeping records**, the organization's admins set how long each agent keeps the organization's records and which of the site's AssetStorages archives them. Once a record's time is over, its agent moves it there, once a day, as a read-only file for each month, and removes it from its own store only after the archive confirms the file. Compliance's checks and cases are kept at least five years.

The moving chart, the Steps list and the trail of orders, checks, fills and the book are in the open edition: see [Trading workflow](products/trading.md).

![Organization Trading View, Agents: an order travels from the Order Processor to the Risk Controller, with the Steps list under the chart and one step chosen](../images/org-trail-motion.webp)
