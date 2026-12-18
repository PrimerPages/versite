# versite

Versite manages versioned documentation for any static site generator. Build
your site with MkDocs, Jekyll, or another tool, then use versite to publish
versions, manage aliases, and choose a default version.

Each version has its own directory in a Git deployment branch, so older
versions stay available at their existing URLs. Versite manages the built files,
redirects, and version metadata independently of your build tool.

For an existing mike deployment, see
[Migrate from mike to versite](MIGRATING.md).
For building a version selector, see [Theme integration](THEMING.md).

## Install versite

You need Python 3.10 or later and Git. Install versite from this repository:

```bash
python -m pip install "git+https://github.com/PrimerPages/versite.git"
versite --help
```

## Deploy a version

Run these commands from your site's Git repository. The repository must have
at least one commit and an `origin` remote configured for your deployment
repository.

1. Build your site into a directory such as `dist/site`. Configure your site
   generator to use the version's URL path. For example, version `1.0` hosted at
   `https://example.com/project/1.0/` needs a base path of `/project/1.0`.
2. Deploy the built files and assign the `latest` alias:

   ```bash
   versite deploy 1.0 latest --site-dir dist/site --push
   ```

3. Set the root URL to redirect to `latest`:

   ```bash
   versite set-default latest --push
   ```

By default, versite stores the site in the `gh-pages` branch. Version `1.0` is
available under `1.0/`, and `latest/` redirects to that version. Deploying a new
version preserves the existing versions. Redeploying a version refreshes all
aliases attached to it, even if you omit those aliases from the command.

If the deployment directory has no `index.html`, versite creates a default
redirect to the first alias you pass, or to the version if you pass no aliases.
Later deployments preserve that redirect. Use `set-default` to change it.

To set a display title and properties while deploying, use `--title` and the
`--prop-*` options:

```bash
versite deploy 1.0 latest --site-dir dist/site \
  --title "Version 1.0" \
  --prop-set hidden=false \
  --prop-set-string channel=stable \
  --push
```

Versite commits the content, aliases, title, and properties together. Omit the
metadata options to preserve a version's existing title and properties. New
versions use their version identifier as the title and start with no properties.

To deploy locally without publishing, use `--no-push`. Run `versite serve` to
preview the local deployment branch at `http://127.0.0.1:8000`.

These commands update the deployment branch. Your host serves the files from
that branch or from a deployment artifact. For GitHub Pages, see
[Publish with GitHub Pages](#publish-with-github-pages).

For build examples, see [Build for versioned URLs](#build-for-versioned-urls).

## Configure deployments

Versite uses the following defaults when there is no `versite.yml` in your
current directory. To change them, create `versite.yml`:

```yaml
remote: origin
branch: gh-pages
fetch: false
push: false
alias_type: redirect
deploy_prefix: ""
redirect_template: null
```

Command-line options override these settings. For example, to deploy to a
branch named `docs`:

```bash
versite deploy 1.0 --site-dir dist/site --branch docs --push
```

Use `--config-file PATH` to read a different configuration file. If you specify
a file that doesn't exist, the command fails.

## Manage versions

Use a version identifier or one of its aliases to select a published version.
Add `--push` to commands that change the deployment branch when you want to
push those changes to your remote. If you assign an existing alias to another
version, versite moves that alias to the selected version.

| Task | Command |
| --- | --- |
| List versions and aliases. | `versite list` |
| Get version metadata as JSON. | `versite list 1.0 --json` |
| Assign an alias to a version. | `versite alias 1.0 stable --push` |
| Change a version's display title. | `versite retitle 1.0 "Version 1.0" --push` |
| Read a version's properties. | `versite props 1.0 --json` |
| Set a version property. | `versite props 1.0 --set hidden=true --push` |
| Delete a version property. | `versite props 1.0 --delete hidden --push` |
| Change the default version. | `versite set-default stable --push` |
| Delete a version or alias. | `versite delete 1.0 --push` |
| Delete all registered versions and aliases. | `versite delete --all --push` |

`delete --all` preserves other files, including the default redirect, `CNAME`,
and `.nojekyll`. It succeeds when no versions remain.

For all available options, run `versite --help` or `versite COMMAND --help`.

## Suppress routine output

Place `--quiet` or `-q` before the command name to suppress routine Git messages:

```bash
versite --quiet props 1.0 channel --json
```

Command results remain on standard output, and errors remain on standard error.

## Edit version properties

Use `retitle` and `props` to update published metadata without rebuilding the
site. To edit properties during deployment, use the corresponding `--prop-*`
flags: for example, use `deploy --prop-set` instead of `props --set`.
The same values and editing rules apply.

Store custom metadata, such as support status or release channel, in a version's
properties. Versite saves properties in `versions.json`; your theme or other
tools determine how to use them.

### Read properties

Read all properties for a version:

```bash
versite props 1.0
```

To read one property, pass its path:

```bash
versite props 1.0 channel
versite props 1.0 metadata.supported
```

For scripts, use `--json` to encode property values as JSON. The `list` command
outputs JSON by default. Command results go to standard output; Git status
messages and errors go to standard error, so you can redirect results to a file:

```bash
versite list > versions.json
versite props 1.0 channel --json > channel.json
```

### Set properties

Use `--set` for JSON values and `--set-string` for literal text:

```bash
versite props 1.0 --set hidden=false --set-string channel=stable --push
```

JSON values can be objects, arrays, strings, numbers, booleans, or `null`.
For example, store an object in a property named `metadata`:

```bash
versite props 1.0 --set 'metadata={"supported":true,"channel":"stable"}' --push
```

Use `--set-string label=true` to store the string `"true"`, or `--set label=true`
to store the boolean `true`. `--set` preserves properties you don't specify.

### Select nested properties

Use dots to select object fields and brackets to select array items. Array
indexes start at `0`; negative indexes count from the end.

| Path | Selects |
| --- | --- |
| `release.channel` | The `channel` field inside `release`. |
| `release["support.status"]` | A field literally named `support.status` inside `release`. |
| `links[0]` | The first item in `links`. |
| `links[-1]` | The last item in `links`. |
| `[0].channel` | The `channel` field in the first item when properties is an array. |

Field names can also be quoted after a dot, such as `release."support.status"`.
Quote the complete path or assignment in your shell to preserve brackets and
embedded quotes:

```bash
versite props 1.0 --set 'release["support.status"]=true' --push
versite props 1.0 'release["support.status"]' --json
```

To insert a value at the beginning or end of an array, use `[head]` or `[tail]`:

```bash
versite props 1.0 --set 'links[tail]="/guide/"' --push
```

Insertion keywords must be the last step in a setting operation. Use a numeric
index to read or delete an array item. Missing or `null` containers are created
as needed when setting values; incompatible types produce an error.

### Replace all properties

Pass a JSON value to `--set-all`:

```bash
versite props 1.0 --set-all '{"hidden":false,"channel":"stable"}' --push
```

This replaces the entire properties value. If you supply an object, any
properties omitted from that object are removed. You can also replace the value
with an array, string, number, boolean, or `null`:

```bash
versite props 1.0 --set-all '["stable","lts"]' --push
```

### Delete properties

Delete a property with `--delete`, or clear all properties with `--delete-all`:

```bash
versite props 1.0 --delete hidden --push
versite props 1.0 --delete-all --push
```

Deleting a missing property leaves the other properties unchanged.
`--delete-all` sets properties to `null`.

You can combine editing flags to update several properties in one commit.
Versite replaces or clears all properties first, deletes individual properties
next, and sets individual properties last, regardless of flag placement.
Add `--push` to push that commit to your remote.

Use at most one `--set-all` or `--delete-all` per command, and edit each property
path only once. Use separate commands when changes require a particular sequence.

### Load JSON from a file or CI

In Bash, use quoted command substitution to read a settings file:

```bash
versite props 1.0 --set-all "$(cat properties.json)" --push
```

The file must contain valid JSON. To load its contents into one property
instead, use `--set "metadata=$(cat properties.json)"`.

If your CI workflow stores JSON in the `PROPERTIES_JSON` environment variable,
pass the quoted variable:

```bash
versite props 1.0 --set-all "$PROPERTIES_JSON" --push
```

To generate JSON from other values, use a tool such as `jq`. This example stores
the value of the `CHANNEL` environment variable as a string:

```bash
versite props 1.0 --set-all "$(jq -n --arg channel "$CHANNEL" \
  '{channel: $channel, supported: true}')" --push
```

Versite validates JSON arguments before updating the version's properties.

## Use the GitHub action

Use the action after you build your site. This Jekyll workflow builds a version
and pushes the result to `gh-pages`. Configure your hosting service separately
to publish the branch contents.

```yaml
name: Site

on:
  workflow_dispatch:
    inputs:
      version:
        description: Version identifier to publish
        required: true
        type: string

permissions:
  contents: write

jobs:
  site:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - uses: ruby/setup-ruby@v1
        with:
          ruby-version: "3.3"
          bundler-cache: true

      - name: Build site
        env:
          VERSION: ${{ inputs.version }}
        run: |
          bundle exec jekyll build \
            --destination _site \
            --baseurl "/$VERSION"

      - uses: PrimerPages/versite@main
        with:
          version: ${{ inputs.version }}
          aliases: latest
          default-to: latest
          site-dir: _site
          branch: gh-pages
          fetch: true
          push: true
```

The example assumes your site is hosted at the domain root. If you host it under
a repository path, include that path in `--baseurl`, such as
`"/my-project/$VERSION"`.

Use `default-to: latest` to make the site's root URL redirect to the current
`latest` alias. With `deploy-prefix: docs`, this redirects `docs/` to
`docs/latest/`. Omit `default-to` to preserve an existing default redirect.

Omit `fetch` and `push` to use their values from `versite.yml`. Set either input
to `true` or `false` to override the configuration.
See the [action inputs](./action.yml) for configuration options.

## Advanced

### Build for versioned URLs

Configure generated links for the location where you publish each version.
Versite preserves the URLs in your built files.

For MkDocs, read the version's published URL from an
[environment variable](https://www.mkdocs.org/user-guide/configuration/#environment-variables)
in `mkdocs.yml`:

```yaml
site_url: !ENV VERSITE_SITE_URL
```

Set that variable when you build, then deploy the result:

```bash
VERSION=1.0
VERSITE_SITE_URL="https://example.com/project/$VERSION/" \
  mkdocs build --clean --site-dir dist/site
versite deploy "$VERSION" latest --site-dir dist/site --push
```

For Jekyll, set the base path when you build:

```bash
VERSION=1.0
bundle exec jekyll build --destination dist/site --baseurl "/$VERSION"
versite deploy "$VERSION" latest --site-dir dist/site --push
```

Include any repository or hosting prefix in the base path. The `deploy_prefix`
setting controls the directory inside the deployment branch; configure your
site generator's URLs separately.

With `deploy_prefix: docs`, the default redirect lives at `docs/index.html`.
Running `versite set-default latest` redirects `docs/` to `docs/latest/` and
leaves the branch's root `index.html` unchanged. Each deployment prefix has
its own version metadata and default redirect.

### Set a default before deployment

Use `--allow-undefined` to configure the default redirect before you deploy its
target version or alias:

```bash
versite set-default latest --allow-undefined --push
```

This creates a redirect to `latest/` without creating a version or alias. The
destination is available after you deploy a version with the `latest` alias.
Without `--allow-undefined`, the target must already exist.

### Choose an alias mode

Set `alias_type` in `versite.yml` to choose how aliases work. Override it with
`--alias-type` on `deploy` or `alias`, or with the action's `alias-type` input.
Each deployment recreates all aliases attached to its version using this mode:

| Mode | Behavior |
| --- | --- |
| `redirect` | Creates HTML redirects to the version. This is the default and works with GitHub Pages. |
| `copy` | Copies the version's files into each alias directory. |
| `symlink` | Creates symbolic links. Use this mode only if your host supports them. |

### Customize redirects

Create an HTML template that uses the Jinja variable `{{ href }}` for the
redirect destination:

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta http-equiv="refresh" content="0; url={{ href }}">
    <title>Redirecting</title>
  </head>
  <body>
    <p><a href="{{ href }}">Continue to the documentation</a></p>
  </body>
</html>
```

Set `redirect_template: redirect.html` in `versite.yml`, or pass
`--template redirect.html` to `deploy`, `alias`, or `set-default`. The template
controls the default redirect and aliases that use redirect mode.

### Version ordering

Version selectors that read `versions.json` use the same order as `versite list`:

- Development names such as `dev`, `devel`, and `nightly` appear above numbered versions.
- Within each group, versions sort from newest to oldest using their version
  identifiers.
- Comparisons use the version identifier as written, including any `v` prefix.
  Use a consistent prefix to keep numbered versions in the order you expect.

Changing a display title or alias doesn't change the sort order. Existing
entries are sorted the next time you deploy or update version metadata.

### Synchronize the deployment branch

By default, versite checks the local deployment branch against the cached remote
tracking branch without contacting the remote. Use `--fetch` to refresh that
tracking branch before checking it, and `--push` to publish the resulting commits:

```bash
versite deploy 2.0 latest --site-dir _site --fetch --push
```

The flags are independent. `--fetch` alone updates remote tracking information
and prepares the local deployment. `--push` alone publishes without fetching
first. To enable either behavior by default, set `fetch: true` or `push: true`
in `versite.yml`. Use `--no-fetch` or `--no-push` to override an enabled default.
The GitHub Action accepts matching `fetch` and `push` inputs.

If the local deployment branch is behind the tracking branch, versite advances
it with a fast-forward. Local commits are preserved. If the histories have
diverged, resolve the divergence before deploying again. An explicit fetch
failure stops the command, except when the remote deployment branch doesn't
exist yet.

Use `--ignore-remote-status` to skip synchronization and divergence checks. It
doesn't skip an explicit `--fetch`, force a push, or resolve diverged histories.

### Publish with GitHub Pages

Versite updates the deployment branch. Choose how GitHub Pages publishes its
contents:

- For branch publishing, select `gh-pages` as the source in your repository's
  Pages settings. Pushes authenticated with `GITHUB_TOKEN` don't trigger Pages
  builds; use a suitable personal access token or GitHub App token if you need
  the push to trigger publishing.
- For Actions publishing, package the complete updated deployment branch with
  `actions/upload-pages-artifact` and publish it with `actions/deploy-pages`.
  Include every version, the aliases, and `versions.json` in the artifact.

### Enable shell completion

Versite can complete command names, options, alias modes, and file or directory
paths. Enter version identifiers and aliases manually.

Before configuring completion, add versite to your `PATH`. Place the completion
command after any `PATH` configuration in your shell's configuration file.
After saving your changes, start a new shell to enable completion.

Each new shell loads completion from the installed version of versite. You don't
need to regenerate a script after upgrading.

#### Bash

Add this line to `~/.bashrc`:

```bash
eval "$(_VERSITE_COMPLETE=bash_source versite)"
```

#### Zsh

Add this line to `~/.zshrc`:

```zsh
eval "$(_VERSITE_COMPLETE=zsh_source versite)"
```

#### Fish

Add this line to `~/.config/fish/config.fish`:

```fish
_VERSITE_COMPLETE=fish_source versite | source
```

## Contribute

For development setup, tests, and action maintenance, see
[Contribute to versite](./CONTRIBUTING.md).
