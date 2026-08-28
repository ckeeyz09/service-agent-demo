# Deploying the demo

The whole thing is one container. The Dockerfile builds the React console,
then copies it into a Python image that serves both the API and the static
files from a single process on a single port. One URL, nothing to configure.

```bash
make docker     # build and run locally at http://localhost:8000
```

If that works locally, it will work on any host that takes a Dockerfile.

---

## Before you share a link

**Each visitor gets their own world.** The front end generates a client id per
browser tab and sends it as `X-Client-Id`. The backend keys an isolated
in-memory warehouse, session registry and metrics store off it. Two people
clicking at the same time see independent KPI numbers, and one pressing
"Reset demo" does not clear the other's screen. Without this, a shared link
is unusable the moment two people open it.

**State is deliberately not persistent.** Visitor worlds are evicted after two
hours idle, or when more than 60 are active. A restart wipes everything back
to the seed. That is correct for a demo — every visitor should see the same
starting conditions.

**There is no authentication and the data is synthetic.** Nothing real is in
here. Do not add anything real.

---

## Option 1 — Koyeb

Reported to run without sleeping and without a credit card, which is what you
want for a link somebody might click three days after you send it.

1. Push this repo to GitHub.
2. Koyeb → Create Service → GitHub → pick the repo.
3. Builder: **Dockerfile**. Port: **8000**. Instance: **Free**.
4. Health check path: `/api/health`.
5. Deploy. First build takes 3–5 minutes.

`koyeb.yaml` in the repo root has the same values for reference.

## Option 2 — Render

Better documented and more widely used, but the free instance spins down after
about 15 minutes of inactivity and the next visitor waits roughly 50 seconds
for a cold start. Render also asks for a card even on the free plan.

1. Push to GitHub.
2. Render → New → Web Service → connect the repo.
3. It picks up `render.yaml` automatically. Confirm plan **Free**.
4. Deploy.

**If you use Render, set up a keep-warm ping.** A free cron service such as
cron-job.org hitting `https://your-app.onrender.com/api/health` every 10
minutes keeps the instance awake. Without it, the first person to click your
link stares at a blank page for a minute and concludes it is broken.

## Verify before sending the link

```bash
curl https://your-url/api/health
# {"ok":true,"corpus_chunks":39,"active_clients":0}
```

`corpus_chunks: 39` confirms the knowledge corpus made it into the image. If
it is 0, the `backend/app/knowledge/` directory did not get copied and every
policy answer will fail the grounding gate.

Then open the URL in a private window, click a persona, send a message, and
open the decision rail. Do this on your phone too — the layout stacks below
1080px and interviewers open links on phones.

---

## What to say when you send it

Keep it short and let the thing speak:

> Live prototype from the case: <url>. Pick a customer on the left and click
> one of the suggested questions, then click the agent's reply to see the
> queries it ran and the policy sections it used and rejected. The Scope tab
> has the intent portfolio and the discovery questions behind it. Source is at
> <repo url>. All data is synthetic.

Do not explain the demo in the message. If it needs a paragraph of setup it
has failed, and you want them clicking rather than reading.

---

## Known limits of the hosted version

Worth knowing in case someone asks, and worth saying first if they notice:

- **Single worker.** Visitor state lives in process memory, so a second worker
  would hand the same person a different warehouse between requests. The demo
  answers in single-digit milliseconds, so one worker is ample. Production
  would move session state to Redis and scale horizontally.
- **No persistence.** Deliberate. See above.
- **Template composer.** The hosted build runs without an API key, so replies
  come from the deterministic composer rather than a model. Behaviour is
  identical — the composer only rewords an approved fact packet — but the
  prose is plainer. If you want the model version live, set `ANTHROPIC_API_KEY`
  and `COMPOSER=claude` as environment variables on the host. Weigh that
  against the demo depending on a third-party API while somebody else is
  clicking it.
- **Free tiers change.** Verify the current terms before you rely on either
  host. Hugging Face Spaces used to be the obvious answer here and no longer
  is: creating a Space that runs compute now requires a paid plan.
