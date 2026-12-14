# Maintainer guide

Tasks for people with write access to Capsideo Hub.

- [Reviewing pull requests](#reviewing-pull-requests)
- [Repository settings](#repository-settings)
- [Updating the Capsideo engine](#updating-the-capsideo-engine)
- [Republishing images](#republishing-images)
- [Robot pull requests](#robot-pull-requests)
- [Issue submissions](#issue-submissions)
- [Regenerating the catalog](#regenerating-the-catalog)

---

## Reviewing pull requests

Merge only when the `pr-audit` checks pass and the [review criteria](../CONTRIBUTING.md#review-criteria)
are met. Read `build_commands`, `source` and binary URLs carefully: merging is what allows a recipe to
be built with publishing permissions. Pay particular attention to pull requests that change files
outside `recipes/` and `stacks/`, especially `.github/`.

## Repository settings

- **Branch protection on `main`:** require pull requests, the `pr-audit` checks and at least one
  approving review; disallow force pushes.
- **Actions:** set "Fork pull request workflows" to require approval for first-time contributors, and
  keep the default `GITHUB_TOKEN` permissions read-only (workflows request what they need).
- **Actions (organisation):** enable "Allow GitHub Actions to create and approve pull requests" in the
  organisation's and this repository's Actions settings; the weekly robot opens its pull request with
  `GITHUB_TOKEN`.
- **Packages:** allow public packages in the organisation (Settings → Packages → Package creation →
  Public), so images first published by `publish-release` inherit this repository's public visibility.
  `publish-release` checks that each image can be pulled anonymously; if one cannot, the run shows a
  warning with the package's settings link. Make that package public there (Danger Zone → Change
  visibility); the REST API cannot change package visibility.
- **Dependabot:** keep `.github/dependabot.yml` enabled; it proposes updates for the SHA-pinned actions.

## Updating the Capsideo engine

All four workflows that run the engine (`pr-audit`, `issue-submission`, `publish-release`, `friday-robot-sync`) install
Capsideo from the commit in `env.CAPSIDEO_REF`. To move to a new engine version:

1. Update `CAPSIDEO_REF` to the full commit SHA in **all four** workflows in one pull request.
2. In the same pull request, regenerate the files that depend on the engine:
   ```bash
   uv tool install --force "git+https://github.com/capsideo/capsideo.git@<sha>"
   capsideo schema --out-dir schema
   capsideo catalog
   capsideo docs
   capsideo lint .
   ```
   `pr-audit` fails if `schema/` does not match the engine (`capsideo schema --check`).
3. After merging, decide whether existing images need republishing (next section). Read the engine's
   changelog: changes to generated Dockerfiles only reach published images when they are rebuilt.

## Republishing images

Run the `publish-release` workflow manually (Actions → *Capsideo Hub Container Publisher* → *Run workflow*) with:

- `targets: all` to rebuild every recipe and stack, or
- a space-separated list of paths, such as `recipes/samtools/1.25/recipe.yaml stacks/qc-stack.yaml`.

Republishing pushes the same tags with new digests; users who pinned digests are not affected.
Republish everything after an engine update that fixes image content, after a security update of the
base images or the apt snapshot, or after refreshing lockfiles.

## Robot pull requests

`friday-robot-sync` opens a pull request every Friday with a recipe for the newest upstream version
of every tool the hub carries, when the hub is behind, and for tools added to Bioconda that week.
Each recipe in the pull request was locked, built and tested on linux/amd64 by the workflow; the
report lists those that failed and were left out. Before merging:

- Review each recipe as you would a contribution, particularly the test command and license. A new
  version keeps its predecessor's recipe, so check the upstream changelog for changed commands.
- Remove recipes that are not wanted before merging.

## Issue submissions

The `issue-submission` workflow builds the recipe from a *New recipe* issue without write permissions
and, if the build and test pass, opens a pull request. Review it as any other pull request, and add the
lockfile before merging.

## Regenerating the catalog

`catalog.json` and `CATALOG.md` are generated. The `publish-release` workflow regenerates and
commits them after every publication, so contributors do not need to. To regenerate them by hand
(for example after an engine update):

```bash
capsideo catalog && capsideo docs
```

## Website

The website at <https://capsideo.github.io/> is built and deployed by the `site` workflow of
[capsideo/capsideo.github.io](https://github.com/capsideo/capsideo.github.io), not here, and is not
committed anywhere. Every hour that workflow compares this repository's `main` commit and latest
successful `publish-release` run with the build id the live site carries (`/build-id.txt`) and
rebuilds when they differ, using the engine pinned by `CAPSIDEO_REF` in `publish-release.yaml`. It
needs no credential. To publish at once, after a merge or a publication:

```bash
gh workflow run site.yaml -R capsideo/capsideo.github.io
```

The `pages` workflow of this repository deploys only a redirect from the old address,
`https://capsideo.github.io/hub/<path>`, to `https://capsideo.github.io/<path>` (Pages source:
**GitHub Actions**). To preview locally:

```bash
capsideo site --hub . --out _site --resolve-digests
python3 -m http.server -d _site 8000
```
