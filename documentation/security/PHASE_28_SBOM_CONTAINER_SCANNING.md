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
