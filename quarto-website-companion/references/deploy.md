# Deploy checklist, static hosting for a rendered Quarto site

The agent walks the user through these steps but performs none of them:
deployment is manual by design, and **credentials, account IDs, and auth
codes live in the user's private runbook, never in the repo, the skill,
or the conversation.**

The provider-independent shape: **render → upload `_site/` → bust
whatever cache sits in front → verify the live URL, not the local file.**

## Netlify (drag-and-drop deploys)

1. **Render locally**: `quarto render` → the built site in `_site/`.
2. **Check the redirect**: if the project renders a single page with
   `--output-dir`, Quarto's auto-generated `index.html` may redirect to
   the wrong file (it picks alphabetically, not by what was rendered);
   open `_site/index.html` and confirm the target before uploading.
3. **Upload**: in the Netlify project, under **Deploys**, drag the
   `_site/` folder onto the deploy area (or **Deploys → Upload**).
   Production updates when the deploy finishes.
4. **Verify live**: hard-refresh the production URL; check the page
   `<title>`, navbar links, and footer against `verify-page`
   expectations.

Git-integrated builds need Quarto in the build image; for small sites
the manual drop is simpler and keeps credentials out of the loop.

## Cloudflare Workers (static assets, Direct Upload)

1. **Render locally**: `quarto render` → `_site/`.
2. **Upload**: on the existing Worker, choose **New deployment** and
   upload the contents of `_site/` (Workers & Pages → Create application
   → upload static files for a fresh project).
3. **Domains**: custom domains already attached to the Worker need no
   DNS change to publish an update. Attaching a custom domain repoints
   only the web (apex/`www`) records; email records (MX, SPF, DKIM,
   DMARC, MTA-STS) are untouched.
4. **Purge the cache**: the step people forget: zone → Caching →
   Configuration → **Purge Everything**. Otherwise the edge keeps
   serving the previous build until it expires.
5. **Verify live**: hard-refresh the production URL (and check
   server-side, e.g. `curl -sI https://example.org` for fresh headers).

Why Direct Upload, not Git-integrated builds: Quarto isn't in
Cloudflare's default build image. If automation becomes worthwhile,
render in CI (GitHub Actions) and deploy `_site/` with `wrangler`.

## WordPress and other CMS-hosted organisations

Many nonprofits (including the fbb pack's source site) run a CMS rather
than a static host. The sensible fit for a Quarto site is then
*alongside* the main site: a microsite, course site, or report site on
a subdomain or separate host, leaving the CMS pages untouched. Don't
advise replacing a working CMS with Quarto; a CMS lets non-technical
staff edit in the browser, and taking that away is rarely worth it.
Advise the smallest deployment that serves the new content.
