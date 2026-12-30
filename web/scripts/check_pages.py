"""REQ-WEB-001: enforce the Pages artifact boundary and exercise the deployment gate."""

import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[2]
CREDENTIAL = re.compile(
    rb"(?:-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|(?:AKIA|ASIA)[A-Z0-9]{16}|"
    rb"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,}|"
    rb"(?:AWS_SECRET_ACCESS_KEY|GITHUB_TOKEN)\s*=\s*['\"]?[A-Za-z0-9+/=_-]{20,})"
)


def verify(root):
    if (
        root.is_symlink()
        or not (root / "index.html").is_file()
        or not (root / "index.html").stat().st_size
    ):
        raise ValueError("Missing site root index.html")
    for path in root.rglob("*"):
        if (
            path.is_symlink()
            or path.name.startswith(".")
            or path.name.upper() == "CNAME"
        ):
            raise ValueError(f"Forbidden Pages path: {path}")
        if path.is_dir():
            continue
        if (
            not path.is_file()
            or path.stat().st_nlink != 1
            or CREDENTIAL.search(path.read_bytes())
        ):
            raise ValueError(f"Unsafe file or credential in {path}")


def test_workflow():
    import yaml

    workflow = yaml.safe_load((REPO / ".github/workflows/web-deploy.yml").read_text())
    assert workflow[True] == {
        "workflow_dispatch": None,
        "workflow_run": {"workflows": ["Release"], "types": ["completed"]},
    }
    assert workflow["permissions"] == {}
    assert workflow["concurrency"]["cancel-in-progress"] is False
    build = workflow["jobs"]["build"]
    deploy = workflow["jobs"]["deploy"]
    assert set(workflow["jobs"]) == {"build", "deploy"}
    assert build["permissions"] == {"contents": "read", "pages": "read"}
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert deploy["needs"] == "build" and "if" not in deploy
    assert deploy["environment"] == {
        "name": "github-pages",
        "url": "${{ steps.deployment.outputs.page_url }}",
    }
    assert deploy["steps"] == [{"uses": "actions/deploy-pages@v5", "id": "deployment"}]
    checkout = build["steps"][0]
    assert checkout["with"] == {"ref": "${{ github.sha }}", "persist-credentials": False}
    publish, upload = build["steps"][-2:]
    assert publish["env"]["PUBLISH_URL"] == "${{ steps.pages.outputs.base_url }}"
    assert "make -C web publish" in publish["run"]
    assert (
        publish["run"].rstrip().endswith("python web/scripts/check_pages.py web/output")
    )
    assert "continue-on-error" not in publish and "if" not in upload
    assert upload == {
        "uses": "actions/upload-pages-artifact@v5",
        "with": {"path": "web/output"},
    }
    # The gate uses only equality, property access and boolean operators shared with JS.
    repo = "dixson3/yoshiko-flow"
    cases = []
    for event, trigger, conclusion, owner, branch, expected in [
        ("workflow_dispatch", "", "", repo, "main", True),
        ("workflow_dispatch", "", "", repo, "topic", False),
        ("workflow_run", "push", "success", repo, "main", True),
        ("workflow_run", "pull_request", "success", repo, "main", False),
        ("workflow_run", "push", "failure", repo, "main", False),
        ("workflow_run", "push", "cancelled", repo, "main", False),
        ("workflow_run", "push", "success", "fork/repo", "main", False),
        ("pull_request", "", "", repo, "main", False),
    ]:
        run = {
            "head_repository": {"full_name": owner},
            "event": trigger,
            "conclusion": conclusion,
        }
        context = {
            "repository": repo,
            "ref": "refs/heads/" + branch,
            "event_name": event,
            "event": {"workflow_run": run} if trigger else {},
        }
        cases.append([context, expected])
    script = (
        "for (const [github, expected] of "
        + json.dumps(cases)
        + ") { if (("
        + build["if"]
        + ") !== expected) throw Error(JSON.stringify(github)); }"
    )
    subprocess.run(["node", "-e", script], check=True)


def test_artifact():
    with TemporaryDirectory(dir=REPO / "web") as tmp:
        root = Path(tmp)
        index = root / "index.html"
        for name, data in [
            ("nested/index.html", b"wrong root"),
            ("CNAME", b"example.org"),
            (".env", b"private"),
            ("index.html", b"ghp_" + b"x" * 36),
        ]:
            bad = root / name
            bad.parent.mkdir(exist_ok=True)
            bad.write_bytes(data)
            try:
                verify(root)
            except ValueError:
                pass
            else:
                raise AssertionError(name)
            bad.unlink()
            index.write_bytes(b"<html>G-TEST12345</html>")
            verify(root)


if __name__ == "__main__":
    if sys.argv[1] == "--test":
        if not __debug__:
            raise RuntimeError("Workflow tests require assertions")
        test_workflow()
        test_artifact()
    else:
        verify(Path(sys.argv[1]))
