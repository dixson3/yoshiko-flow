# GitHub Pages publication runbook

The public site lives at <https://dixson3.github.io/yoshiko-flow/>. GitHub Releases owns binaries, checksums and updates. The site mirrors the pinned release installer at `/yoshiko-flow/install.sh`.

## First publication

1. Confirm the repository is `dixson3/yoshiko-flow`, the default branch is `main`, and the latest stable release includes `dist-manifest.json` and `yf-installer.sh`. Record the tag, main SHA, current Pages settings and any known good deployment in the release log.
2. Run the [offline and production checks](../README.md) and the approved full validation tier on the candidate. Merge the verified candidate to `main` and confirm the remote SHA before enabling publication.
3. In **Settings → Pages**, select **GitHub Actions** as the source. Leave the custom domain blank. Restrict the `github-pages` environment to `main` and configure required reviewers according to repository policy. Allow the Pages actions in repository Actions settings.
4. Optionally set `YOSHIKOFLOW_GA_MEASUREMENT_ID` as an Actions secret. The browser receives this public GA4 measurement ID in the generated HTML. Never use a private credential for that setting.
5. In **Actions → Deploy web → Run workflow**, choose `main`. Check the build log for the pinned tag and successful verification. Approve the environment if prompted. Record the run URL and the deployment’s `page_url`.

## Repeat publication

A successful **Release** push run in this repository triggers **Deploy web**. For documentation changes or a retry, dispatch **Deploy web** manually on `main`. Both paths check out the exact `main` commit identified by `github.sha` and resolve the latest stable release again. Compare the deployed commit with the intended documentation revision before updating the repository homepage. Check the logged tag after overlapping releases. A failed build blocks upload and deployment. Correct the input or release asset and rerun from `main`.

```mermaid
flowchart TD
    A[Manual main dispatch] --> B[Build main]
    R[Successful Release push] --> B
    G[GitHub Releases] -->|Pinned installer| B
    B --> V[Check site and installer bytes]
    V -->|Pass| U[Upload web/output]
    U --> E[github-pages environment]
    E --> P[Deploy Pages]
```

## Verify the live site

Open the home page, [Install](https://dixson3.github.io/yoshiko-flow/install/), a skill detail page and a missing nested path. Check navigation, images, styles, canonical URLs, `robots.txt` and `sitemap.xml`. Confirm the missing path returns HTTP 404 with working links. Check the published installer against the tag recorded by the build. Replace `v0.5.0` with that tag for later releases.

```sh
(
set -eu
release_tag=v0.5.0
site=https://dixson3.github.io/yoshiko-flow
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
curl --proto '=https' --proto-redir '=https' -fsSL "$site/install.sh" -o "$scratch/pages"
curl --proto '=https' --proto-redir '=https' -fsSL "https://github.com/dixson3/yoshiko-flow/releases/download/$release_tag/yf-installer.sh" -o "$scratch/release"
cmp "$scratch/pages" "$scratch/release"
)
```

Record the result and the release tag. The comparison reads both downloads without executing them. During an outage use the [direct release download](https://github.com/dixson3/yoshiko-flow/releases/latest/download/yf-installer.sh), Homebrew or the [local build instructions](../content/pages/install.md).

## Recovery and remaining infrastructure

For a broken site, revert the offending site change through review on `main`, rerun the checks, dispatch **Deploy web** and repeat verification. A rerun resolves the current release. For an installer regression, fix the release through the release process and verify its pinned bytes before republishing. If the public artifact exposes credentials, disable publication, revoke the affected credentials and verify the corrected artifact before re-enabling Pages.

Keep a private inventory of any existing storage buckets, distributions, edge functions, certificates, DNS entries, domain registrations, roles, identity providers, repository secrets and analytics settings. Record the owner, dependencies, ongoing costs and retirement approval for each. Check for shared consumers before separately authorizing removal. Pages serves the project URL directly. GitHub controls caching and propagation.
