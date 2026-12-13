# How to Get Your API Keys

This guide tells you exactly where to sign up for each key, what's free, and what costs money.

---

## ✅ REQUIRED KEYS (system won't work without these)

### 1. ANTHROPIC_API_KEY — LLM (Claude)
- **Sign up:** https://console.anthropic.com
- **Free trial:** $5 free credits on signup
- **Cost:** ~$0.003 per analysis (Claude Sonnet 4.6)
- **Steps:**
  1. Go to https://console.anthropic.com
  2. Sign up with email
  3. Go to API Keys → Create Key
  4. Copy key starting with `sk-ant-...`

---

### 2. OPENAI_API_KEY — Embeddings (even if using Claude as LLM)
- **Sign up:** https://platform.openai.com/signup
- **Free trial:** $5 free credits
- **Cost:** ~$0.0001 per 1K tokens (very cheap for embeddings)
- **Steps:**
  1. Go to https://platform.openai.com/api-keys
  2. Create new secret key
  3. Copy key starting with `sk-...`

---

### 3. TAVILY_API_KEY — Web Search
- **Sign up:** https://app.tavily.com
- **Free tier:** 1,000 searches/month FREE
- **Cost:** $0.01 per search beyond free tier
- **Steps:**
  1. Go to https://app.tavily.com
  2. Sign up with GitHub or email
  3. API key shown on dashboard immediately
  4. Copy key starting with `tvly-...`

---

### 4. PINECONE_API_KEY — Vector Database
- **Sign up:** https://app.pinecone.io
- **Free tier:** 1 index, 100K vectors FREE (more than enough to start)
- **Steps:**
  1. Go to https://app.pinecone.io
  2. Sign up with Google or email
  3. Create a new project
  4. Go to API Keys → Copy the default key
  5. Note your Environment (e.g. us-east-1)

---

## 🟡 OPTIONAL KEYS (adds more data sources — recommended)

### 5. NEWSAPI_KEY — News Articles
- **Sign up:** https://newsapi.org/register
- **Free tier:** 100 requests/day, last 30 days of news
- **Steps:**
  1. Go to https://newsapi.org/register
  2. Sign up (free for developers)
  3. API key shown immediately after registration

---

### 6. TWITTER_BEARER_TOKEN — Twitter/X Social Data
- **Sign up:** https://developer.twitter.com/en/portal/dashboard
- **Free tier:** Basic access — 1 app, 500K tweets/month read
- **Steps:**
  1. Go to https://developer.twitter.com
  2. Sign in with your Twitter account
  3. Create a new app (Project → App)
  4. Go to Keys and Tokens → Bearer Token → Generate
  5. Copy the Bearer Token

---

### 7. CRUNCHBASE_API_KEY — Funding & Startup Data
- **Sign up:** https://data.crunchbase.com/docs/using-the-api
- **Free trial:** 200 API calls free
- **Cost:** $29/month for Basic plan
- **Steps:**
  1. Go to https://www.crunchbase.com/settings/api
  2. Sign in or create account
  3. Subscribe to Basic API access
  4. Copy your user key

---

## 📢 DELIVERY KEYS (optional — for Slack/email alerts)

### 8. SLACK_WEBHOOK_URL — Slack Notifications
- **Free:** Yes, completely free
- **Steps:**
  1. Go to https://api.slack.com/apps
  2. Create New App → From Scratch
  3. Add feature: Incoming Webhooks → Activate
  4. Add New Webhook to Workspace → Choose channel
  5. Copy Webhook URL starting with `https://hooks.slack.com/...`

---

### 9. SENDGRID_API_KEY — Email Reports
- **Sign up:** https://signup.sendgrid.com
- **Free tier:** 100 emails/day FREE forever
- **Steps:**
  1. Go to https://app.sendgrid.com/settings/api_keys
  2. Create API Key → Full Access
  3. Copy key starting with `SG....`

---

## 📊 OBSERVABILITY KEYS (optional — for monitoring)

### 10. LANGCHAIN_API_KEY — LangSmith Tracing
- **Sign up:** https://smith.langchain.com
- **Free tier:** Generous free tier for developers
- **Steps:**
  1. Go to https://smith.langchain.com
  2. Sign up with GitHub
  3. Go to Settings → API Keys → Create API Key
  4. Set LANGCHAIN_TRACING_V2=true in .env

---

### 11. SENTRY_DSN — Error Tracking
- **Sign up:** https://sentry.io/signup/
- **Free tier:** 5K errors/month FREE
- **Steps:**
  1. Create account at https://sentry.io
  2. Create new project → Python → FastAPI
  3. Copy the DSN URL from setup instructions

---

## Minimum to get started (copy these 4 keys into .env)

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
TAVILY_API_KEY=tvly-...
PINECONE_API_KEY=...
```

Everything else is optional and adds more data sources.
