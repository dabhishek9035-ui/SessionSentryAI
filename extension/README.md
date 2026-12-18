# SessionSentry for Chrome

The unpacked Manifest V3 build contains a popup, dashboard and background worker. Flask serves the matching student portal and email review page. The demo protects only sessions issued by this backend.

## Load the extension

1. From this directory, run `npm ci` and `npm run build` with Node.js 22.12+ or a later supported LTS release. The build writes `dist`. The two commands are only needed for a fresh checkout or rebuild.
2. Follow the [backend runbook](../backend/README.md) for the database, local SMTP inbox, migrations, demo seed, API and worker. Keep the default portal origin `http://127.0.0.1:5000`. Use the same exact host for sign-in.
3. Go to `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select **extension/dist**. Pin SessionSentry. Reload the extension after rebuilding.
4. Click **Sign in**. Use the seeded account `student@example.test` with the password you entered during setup, or register and confirm the code in the local test inbox. Reopen the popup and select **Open dashboard**.
5. To see session isolation, sign into the same account from a second Chrome profile. In a fresh seeded session choose **Run challenge scenario** in the student portal. Check the test inbox and open the review link. Confirm, block, or wait two minutes. After a block, sign in again and open **Incidents** to review and label it.

The service worker accepts requests only from extension pages and limits requests to a list of API paths. It never reads cookies. Chrome supplies the portal cookie on credentialed requests. The development manifest grants access to HTTP on 127.0.0.1, and the worker uses port 5000. Notification preferences and the last notified incident ID live in extension storage. A background alarm checks status about once a minute. The server enforces timeouts independently.

If the portal works but the popup stays signed out, check the profile, exact host, extension site access and Chrome's cookie policy. The local backend recognizes the stable unpacked ID `jhhnoemoahmljkocejhnonobefkodnac`. For deployment, update the build origin and host permission, configure `EXTENSION_ORIGIN` and use HTTPS. Do not expose the local development server to the internet.

## Browser tests

Install the [backend test dependencies](../backend/README.md) into the active Python environment. Make sure PostgreSQL's binaries are installed and port 5000 is free. From this directory run the following.

```powershell
npm ci
npx playwright install chromium
npm run e2e
```

The test runner supports an explicit `CHROMIUM_PATH` for an existing Chromium executable. The test uses two isolated Chromium profiles and a temporary PostgreSQL database, a local in-memory SMTP inbox and the real model. The Python fixture advances the test clock for the browser timeout case. The separate backend suite includes a real two-minute timeout. Screenshots go in `test-results`. They show synthetic data. Test processes stop on completion.

The current system uses the existing SMTP path. See [Google project setup](../docs/google-email-setup.md) for future delivery to a phone.
