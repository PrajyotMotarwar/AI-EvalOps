# AI EvalOps — Security Architecture & Controls

- **Authentication**: Argon2 password hashing (`argon2-cffi`), HS256 JWT access tokens, SHA-256 hashed refresh tokens with rotation and revocation.
- **Credential Encryption**: Provider API keys are encrypted at rest using Fernet (`CREDENTIAL_ENCRYPTION_KEY`) and are never returned by API responses.
- **Workspace Isolation**: Every tenant-scoped PostgreSQL table, Upstash Vector namespace (`ws_<workspace>_kb_<kb>`), and local upload directory enforces `workspace_id`.
- **Template & Prompt Safety**: Prompt templates execute inside `jinja2.sandbox.SandboxedEnvironment` with `StrictUndefined`; LLM-as-a-Judge wraps evaluated responses in `<UNTRUSTED_RESPONSE>` delimiters.
- **SSRF & Secret Protection**: Webhook URLs reject localhost/private/link-local/reserved IPs; logging filters redact bearer tokens, API keys, and passwords; `.env` is excluded via `.gitignore` and `.dockerignore`.
- **Rate Limiting & Headers**: Sliding-window rate limiting and security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`) are enforced on all responses.
