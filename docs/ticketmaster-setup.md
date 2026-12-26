# Ticketmaster setup (events feature)

Set up hello@halfwise.app first (docs/WEBSITE_SETUP.md, step 3b) so sign-ups go to the Halfwise address.

Paste the prompt below into Claude on your PC (Claude in Chrome or the desktop app with browser/computer use).
It signs up for a Ticketmaster developer key, saves it as a GitHub secret, and starts the affiliate sign-up.
You type passwords and confirm emails yourself; the key never goes into a chat.

## Prompt

```
Help me set up Ticketmaster for my app Halfwise (https://halfwise.app). Use my web browser. Stop and ask me whenever you need a password, a verification code, a captcha, or a choice about my personal details: I'll type those myself. Never paste the API key into this chat or anywhere except the GitHub secret form in step 3.

1. Developer account: open https://developer.ticketmaster.com and start "Get your API key" / sign up. Fill in Company: Halfwise, Website: https://halfwise.app, Purpose: "Show events near a group's fair meeting spot". For the email use hello@halfwise.app (it forwards to my inbox); let me enter my own name and password. Then wait while I confirm the email.
2. Key: sign in, open My Apps, open the default app, and find the Consumer Key (not the Consumer Secret). Don't show it to me in chat; just keep that tab open.
3. GitHub secret: in a new tab open https://github.com/amarlatchman-dev/meet-in-the-middle/settings/secrets/actions/new . Name: TICKETMASTER_API_KEY. Copy the Consumer Key from the Ticketmaster tab and paste it into the Secret box, then click "Add secret". Check that TICKETMASTER_API_KEY now appears in the list of repository secrets.
4. Affiliate (commission): open https://developer.ticketmaster.com/partners/distribution-partners/affiliate-sign-up and follow it to Impact. Sign up as a publisher (website https://halfwise.app, promotional method: website/app with event listings), and apply to the Ticketmaster campaigns for Canada, the United States, the United Kingdom and Australia. Ask me before agreeing to any terms, and before entering tax or payment details.
5. Finish with a short summary: which steps are done, which are waiting on approval, and anything I still need to do. Don't include the key.
```

## After that

Tell Claude in the Halfwise chat: "Ticketmaster key is saved". It will add the `/events` endpoint to the Worker (the deploy passes `TICKETMASTER_API_KEY` to it) and the "Events nearby" tab.
