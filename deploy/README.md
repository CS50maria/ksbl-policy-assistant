# Deploying to Streamlit Community Cloud (free)

1. Sign in at https://share.streamlit.io with the GitHub account that owns
   the repository (deploying needs admin rights on it), or fork the
   repository and use the fork.
2. **Create app** → deploy from GitHub:
   - Branch: `main`
   - Main file path: `deploy/streamlit_app.py`
3. **Advanced settings** → Python **3.13**, and paste these secrets with your
   own values:

   ```toml
   JWT_SECRET_KEY = "a long random string, not the one from your laptop"
   GROQ_API_KEY = "your Groq key"

   [accounts.admin]
   name = "Admin"
   email = "admin@example.com"
   password = "a new password, at least 8 characters"

   [accounts.student]
   name = "Demo Student"
   email = "student@example.com"
   password = "another password"

   [accounts.faculty]
   name = "Demo Faculty"
   email = "faculty@example.com"
   password = "another password"
   ```

4. **Deploy**. The first start takes a few minutes.

## How it differs from the local version

- The FastAPI backend runs inside the Streamlit process and is not reachable
  from the internet; visitors only see the website, over HTTPS.
- Only the Groq models are available. There is no Ollama fallback.
- The same MiniLM embedding model runs on ONNX instead of PyTorch, to save
  memory.
- Storage is temporary. After a restart the sample policies and the accounts
  in the secrets are created again; other sign-ups, chats, logs and uploads
  are lost. The app also sleeps after 12 hours without visitors, and anyone
  can wake it from its page.
- Use it with the sample policies only, not with real personal data.
