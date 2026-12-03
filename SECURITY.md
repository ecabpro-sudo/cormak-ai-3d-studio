# Security

Report security issues privately to support@cormak.app with “Blender security” in the subject. Give the extension and Blender versions and a minimal example you can share. Remove tokens, signed URLs, private prompts and personal data.

The extension starts an isolated local process for HTTPS and PKCE. The temporary callback binds to `127.0.0.1` on a random port and checks its path, host and state. OAuth access and refresh tokens live in memory unless the user opts into macOS Keychain. Sign Out revokes the grant. The Cormak MCP connections page also supports revocation.

The extension checks Blender’s online setting before making requests. It uploads only supported references chosen for the current operation after showing the provider and credit reservation. Downloads accept Cormak’s signed storage URLs and validate media before import. GLB files with external file or network references are rejected. The extension uses only native import operators and bounded data. There is no optional extension telemetry.

See the [integration privacy notice](https://cormak.app/integrations/blender/privacy).
