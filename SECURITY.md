# Security policy

## Supported version

Security fixes target the latest release on the default branch.

## Reporting

Please report a suspected vulnerability privately to the repository owner before opening a public issue. Include the affected version, a minimal reproduction, impact, and any proposed mitigation.

Do not include live credentials, private trajectories, or personal data in a report.

## Runtime guidance

- Keep the sandbox network setting off
- Run containers as the included non-root user
- Do not add a general source-code execution tool
- Keep API request limits enabled
- Store external benchmark data outside the repository
- Rotate any credential that appears in a trajectory
- Treat exported procedure files as untrusted input

See `docs/threat-model.md` for the trust boundary and residual risks.
