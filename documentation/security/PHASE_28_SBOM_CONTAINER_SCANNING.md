# Phase 28 — SBOM generation and container vulnerability reports

## Delivered workflow

The Supply Chain Reports workflow:
1. Builds the backend and frontend container images.
2. Scans both images for HIGH and CRITICAL OS/library vulnerabilities using Trivy.
3. Generates a CycloneDX JSON source SBOM using Syft through the Anchore SBOM action.
4. Uploads the two Trivy JSON reports and source SBOM as a GitHub Actions artifact retained for 30 days.
5. Runs on relevant pushes/pull requests and weekly.

The frontend image build uses a reserved `example.invalid` API URL only for the CI artifact; it is not a production endpoint.

## Current enforcement level

The initial Trivy scan is report-only (`exit-code: 0`) and ignores vulnerabilities without a published fix. This intentionally establishes a baseline without blocking CI before the initial findings are reviewed. Do not interpret a green workflow as proof that the images contain no vulnerabilities.

## Review procedure

For each run:
- Download the `sao-finance-security-reports` artifact.
- Review HIGH/CRITICAL findings for both images, identify whether the vulnerable package is present in the final runtime image, and prioritize reachable issues.
- Update base images or pinned package versions where appropriate; rebuild and rescan.
- Document accepted risk with owner, rationale, and expiry date.
- Before production release, introduce a severity threshold and fail the release on unresolved, applicable critical/high vulnerabilities according to an approved policy.

## SBOM scope and limits

The generated CycloneDX SBOM describes source-tree dependencies detected by Syft. It is not yet a separate SBOM for each final container image, and it does not attest that an artifact was built from a reviewed commit. Image-specific SBOMs, provenance attestations, signed images, and release promotion gates remain follow-up work.

## Initial findings and remediation record

The first scan of the original images reported:
- Backend: 4 HIGH findings in the installed cryptography package.
- Frontend: 3 CRITICAL and 75 HIGH findings, primarily from the older Alpine-based NGINX runtime image.

Remediation applied:
- Raised the cryptography dependency floor to 50.0.0, beyond the fixed versions reported by the scanner.
- Replaced the archived `nginxinc/nginx-unprivileged` image source with the maintained `nginx/nginx-unprivileged` image line.
- Added an Alpine package upgrade during the frontend image build to apply current security fixes to the base image packages.

The first post-upgrade scan (run 52025595970) reported zero HIGH/CRITICAL backend findings and nine remaining HIGH BusyBox-family findings in the frontend image, with no CRITICAL findings. A further image rebuild and scan is in progress after adding the Alpine package upgrade step. Review the newest report artifact before declaring the image clean.
