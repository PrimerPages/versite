# Migrate from mike to versite

Use versite to manage versioned documentation independently of your static site
generator. You can keep an existing deployment branch, published version URLs,
and version metadata while changing how you build and publish new versions.

This guide uses `origin`, `gh-pages`, and version `2.0` in its examples. Replace
these values with your remote, deployment branch, and version identifier.

## Review the differences

| Area | What to account for in versite |
| --- | --- |
| Site builds | Build your site before deploying. Versite requires `--site-dir` and doesn't run MkDocs or inject a plugin. |
| Configuration | Store deployment settings in `versite.yml`. Keep build, theme, and URL settings in your site generator's configuration. |
| Aliases | Redirects are the default. Set `alias_type: symlink` to retain mike's default mode, or choose `copy`. Assigning an existing alias to another version moves it without an additional flag. |
| Default redirects | The first deployment creates a default redirect if the site's `index.html` doesn't exist. Use `set-default` to choose a different target. |
| Git synchronization | Versite fast-forwards a local deployment branch that is behind its remote tracking branch. Diverged histories require manual resolution. |
| GitHub Pages | Versite doesn't create `.nojekyll`. Preserve or manage that file in your publishing workflow when your hosting setup requires it. |
| Command options | Some short options, global options, and local-server options differ. See [Update scripts](#update-scripts). |

Version ordering uses the same comparator and development-version grouping as
mike. Redeploying a version refreshes its attached aliases. Both tools support
redirect, copy, and symlink aliases, custom redirect templates, and
`set-default --allow-undefined`. Deployment-time titles and property-editing
flags use the same syntax, with metadata committed alongside the site content.

For upstream behavior, see [mike's usage documentation](https://github.com/jimporter/mike#usage)
and [command implementation](https://github.com/jimporter/mike/blob/master/mike/commands.py).

## Prepare the deployment branch

Install versite by following [Install versite](README.md#install-versite).
Run the migration commands from your site's source checkout, with a branch such
as `main` checked out. The deployment branch must be available for versite's
temporary worktree.

To keep a local backup of the published branch, fetch it and create a backup
branch:

```bash
git fetch origin refs/heads/gh-pages:refs/remotes/origin/gh-pages
git branch backup/mike-deployment origin/gh-pages
```

Inspect the published metadata:

```bash
git show origin/gh-pages:versions.json
```

If you use a deployment prefix, include it in the path, such as
`origin/gh-pages:docs/versions.json`.

Versite reads the `version`, `title`, `aliases`, and `properties` fields.
Missing `properties` fields are supported. Properties can contain any JSON
value, including arrays, scalar values, and `null`; keep existing values in
place. Property paths support quoted fields, bracketed fields, signed array
indexes, and `[head]` or `[tail]` insertion when setting values.

Keep the deployment branch and its existing version directories. You don't
need to rebuild older versions or delete the branch to migrate.

## Configure deployments

Create `versite.yml` in the source checkout. This example retains symlink
aliases and keeps changes local until you push them:

```yaml
remote: origin
branch: gh-pages
push: false
alias_type: symlink
deploy_prefix: ""
redirect_template: null
```

Copy the relevant settings from your MkDocs configuration:

| MkDocs setting | Versite setting |
| --- | --- |
| `remote_name` | `remote` |
| `remote_branch` | `branch` |
| `plugins.mike.alias_type` | `alias_type` |
| `plugins.mike.deploy_prefix` | `deploy_prefix` |
| `plugins.mike.redirect_template` | `redirect_template` |

Choose `alias_type: redirect` if you want redirects. Versite applies the selected
mode to all aliases attached to a version when you redeploy that version.
Untouched versions retain their existing alias files.

Keep canonical-URL and version-selector settings in your build or theme
configuration. Versite doesn't read mike plugin settings such as
`canonical_version` or install selector assets. A selector can read
`versions.json`; keep the array order when displaying versions. See
[Integrate a version selector](CONTRIBUTING.md#integrate-a-version-selector).

## Build and deploy a version

Configure the build for the URL where the version will be published. For MkDocs,
set `site_url` from an environment variable in `mkdocs.yml`:

```yaml
site_url: !ENV VERSITE_SITE_URL
```

If your MkDocs configuration explicitly lists the `mike` plugin, remove that
entry when moving its responsibilities into your build and theme configuration.
Keep the other plugins and site settings you need.

1. Build the site with its published URL:

   ```bash
   VERSITE_SITE_URL="https://example.com/project/2.0/" \
     mkdocs build --clean --site-dir dist/site
   ```

   Replace the example URL with your hosting URL. If you use `deploy_prefix`,
   include it in this URL. For another generator, configure its base URL or path
   before building. See [Build for versioned URLs](README.md#build-for-versioned-urls).

2. Deploy the built files and move `latest` to the new version:

   ```bash
   versite deploy 2.0 latest --site-dir dist/site
   ```

   Remove `--update-aliases` or `-u` from migrated commands. Versite moves aliases
   automatically. To turn an existing alias into a version with the same name,
   delete that alias before deploying the new version identifier.

   To set deployment metadata, include the same options you use with mike:

   ```bash
   versite deploy 2.0 latest --site-dir dist/site \
     --title "Version 2.0" \
     --prop-set hidden=false \
     --prop-set-string channel=stable
   ```

   These options update metadata in the deployment commit. Use `retitle` or
   `props` when changing metadata for an already published version without
   redeploying its content.

3. Choose the default version:

   ```bash
   versite set-default latest
   ```

   With `deploy_prefix: docs`, this changes `docs/index.html`. The branch's root
   homepage remains separate. Use `--allow-undefined` if you need to configure
   a default before its version or alias exists.

## Update scripts

The `list`, `alias`, `delete`, `retitle`, `props`, and `set-default` command names
are shared. Use the same remote, branch, and deployment prefix when accessing
existing versions.

| Mike command or option | Versite equivalent |
| --- | --- |
| `mike deploy 2.0 latest -u` | Build first, then run `versite deploy 2.0 latest --site-dir dist/site`. |
| `mike deploy 2.0 --title "Version 2.0"` | `versite deploy 2.0 --site-dir dist/site --title "Version 2.0"` |
| `mike deploy 2.0 --prop-set hidden=true` | `versite deploy 2.0 --site-dir dist/site --prop-set hidden=true` |
| `mike props 2.0 --set hidden=true --set-string channel=stable` | Use the same arguments with `versite props`. |
| `mike props 2.0 --set-all '{"hidden":false}'` | Use the same arguments with `versite props`; any JSON value can replace the properties root. |
| `mike props 2.0 --delete hidden --delete-all` | Use the same arguments with `versite props`. |
| `mike list -j` | `versite list --json` |
| `mike serve --dev-addr 127.0.0.1:9000` | `versite serve --host 127.0.0.1 --port 9000` |
| `-F mkdocs.yml` | Use `--config-file versite.yml` for deployment settings. |

Versite doesn't provide `generate-completion`, `--quiet`, `--debug`, or a
`--version` option. Check `versite COMMAND --help` for the options each command
accepts.

For metadata from a file or CI, pass JSON through the shell:

```bash
versite props 2.0 --set-all "$(cat properties.json)"
```

Versite's `list` output is JSON-formatted rather than mike's text listing.
Use `--json` when reading scalar property values that a script needs as JSON.
Current versite commands also emit Git worktree status messages on standard
output, so the complete command output isn't a standalone JSON document. For
machine processing, read the manifest directly:

```bash
git show gh-pages:versions.json
```

Include the deployment prefix in that path when applicable.

If a script uses `delete --all`, review its cleanup assumptions. Versite deletes
registered versions and aliases and saves an empty manifest. It preserves other
files, including the default redirect, `CNAME`, and `.nojekyll`. Mike's command
removes all files in the selected deployment prefix, or the branch root when
there is no prefix. See [mike's delete implementation](https://github.com/jimporter/mike/blob/master/mike/commands.py#L116-L149).

## Verify and publish

Preview the local deployment branch:

```bash
versite serve
```

Check an older version, the new version, aliases, the default redirect, and your
version selector. Stop the preview server before running another versite
command against the deployment branch.

Review the deployment changes, then push:

```bash
git diff --stat backup/mike-deployment gh-pages
git push origin gh-pages
```

If your host publishes from the branch, retain the existing branch settings.
For GitHub Pages, keep an existing root `.nojekyll` when branch publishing needs
it. If you publish through Actions, package the complete deployment branch,
including all versions, aliases, and `versions.json`. See
[Publish with GitHub Pages](README.md#publish-with-github-pages).
