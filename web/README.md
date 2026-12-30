# Yoshiko Flow documentation

Pelican builds the [project site](https://dixson3.github.io/yoshiko-flow/) from `content/`, the theme, and the repository’s `skills/` catalog. Work from the repository root with uv, Make and jq. Use Node.js for the workflow tests.

## Preview and validate

```sh
uv run --no-project --with-requirements web/requirements.txt make -C web devserver
```

Open <http://localhost:8000/>. Run `make -C web stopserver` to stop the preview. The preview serves navigation at `/`. The copyable installer command points to the published mirror.

```sh
uv run --no-project --with-requirements web/requirements.txt make -C web validate
uv run --no-project --with-requirements web/requirements.txt python web/scripts/check_pages.py --test
actionlint .github/workflows/web-deploy.yml .github/workflows/ci.yml
```

With dependencies cached, these checks work offline. Validation renders the catalog in a temporary directory with a fixture installer, tests local and production links, and serves the generated files under `/yoshiko-flow/`. The workflow tests exercise the trigger conditions and reject unsafe artifacts.

## Build the production artifact

```sh
export PUBLISH_URL=https://dixson3.github.io/yoshiko-flow
uv run --no-project --with-requirements web/requirements.txt make -C web publish
uv run --no-project python web/scripts/check_pages.py web/output
```

`publish` downloads the latest GitHub release manifest and stages the pinned `yf-installer.sh` as `content/extra/install.sh`. The build checks `output/install.sh` against the staged bytes. GitHub Releases supplies the binaries and self-updates. If the site is unavailable, use the [direct release installer](https://github.com/dixson3/yoshiko-flow/releases/latest/download/yf-installer.sh).

The optional `YOSHIKOFLOW_GA_MEASUREMENT_ID` is a public GA4 identifier embedded in production HTML. Leave it unset to omit analytics. See [.envrc.example](.envrc.example) and the [Pages runbook](docs/provisioning-runbook.md) for publication and recovery.
