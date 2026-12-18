# Receiving SessionSentry alerts on your phone

**Planning only.** No Google API client, OAuth callback, credentials or Google sender have been added. The current app uses SMTP. The steps below prepare a future Gmail API integration.

## Set up the sender

1. In the [Google Cloud console](https://console.cloud.google.com/projectcreate), create a project such as **SessionSentry Demo** and select it. Google documents the steps in [Create a Google Cloud project](https://developers.google.com/workspace/guides/create-project).
2. Open **APIs & Services → Library** and enable the [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com) for that project. [Google's API enablement guide](https://developers.google.com/workspace/guides/enable-apis) shows where to check the selected project.
3. Open **Google Auth Platform → Branding → Get started**. Provide the app name, support email and developer contact. For a personal Gmail address, choose **External**, leave the app in **Testing** and add the **sending** Gmail account under **Audience → Test users**. See [OAuth consent setup](https://developers.google.com/workspace/guides/configure-oauth-consent).
4. Under **Data Access**, add only `https://www.googleapis.com/auth/gmail.send`. This [send-only scope](https://developers.google.com/workspace/gmail/api/auth/scopes) lets the sender deliver mail without granting inbox access. No Gmail reading or reply polling is needed.
5. Under **Clients → Create client → Web application**, register the exact Flask OAuth redirect URI once that route exists. A proposed local example is `http://127.0.0.1:5000/oauth/google/callback`. This route is separate from the incident review link. Keep the client secret and refresh token on the backend, out of Git and the extension. See [Create credentials](https://developers.google.com/workspace/guides/create-credentials).
6. In a later integration, authorize the sender once using the [web server OAuth flow](https://developers.google.com/identity/protocols/oauth2/web-server) with offline access and validated state. The worker would use [Gmail messages.send](https://developers.google.com/workspace/gmail/api/guides/sending) with the sender's consent. The current SMTP username and password settings do not accept Gmail API OAuth client credentials.
7. With an external project in testing, [Google normally expires the refresh token after seven days](https://developers.google.com/identity/protocols/oauth2#expiration) for this scope. Recheck authorization before a presentation.

## Receive and respond

- Use an actual verified recipient address signed in to Gmail on your phone. The seeded `student@example.test` is only for local tests. A dedicated sending account and your usual Gmail as the recipient make it easier to distinguish incoming alerts. The recipient needs no OAuth permission just to receive messages. Enable Gmail notifications on the phone.
- Before phone testing, host the review page and review API together at a trusted HTTPS origin reachable from the phone. Set `REVIEW_URL` to the full page address ending in `/review`. The page posts to `/api/review/status` and `/api/review/decision` on that same host. Both routes must reach the same database and use the same backend key as the worker. Keep local demo mode and the development server private. On a phone, 127.0.0.1 points to the phone itself.
- The normal email link opens a decision page. The person taps **This was me** or **Block this session**. Opening the message or previewing its link does nothing to access. The two-minute period starts at mail handoff, so delayed mail may arrive after the deadline.
- Buttons displayed directly inside Gmail are an optional, separate [Gmail markup feature](https://developers.google.com/workspace/gmail/markup/registering-with-google). SessionSentry's review link works without registering Gmail markup. For this demo, use the review page so a link preview can never be interpreted as approval.
