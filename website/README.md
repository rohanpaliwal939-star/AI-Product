# Savera Pashu Aahaar — Brand Website

A small static website for the **Savera Pashu Aahaar cattle feed brand**
(Prayagraj, Uttar Pradesh) — used for **Meta business verification** and as the
public face for the brand and its free WhatsApp farmer-support service.
Product details (Milk Booster composition, contacts, addresses) come from the
printed 50 kg pack: marketed by Atuma Cattle Feed (Naini, Prayagraj),
manufactured by Saket Industries (Kaushambi, UP).

It is plain HTML + one CSS file — no build step, no dependencies, no JavaScript
frameworks. Deploys free on any static host.

## Pages

| File | Purpose |
|---|---|
| `index.html` | Home — value prop, how it works, about, contact |
| `privacy.html` | Privacy policy (required by Meta for WhatsApp Business) |
| `terms.html` | Terms of service |
| `style.css` | Shared styles |

## Before you deploy — remaining placeholders

- "Coming soon — pending Meta business verification" → your WhatsApp number, once live
- Last-updated date in `privacy.html` and `terms.html` if you change content

Real contact details (already filled in): `atumafeed@gmail.com`,
+91 93054 17364, Atuma Cattle Feed, ADA Colony, Naini, Prayagraj — 211008.
The live domain is `saverapashuaahar.com` (note the spelling — pashu**aahar**,
not pashu­aahaar), registered at GoDaddy and pointed at Render.

## Deploy options (all free, no card)

### A) Render Static Site (recommended — same dashboard as your bot)

The `render.yaml` at the repo root already includes a static-site entry. After
you push, Render's Blueprint sync will pick it up automatically — same flow as
the bot. You'll get a URL like `https://savera-pashuaahaar.onrender.com`.

### B) Cloudflare Pages (custom domain easiest)

1. Sign up at <https://pages.cloudflare.com> (free, no card)
2. **Create project** → Connect to Git → pick this repo and branch
3. **Build settings**: leave build command empty, set **output directory** to `website`
4. Deploy. You get a free `*.pages.dev` URL.
5. Optional: add your own domain in the Cloudflare Pages dashboard.

### C) GitHub Pages

1. Repo **Settings → Pages**
2. Source: branch `claude/farmer-voice-agent-InXQo`, folder `/website`
3. Save. URL appears within a minute.

### D) Netlify

1. <https://app.netlify.com/start>
2. Connect repo, set publish directory to `website`
3. Deploy.

## What to give Meta during business verification

Once the site is live:

1. **Website URL**: `https://yourdomain.com`
2. **Privacy policy URL**: `https://yourdomain.com/privacy.html`
3. **Terms URL**: `https://yourdomain.com/terms.html`
4. The business name on the website matches the Meta business portfolio name
   (`Savera Pashu Aahaar`).

That covers the main signals Meta's verification team looks for.
