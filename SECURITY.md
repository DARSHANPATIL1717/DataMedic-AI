# Security policy

DataMedic is configured for a single trusted local machine. Review the deployment checklist before making it internet-accessible. Passing the included checks does not guarantee the absence of vulnerabilities.

## Reporting a concern

Use GitHub's private vulnerability reporting feature if the repository owner has enabled it. Otherwise request a private contact in a minimal issue without sensitive details. Include the affected commit, expected and actual behavior, impact and a minimal example with synthetic data. Do not post user records, passwords, tokens, client JSON, .env contents or unredacted logs.

## What the project protects

| Area | Controls | Remaining limitations |
| --- | --- | --- |
| Accounts | Salted scrypt, password length limits, failure cooldown, Google OIDC with state, nonce and PKCE, password confirmation for account linking | No email verification, MFA for local accounts or self-service recovery |
| Sessions | Opaque random identifiers, hashed server-side lookup, one-hour expiry, HttpOnly and SameSite cookies, server revocation after logout or password change | Trusted local HTTP is allowed on loopback. Use HTTPS elsewhere. |
| API | Restricted hosts, custom request header and origin checks, no cross-origin authorization, restrictive browser response headers, generic validation errors | Non-browser API clients must keep their session cookies private |
| Tenancy | Parameterized queries, server-checked ownership for reads, mutations and file downloads, revision conflict checks | A single database role serves all tenants. No database row-level security. |
| Files | Auth before multipart processing, size and shape limits, UTF-8 checks, generated storage keys, private object network | Raw downloads retain original data. Storage and backups require access controls and disk encryption. |
| Resources | Request windows, limited parallel work, per-user dataset and revision caps, process and container limits | Per-process limits reset on restart and can group users behind a proxy. No aggregate account quota. |
| Supply chain | Pinned Python packages, npm lock, CI checks, restricted Docker context and repository checks | OS image updates and new advisories require continued review. |

## Credential rotation

Treat a secret seen in logs, tool output, screenshots, chat, a commit or a shared archive as exposed. Removing a file from a commit cannot invalidate the credential.

1. Open [Google Auth Platform clients](https://console.cloud.google.com/auth/clients) and select the **DataMedic** web client. Match the displayed suffix and creation date privately. Check which deployments use each active secret.
2. If a slot is available, create a new secret. If both slots are occupied, identify an unused credential before disabling and removing it. If neither is unused, plan a maintenance window. Never remove an unidentified credential. See [Google's client secret rotation guidance](https://support.google.com/googleapi/answer/6158849?hl=en).
3. Store the new secret in the local untracked .env file under GOOGLE_CLIENT_SECRET or in your deployment's secret manager. If retaining the older Streamlit app, update its local .streamlit/secrets.toml too. Keep the client ID and registered callback unchanged when rotating the same client.
4. Recreate the service with `docker compose up -d --force-recreate app`. Test the entire sign-in and callback. Disable the exposed secret, verify the replacement again, then remove the retired secret. Keep any downloaded client JSON private.
5. If credentials ever entered a repository, also follow [GitHub's sensitive data removal guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository). Inspect forks, caches and artifacts.

A SESSION_KEY change invalidates pending OAuth flows. Existing login sessions use database records. Revoke those separately during incident response. Coordinate database and object credential changes with their actual services. Regenerating .env alone does not change existing PostgreSQL passwords.

## Before a public deployment

- Use a dedicated Google client, an exact HTTPS APP_URL, the corresponding /oauth2callback URI and a managed secret store. Never put secrets in React environment variables.
- Keep the database and object network private. Use a restricted bucket policy, short-lived workload credentials, verified TLS, encrypted volumes and encrypted backups. Test restoration of both file objects and metadata together.
- Limit registration or set ALLOW_REGISTRATION=false after provisioning, add verified enrollment and recovery, and add proxy-level request limits, timeouts, reliable client attribution and centralized throttling. The app ignores forwarded headers.
- Use separate staging and production projects. The one-shot bootstrap service holds an administrative database credential. Restrict Docker access, since anyone with Docker administration can inspect environment variables. The app container uses a separate database login.
- Record security events without dataset contents, query strings, OAuth codes or cookies. Define retention and deletion procedures. Some object stores retain old versions even after deletion.
- Review dependencies, container images, file validation and authorization with every release. Use independent assessment before accepting sensitive datasets or exposing a shared service.

