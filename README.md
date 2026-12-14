# Capsideo Hub

**Community recipes and published images for [Capsideo](https://github.com/capsideo/capsideo):
reproducible, hardened, signed multi-architecture containers for bioinformatics tools.**
Developed at LaBiOmicS, Universidade de Mogi das Cruzes (UMC), Brazil.

[![PR audit](https://github.com/capsideo/hub/actions/workflows/pr-audit.yaml/badge.svg)](https://github.com/capsideo/hub/actions/workflows/pr-audit.yaml)
[![Publish](https://github.com/capsideo/hub/actions/workflows/publish-release.yaml/badge.svg)](https://github.com/capsideo/hub/actions/workflows/publish-release.yaml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

This repository holds the recipes (`recipes/<tool>/<version>/`), multi-tool stacks (`stacks/`), their
lockfiles, and the pipeline that builds, tests, signs and publishes every image to
`ghcr.io/capsideo`.

- **Browse the tools:** the [hub website](https://capsideo.github.io/) has a searchable
  catalogue and one page per image (digest, locked closure, usage, verification); also
  [CATALOG.md](CATALOG.md) and the machine-readable [catalog.json](catalog.json).
- **Guides:** [using the images](https://capsideo.github.io/guide/using/index.html) and
  [submitting a tool](https://capsideo.github.io/guide/contributing/index.html).
- **Add a tool or version:** [CONTRIBUTING.md](CONTRIBUTING.md).
- **Report a security issue:** [SECURITY.md](SECURITY.md).

---

## Contents

- [Using the images](#using-the-images)
- [What every image provides](#what-every-image-provides)
- [Verifying an image](#verifying-an-image)
- [How publishing works](#how-publishing-works)
- [Upstream robot](#upstream-robot)
- [Repository layout](#repository-layout)

---

## Using the images

```bash
docker run --rm ghcr.io/capsideo/samtools:1.25 samtools --version
apptainer exec docker://ghcr.io/capsideo/samtools:1.25 samtools --version
```

Images are tagged with the tool version, and stacks with the stack version:

```
ghcr.io/capsideo/<tool>:<version>
ghcr.io/capsideo/<stack>:<version>
```

Nextflow:

```groovy
process {
    withName: 'SAMTOOLS_.*' {
        container = 'ghcr.io/capsideo/samtools:1.25'
    }
}
```

Snakemake:

```python
rule sort:
    container: "docker://ghcr.io/capsideo/samtools:1.25"
    shell: "samtools sort -o {output} {input}"
```

Ready-made modules, rules and configurations can be generated with the Capsideo CLI
(`capsideo export nextflow samtools@1.25`); see Capsideo's
[workflow integration guide](https://github.com/capsideo/capsideo/blob/main/docs/workflow-integration.md).
For reproducible pipelines, reference images by digest (`…/samtools@sha256:…`).

## What every image provides

- `linux/amd64` and, when the recipe supports it, `linux/arm64`, under one multi-architecture tag.
- A numeric non-root user (`1000:1000`), `tini` as PID 1 and read-only tool directories.
- The complete dependency closure pinned by lockfile; base images and Debian packages pinned by digest
  and snapshot date.
- Embedded metadata in `/etc/capsideo/`: the recipe, the lockfile, an SPDX SBOM, RO-Crate metadata, a
  Nextflow module and a Snakemake rule.
- A Cosign signature, an SBOM attestation and SLSA build provenance.
- A test run on native amd64 and arm64 machines after publication.

Details: Capsideo's [image design](https://github.com/capsideo/capsideo/blob/main/docs/image-design.md)
and [reproducibility](https://github.com/capsideo/capsideo/blob/main/docs/reproducibility.md) guides.

## Verifying an image

```bash
IMAGE=ghcr.io/capsideo/samtools:1.25

cosign verify "$IMAGE" \
  --certificate-identity-regexp '^https://github.com/capsideo/hub/\.github/workflows/publish-release\.yaml@' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com

gh attestation verify "oci://$IMAGE" --repo capsideo/hub
```

SBOM attestations, vulnerability scanning and admission control are covered in Capsideo's
[security guide](https://github.com/capsideo/capsideo/blob/main/docs/security.md#verifying-a-published-image).

## How publishing works

| Step | Workflow | Permissions |
| :--- | :--- | :--- |
| A pull request adds or changes a recipe or stack | `pr-audit`: schema check, `capsideo lint`, build and test of each changed file | read-only |
| A recipe is submitted as an issue (form *New recipe*) | `issue-submission`: the recipe is built and tested without write access; if it passes, a pull request is opened | the build job is read-only |
| A maintainer reviews and merges | | |
| The merge reaches `main` | `publish-release`: build for every platform, test, push, sign, attest, then pull and test on native amd64 and arm64 runners | `packages: write`, `id-token: write` |

The workflows install the Capsideo engine from a fixed commit (`CAPSIDEO_REF`). Maintainer tasks are
described in [docs/maintainers.md](docs/maintainers.md).

## Upstream robot

The hub carries the bioinformatics tools that [nf-core/modules](https://github.com/nf-core/modules)
installs: the Bioconda packages its modules use (about 830, leaving out R, Bioconductor and Perl
libraries), each in its newest version. Every day at 03:00 UTC the `robot` workflow:

1. proposes the newest upstream version of every tool in the hub (Bioconda, or PyPI for tools built
   from PyPI) and, up to the daily limit, tools of the nf-core list not yet in the hub, most used first;
2. writes a recipe for each (a new version starts from the tool's newest recipe; a new tool's test is
   the command nf-core uses to record its version, and the image must print that version), and locks it;
3. builds and tests each image on native amd64 and arm64 runners (when a tool prints its version
   unlike its package, as plink 1.90 prints `1.9.0`, the test is kept without the version comparison,
   requiring the program to exist and run);
4. commits to `main` the recipes that pass on amd64 (amd64 only when they fail on arm64) and starts
   `publish-release` for them.

Tool versions that fail are listed in [`robot/rejected.tsv`](robot/rejected.tsv) with the reason and
are not retried until upstream releases a newer version. Existing recipes are never modified by the
robot: older versions stay available.

The same check can be run locally:

```bash
capsideo bot check --days 7 --limit 10                       # list candidates
capsideo bot sync --days 7 --limit 10 --recipes-dir recipes  # write recipes
```

## Repository layout

```
recipes/<tool>/<version>/recipe.yaml       recipe
recipes/<tool>/<version>/pixi.lock         lockfile (pixi-conda)
recipes/<tool>/<version>/requirements.lock lockfile (uv-pypi)
stacks/<stack>.yaml                        stack, with <stack>.pixi.lock / <stack>.requirements.lock
schema/                                    JSON Schema of the recipe and stack formats
catalog.json, CATALOG.md                   generated catalog (the website is built by CI, not committed)
.github/workflows/                         CI and publishing
```

## Origin

Capsideo and Capsideo Hub are developed at [LaBiOmicS](https://github.com/LaBiOmicS), Universidade de Mogi das
Cruzes (UMC), Brazil.

## License

Recipes and workflows in this repository are licensed under the [MIT License](LICENSE). Each packaged
tool keeps its own license, recorded in its recipe and in the image labels.
