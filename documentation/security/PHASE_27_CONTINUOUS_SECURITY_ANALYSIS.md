# Phase 27 — Continuous security analysis and dependency hygiene

## Delivered automation

### CodeQL

The CodeQL workflow analyzes:
- Python backend code.
- JavaScript/TypeScript frontend code.

It runs on relevant pushes and pull requests targeting main/develop and on a weekly schedule. The workflow requests the extended security query suite and uploads SARIF results to GitHub code scanning.

### Dependabot

Weekly dependency update checks are configured for:
- Python packages in backend.
- npm packages in frontend.
- GitHub Actions used by workflows.
- Docker base images.

Dependabot opens reviewable pull requests with labels and a bounded number of concurrent updates. No dependency update is automatically merged.

## Repository settings and operator actions

- Confirm GitHub code scanning is available/enabled for the repository. Public repositories generally have code scanning available; private-repository eligibility depends on the GitHub plan and repository settings.
- Review CodeQL alerts, triage false positives, and remediate confirmed vulnerabilities before release.
- Review Dependabot PR changelogs and compatibility notes; run the full backend/frontend CI before merging.
- Pin third-party GitHub Actions to reviewed full commit SHAs as a separate supply-chain hardening task.
- Consider adding a software bill of materials (SBOM), container vulnerability scanning, and signed release artifacts before production rollout.

## Limits

CodeQL is static analysis, not penetration testing, runtime monitoring, or a guarantee of vulnerability-free software. Dependabot only proposes updates; it does not prove that dependencies are safe or that an update is compatible. No external security assessment has been performed by this phase.
