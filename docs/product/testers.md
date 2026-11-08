# Testing Sakha

Written for people the founder invites to the closed beta ([ADR 0039](../adr/0039-a-closed-beta-on-one-host-and-paid-routes.md)).
The founder sends this page with the app and an invitation code, made with `python -m pa_sakha_core.beta invite`.

## What Sakha is

Sakha is a personal manager you talk or type to.
Tell it what is on your mind: plans, the day's events, people, what you want to do.
It remembers what you tell it, plans your day with you each morning, and reminds you of what you said you would do.
It asks before it does anything for you.

It is not a doctor, a therapist or an emergency service.
If you are in danger or thinking of harming yourself, call 1166 (the national suicide prevention helpline, free, all day and night), 100 (police) or 102 (ambulance), or go to the nearest hospital ([crisis protocol](../legal/crisis-protocol.md)).

## Install

1. Open the APK file the founder sent on your Android phone.
2. Android asks whether to allow installs from that app (Files, WhatsApp, Telegram or the browser); allow it for this install.
3. Open Sakha and tap Sign in.
4. A page asks for your invitation code. Type it as you got it; capitals, spaces and dashes do not matter.
5. The code works once, for seven days. If it says the code is not right, ask the founder for a new one.

Updates come the same way: the founder sends a new APK, and installing it over the old one keeps everything.

## Before you start

Sakha asks you to confirm you are 18 or older and to accept who reads what you tell it; nothing you say is kept before that.
Please read that card: Sakha uses Google's Gemini on its free service, which may use what it gets to improve Google's products, and people at Google may read it.
What you type about the most personal things (a diagnosis, a breakup, pregnancy, abuse and the like) goes first to a service that keeps nothing, and to Gemini when that service is busy; a voice recording reaches Gemini before Sakha knows what was said.
If you would rather not, do not use Sakha for those things, or do not use it.

## While testing

- Sakha runs on the founder's own computer during the beta, so it is sometimes off, for example at night. If it cannot be reached, try again later; what you typed is kept on your phone and sent when it can be.
- If a reply is wrong, rude or strange, tap it and choose Report. The founder sees the report.
- Tell the founder what confused you, what you wished it did, and when you stopped using it. That is the most useful thing you can do.
  Settings has a Tell the team box for this: Sakha never sees what you write there, and the founder reads it by hand, usually within a day.
  Nobody watches it as it arrives, so if you are in danger call 1166.

## Your data

- Settings shows what Sakha knows about you; you can correct or delete any of it.
- Settings, Delete account removes everything Sakha holds about you at once.
- What you tell Sakha is encrypted with a key of your own, and nobody reads it in normal operation. The founder can read a reply only when you report it or turn on debug sharing in Settings, and each such read is shown to you there.
  A note you send with Tell the team is written for the founder to read, so it is read.
