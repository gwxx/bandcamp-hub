# 0006. Bandcamp Session Cookie Authentication via OS Credential Manager

Personal Bandcamp Feed synchronization authenticates using a user-supplied browser `identity` session cookie stored exclusively in the operating system credential manager (`keyring`: Windows Credential Manager / macOS Keychain), rather than username/password login or `.auth/` file storage. Bandcamp provides no public OAuth or personal feed API and protects web login forms with CAPTCHA/2FA, while storing raw session cookies on disk inside `.auth/` or SQLite would expose active account sessions if the project folder were leaked.

## Considered Options

- **Direct username/password login automation**: Rejected because Bandcamp login forms enforce reCAPTCHA/2FA challenges that break headless HTTP clients, and handling user passwords introduces unnecessary credential liability.
- **Plaintext or self-keyed encrypted file under `.auth/` (mirroring Gmail `token.json`)**: Rejected because plaintext violates secret-at-rest requirements, and co-locating a symmetric decryption key on the same local filesystem provides no protection against folder exfiltration unless that key itself lives in the OS keychain.

## Consequences

- Input handling extracts only the `identity` token (supporting raw cookie values, `Cookie:` headers, or `Copy as cURL` snippets), validates it immediately against Bandcamp's `collection_summary` endpoint to resolve `fan_id`, and never logs the token.
- Same-machine side-by-side folder upgrades automatically retain Bandcamp credentials via the OS credential store, whereas migrating to a new machine requires pasting a fresh `identity` cookie once.
- Database reset (`RESET`) preserves the OS keychain entry alongside Gmail OAuth state; revoking Bandcamp access uses an explicit disconnect action in Settings.
