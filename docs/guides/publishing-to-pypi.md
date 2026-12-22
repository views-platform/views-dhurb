# Publishing views-dhurb to PyPI

How to release a new version of views-dhurb. Every release goes to **TestPyPI first**, is
checked there, and only then goes to **real PyPI**. Follow the steps in order. The commands can
be copied as they are; replace `X.Y.Z` with the version.

**Why it is published at all.** Models in views-models declare `views-dhurb` in their
`requirements.txt`. A model can only be installed from a fresh clone (on a pod, in CI) if that
version is on PyPI.

**Two facts to know first.**

- **A version can be published only once.** Once `X.Y.Z` is on PyPI or TestPyPI it can never be
  uploaded again or deleted (only "yanked"). A mistake costs a version number. The rehearsal in
  step 3 exists so that mistakes happen on a throwaway version.
- **A tag is not a release.** The workflow starts when a GitHub *Release* is published. Pushing a
  `vX.Y.Z` tag alone publishes nothing, while looking as if it had.

---

## The steps at a glance

| # | Step | Who | Reaches |
|---|---|---|---|
| 0 | One-time setup: two pending publishers | maintainer | — |
| 1 | Set the version on a branch, merge into `development` | anyone | — |
| 2 | Merge `development` into `main` | maintainer's OK | — |
| 3 | **Rehearse:** publish a throwaway `X.Y.Z.devN` to TestPyPI and check it | anyone | TestPyPI only |
| 4 | **Release:** publish the GitHub Release `vX.Y.Z` | maintainer's OK | TestPyPI, then PyPI |
| 5 | Check the real PyPI package in a clean environment | anyone | — |
| 6 | Merge `main` back into `development` | anyone | — |
| 7 | Tell views-models the new version | anyone | — |

> **How 0.1.0 was published (2026-12-22).** Not with this workflow: the maintainer uploaded the
> files by hand with API tokens (`uvx twine upload --repository testpypi dist/*`, then
> `uvx twine upload dist/*`), built from `main` commit 968c564 (tag `v0.1.0`). The files on
> TestPyPI and PyPI were checked to be byte-identical to the build, and the installed wheel passed
> `.github/scripts/wheel_contract.py`. No publisher is registered yet, so step 0 is still open:
> because the project now exists, the entry is added under the project's own settings (Manage →
> Publishing) instead of as a pending publisher. Tracked in issue #80.

---

## 0. One-time setup: two pending publishers (before the first release only)

This repository stores **no API token**. PyPI and TestPyPI use *Trusted Publishing*: each site
trusts one named workflow in one named repository, and gives it a short-lived credential when it
runs. Nothing secret is stored, so nothing can leak.

TestPyPI and PyPI are **separate services with separate accounts**. Register on both. While the
project does not exist yet on a site, the entry is called a *pending publisher*; the first upload
creates the project.

| Site | Page |
|---|---|
| TestPyPI | <https://test.pypi.org/manage/account/publishing/> |
| PyPI | <https://pypi.org/manage/account/publishing/> |

On both, choose **Add a new pending publisher → GitHub** and enter:

```
PyPI Project Name:  views-dhurb
Owner:              views-platform
Repository name:    views-dhurb
Workflow name:      publish_package.yml
Environment name:   (leave blank)
```

If the TestPyPI entry is missing, the workflow fails at its first upload, and nothing reaches real
PyPI. If the PyPI entry is missing, it fails at the last step, after TestPyPI succeeded. Both
failures are safe.

---

## 1. Set the version

On a branch from `development`, set `version` under `[project]` in `pyproject.toml`, open a pull
request into `development`, and merge it when CI is green.

```bash
git checkout development && git pull --ff-only
git checkout -b release/vX.Y.Z
# edit pyproject.toml: version = "X.Y.Z"
git commit -am "release: vX.Y.Z"
git push -u origin release/vX.Y.Z
gh pr create --base development --title "release: vX.Y.Z" --body "Version bump for vX.Y.Z."
gh workflow run run_tests.yml --ref release/vX.Y.Z   # CI does not start by itself (issue #3)
```

CI's `build` job already installs the built wheel into a fresh environment and runs
`.github/scripts/wheel_contract.py` on it, the same check step 4 runs on the TestPyPI wheel.

See [Versioning](#versioning) for which number to choose.

## 2. Merge `development` into `main`

Needs the maintainer's OK. Merge with a **merge commit**, never squash: a squash rewrites the
commits, and `main` would no longer contain the history that `development` has.

```bash
gh pr create --base main --head development --title "release: vX.Y.Z"
gh workflow run run_tests.yml --ref development
# after CI is green and the maintainer agrees:
gh pr merge <number> --merge
```

## 3. Rehearse on TestPyPI

Run the publish workflow by hand from `main`. A manual run is **always** a rehearsal: it uploads
`X.Y.Z.devN` (N is the run number), never `X.Y.Z`, and it stops before real PyPI. There is no
option to make it go further.

```bash
gh workflow run publish_package.yml --ref main
gh run list --workflow=publish_package.yml --limit 1    # note the run id
gh run watch <run-id> --exit-status
```

The run must end green, at the step *Manual run — stopping before real PyPI*. On the way it has:

1. built the wheel and checked its metadata (`twine check`);
2. uploaded it to TestPyPI;
3. downloaded it back from TestPyPI and checked it is **byte-identical** to the wheel it built;
4. installed it into a fresh environment, with its dependencies taken from **real** PyPI;
5. run `.github/scripts/wheel_contract.py`: the version, the licence, every module imported from the
   installed wheel (not from a source tree), and a small fit and forecast.

Then check it yourself:

- Open <https://test.pypi.org/project/views-dhurb/>. The `X.Y.Z.devN` version is listed, the README
  shows correctly (with the credit at the top), and the licence is MIT.
- Install it on your own machine the same safe way, and run the same check:

```bash
v=X.Y.Z.devN
rm -rf /tmp/dhurb-test && mkdir /tmp/dhurb-test
uvx --python 3.11 pip download --no-deps --index-url https://test.pypi.org/simple/ \
  --dest /tmp/dhurb-test/wheel "views-dhurb==$v"
uv venv /tmp/dhurb-test/env --python 3.11
uv pip install --python /tmp/dhurb-test/env/bin/python /tmp/dhurb-test/wheel/*.whl
/tmp/dhurb-test/env/bin/python -I .github/scripts/wheel_contract.py --version "$v"
```

⛔ **Do not go to step 4 until the rehearsal is green.** A failed Release fails in public, and it
may cost a version number.

Why the install is done in two parts: TestPyPI does not host our dependencies (numpy, xgboost,
views-frames, …), and anyone can upload a package under those names there. So only the
views-dhurb wheel comes from TestPyPI (`--no-deps`); everything else comes from real PyPI.

Why `-I`: without it, Python may import `views_dhurb` from the current folder. Run from the
repository root, that would check the source tree instead of the published wheel, and pass. The
contract script also refuses any module that was not imported from the installed wheel.

## 4. Release

Needs the maintainer's OK. Publish a GitHub Release from `main` with tag `vX.Y.Z`:

```bash
git checkout main && git pull --ff-only
gh release create vX.Y.Z --target main --title "views-dhurb X.Y.Z" --notes "What changed, in plain words."
gh run list --workflow=publish_package.yml --limit 1
gh run watch <run-id> --exit-status
```

The workflow then runs, in this order, and stops at the first failure:

| Check | Protects against |
|---|---|
| tag `vX.Y.Z` equals the `pyproject.toml` version | releasing `v0.2.0` from a tree that says `0.1.0` |
| version is newer than the one on PyPI | releasing a version twice, or going backwards |
| build and `twine check` | a broken wheel, or a README PyPI cannot show |
| upload `X.Y.Z` to TestPyPI | an upload problem showing up on the real index |
| download back, byte-identical | checking a different file from the one that will be published |
| install with dependencies from real PyPI | a wheel that uploads but cannot be installed |
| `wheel_contract.py` (imports, fit, forecast) | a wheel with correct metadata but missing or broken code |
| upload `X.Y.Z` to PyPI | — |

The real version goes to TestPyPI too, so the exact file that reaches PyPI was checked on TestPyPI
first.

## 5. Check the real package

A green workflow is not enough: install the published version from **real PyPI** into a clean
environment and run the contract again.

```bash
v=X.Y.Z
rm -rf /tmp/dhurb-pypi && uv venv /tmp/dhurb-pypi --python 3.11
uv pip install --python /tmp/dhurb-pypi/bin/python --no-cache "views-dhurb==$v"
/tmp/dhurb-pypi/bin/python -I .github/scripts/wheel_contract.py --version "$v"
```

Also open <https://pypi.org/project/views-dhurb/> and check the version, the README and the
licence.

## 6. Merge `main` back into `development`

Step 2's merge commit exists on `main` only. Merge it back, so `main` stays part of
`development`'s history. Use a merge commit, never squash.

```bash
gh pr create --base development --head main --title "chore: merge main back into development after vX.Y.Z"
gh pr merge <number> --merge
```

## 7. Tell views-models

Tell the views-models session which version is out. Its models declare a range, not one exact
version (its tests require a range). For a `0.x` version, the range stops before the next minor
version, because under semantic versioning `0.2.0` may break what `0.1.0` did:

```
views-dhurb>=0.1.0,<0.2.0
```

---

## Versioning

Semantic versioning, `MAJOR.MINOR.PATCH`.

- While the version starts with `0.`, any minor bump (`0.1` to `0.2`) may break things: a change to
  the configuration keys, the artifact format or the output. A patch bump (`0.1.0` to `0.1.1`)
  changes nothing a user relies on.
- Before releasing a breaking `0.(Y+1).0`, make sure the views-models pins are raised in the same
  window.
- `1.0.0` waits until Dhurb has run on real data and its public interface is settled.

## Troubleshooting

| What you see | Cause and fix |
|---|---|
| The workflow did not run | A tag was pushed but no Release was published, or the Release is a draft. Publish the Release. |
| `Trusted publishing exchange failure` | The pending publisher is missing on that site, or a field differs (owner, repository, workflow file name). Check both sites; they are set up separately. |
| `File already exists` on PyPI | That version is already published. Bump the version and release again. |
| `File already exists` on TestPyPI | A different file was uploaded under that name before. Do not retry: bump the version. (A byte-identical file is skipped, so a plain re-run does not cause this.) |
| Download from TestPyPI fails 5 times | Open <https://test.pypi.org/simple/views-dhurb/>. If the file is there, the index was slow: re-run the workflow. If not, the upload did not happen. |
| `the wheel on TestPyPI is not the wheel built here` | TestPyPI holds a different file under this version. Bump the version. |
| `wheel contract FAILED: … imported from …` | Something imported the source tree instead of the wheel. Run with `-I`, from a fresh environment. |
| The version guard fails | `pyproject.toml` says a version that is not newer than PyPI's. Bump it. |

---

## Provenance

- Written 2026-12-05. The workflow is modelled on views-hydranet's `publish_package.yml` and its
  guide (TestPyPI inside the workflow, `.devN` rehearsals, the guards). The other views-platform
  repos (views-baseline, views-datafactory, views-frames, views-reporting) treat TestPyPI as an
  optional manual step.
- Added here: the wheel is downloaded back from TestPyPI and compared byte for byte with the built
  one, then installed **with** its dependencies from real PyPI, and the contract runs a small fit
  and forecast.
- **Not yet used for a real release.** Update this line after the first one (planned: `0.1.0`).
