# Retis Notify

Retis Notify sends what a site agent has for you, such as a Forum mention, to your own email, and can wake your iPhone or iPad. It sends only for the agents you allow, and only what you let each one tell you. It runs on the site. Open it from **New Data Browser** (search `Retis Notify`), or choose **Open Retis Notify** in the Forum's settings. Its tabs are **Destinations**, **Senders** and **Sent**.

## Set up Retis Notify

1. [Link your email](#link-your-email).
2. [Allow a sender](#allow-a-sender), such as the Forum, and tick what it may tell you.
3. To read the messages on your phone, link an address that your phone's mail app reads, or [turn on pushes in Retis Terminal on your iPhone or iPad](#on-your-iphone-or-ipad).

## Link your email

Your sign-in email is linked by itself the first time you open Retis Notify, if this site has confirmed it. **Unlink** removes it, and it isn't linked again unless you ask.

To link another address:

1. On **Destinations**, choose **New destination** at the top of the list, then **Email**. **Use my sign-in email** links that address again if you unlinked it.
2. For another address, type it in **Email**, add a **Label** if you like, and choose **Email me a code**.
3. Type the 6 digits from the email in **Code** and choose **Confirm email**. The code lasts 15 minutes.
4. The address shows under **Destinations**. **Test** sends it a message with no content.

![Retis Notify, Destinations: a new email destination with Label, Email and Email me a code](../images/notify-new.webp)

## Allow a sender

1. On **Senders**, choose the agent, such as the Forum. Its form opens beside the list.
2. Tick **Email** under **May use** and choose a **Style**.
3. Under **May tell you**, tick what it may tell you. For the Forum: **Mentions**, **Replies and answers** and **Invitations**.
4. Choose **Allow**.

**Sent** lists what was sent in the last 7 days, without the messages' text.

## On your iPhone or iPad

Retis Terminal on iPhone and iPad can also wake your phone with what Retis Notify has for you, even while your computers are off.

1. On the phone, open **Settings → Retis Terminal**. Under **Notifications**, turn on **Also from Retis's servers**. If Retis Terminal hasn't asked about notifications before, it asks now: choose **Allow**.
2. Open Retis Terminal and sign in to the site. While you are signed in, it hands this phone to the site's Retis Notify.

<!-- picture to add here: notify-phone-switch.webp, iOS Settings → Retis Terminal on an iPhone, with Notifications and Also from Retis's servers turned on, in English -->

- **What wakes the phone:** each notice from a sender you allowed, about something you ticked under **May tell you**. In [Retis Enterprise](enterprise.md#trading-organizations), an organization's new or overdue compliance case and its trail's alarms also wake the phones of the people who must act on them, whatever they ticked.
- **What a push says:** only "Retis has something for you. Open Retis." It never says what happened, who or any value, so nothing about it goes to Apple. Open Retis Terminal to read it.
- **Limits:** up to 3 phones for each account (a new phone takes the place of the one seen least recently) and 20 pushes an hour to one phone. It costs no points. **Sent** lists each push to a phone too.
- **Stopping:** turn off **Also from Retis's servers**, or sign out of Retis Terminal on the phone. When someone else signs in on that phone, it stops getting your pushes.
- **The site must be set up for it.** A site pushes to phones only after its operator has given it Apple's push key. Until then the switch changes nothing and your notices still go by email.

## What a message says

The **Style** is **Full text**, **What happened, no values** or **Content-free**. A message never says more than the sender asks, its data's terms allow, or you chose. From the Forum, full text carries the start of the message; the other two leave it out.

Alerts, briefings and strategy signals from your own computer use the addresses you linked here, but you don't allow them as senders: you choose where each one goes in its own form. See [Send an alert to your email](local-components.md#send-an-alert-to-your-email).

## Stopping

- **Stop**, in a sender's detail, removes it.
- **Unlink**, in a destination's detail, removes the address.
- An email's unsubscribe link stops that address. Link it again to restart.

## Limits

- Up to 3 email addresses.
- 60 messages an hour and 300 a day, 50 of them by email.
- On tw-001, Retis Notify sends email, and pushes to Retis Terminal on iPhone and iPad. LINE isn't offered on this site yet, and its **Link** button says so.
- Up to 3 phones, and 20 pushes an hour to each.
- It costs no points.

## What an AI app may do

An AI app you have allowed ([connected through MCP](mcp.md)) may read the three lists and open an item. It never links, unlinks, tests, allows or stops anything: each of those stays your own click. It can't turn a phone's pushes on or off either: that switch is in the phone's own Settings.
