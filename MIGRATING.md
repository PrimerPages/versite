# Migrate from mike to versite

Use versite to manage versioned documentation independently of your static site
generator. You can keep an existing deployment branch, published version URLs,
and version metadata while changing how you build and publish new versions.

This guide uses `origin`, `gh-pages`, and version `2.0` in its examples. Replace
these values with your remote, deployment branch, and version identifier.

## Review the differences

| Area | Migration guidance |
| --- | --- |
| Site builds | Build your site before deploying. Versite requires `--site-dir` and doesn't run MkDocs or inject a plugin. |
| Configuration | Store deployment settings in `versite.yml`. Keep build, theme, and URL settings in your site generator's configuration. |
| Aliases | Redirects are the default. Set `alias_type: symlink` to retain mike's default mode, or choose `copy`. Assigning an existing alias to another version moves it without an additional flag. |
| Default redirects | The first deployment creates a default redirect if the site's `index.html` doesn't exist. Use `set-default` to choose a different target. |
| Git synchronization | Use `--fetch` to refresh the remote tracking branch before deploying. Versite fast-forwards a local deployment branch that is behind its remote tracking branch. Resolve diverged histories manually. |
| GitHub Pages | Versite doesn't create `.nojekyll`. Preserve or manage that file in your publishing workflow when your hosting setup requires it. |
| Command options | Some short options, global options, and local-server options differ. See [Update scripts](#update-scripts). |

Version ordering uses the same comparator and development-version grouping as
mike. Redeploying a version refreshes its attached aliases. Both tools support
redirect, copy, and symlink aliases, custom redirect templates, and
`set-default --allow-undefined`. Use the same title and property flags when
deploying. Versite commits metadata with the site content. For property-editing
rules, see [Update scripts](#update-scripts).

For upstream behavior, see [mike's usage documentation](https://github.com/jimporter/mike#usage)
and [command implementation](https://github.com/jimporter/mike/blob/master/mike/commands.py).

## Prepare the deployment branch

[Install versite](README.md#install-versite) before starting. Run the migration
commands from your site's source repository with its source branch, such as
`main`, checked out.

1. Fetch the published deployment branch:

   ```bash
   git fetch origin refs/heads/gh-pages:refs/remotes/origin/gh-pages
   ```

2. Create a local backup branch:

   ```bash
   git branch backup/mike-deployment origin/gh-pages
   ```

3. Inspect the published metadata:

   ```bash
   git show origin/gh-pages:versions.json
   ```

   If you use a deployment prefix, include it in the path. For example, use
   `origin/gh-pages:docs/versions.json` for the prefix `docs`.

Versite reads the `version`, `title`, `aliases`, and `properties` fields.
The `properties` field is optional and can contain any JSON value, including
arrays, scalar values, and `null`. Keep existing values and version directories
in place. You don't need to rebuild older versions to migrate.

For supported property paths, see [Edit version properties](README.md#edit-version-properties).

## Configure deployments

Create `versite.yml` in your site's source repository. This example retains
symlink aliases and keeps changes local until you push them:

```yaml
remote: origin
branch: gh-pages
fetch: false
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
Versions that you don't redeploy retain their existing alias files.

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

   With `deploy_prefix: docs`, this updates the redirect in `docs/index.html`.
   Use `--allow-undefined` if you need to configure a default before its version
   or alias exists.

## Update scripts

The `list`, `alias`, `delete`, `retitle`, `props`, and `set-default` command names
are available in both tools. Use the same remote, branch, and deployment prefix
when accessing existing versions.

| mike command or option | Versite equivalent |
| --- | --- |
| `mike deploy 2.0 latest -u` | Build first, then run `versite deploy 2.0 latest --site-dir dist/site`. |
| `mike deploy 2.0 --title "Version 2.0"` | `versite deploy 2.0 --site-dir dist/site --title "Version 2.0"` |
| `mike deploy 2.0 --prop-set hidden=true` | `versite deploy 2.0 --site-dir dist/site --prop-set hidden=true` |
| `mike props 2.0 --set hidden=true --set-string channel=stable` | Use the same arguments with `versite props`. |
| `mike props 2.0 --set-all '{"hidden":false}'` | Use the same arguments with `versite props`; any JSON value can replace the properties root. |
| `mike props 2.0 --delete hidden --delete-all` | Use `versite props 2.0 --delete-all`; clearing all properties makes individual deletions unnecessary. |
| `mike list -j` | `versite list --json` |
| `mike serve --dev-addr 127.0.0.1:9000` | `versite serve --host 127.0.0.1 --port 9000` |
| `-F mkdocs.yml` | Use `--config-file versite.yml` for deployment settings. |

Use `versite --version` to check the installed version. To replace mike's
`generate-completion` command, follow [Enable shell completion](README.md#enable-shell-completion).
Use `--quiet` or `-q` before the command name to suppress routine Git messages
while keeping results and errors visible. Versite doesn't provide `--debug`.
Check `versite COMMAND --help` for the options each command accepts.

### Update property edits

Versite applies property flags in fixed phases:

1. Replace or clear all properties.
2. Delete individual properties.
3. Set individual properties.

Flag placement doesn't change these phases. Use only one replacement or clear
operation and edit each property path once per command. Split sequences that
depend on mike's flag order into separate commands, or pass the final properties
with `--set-all`.

For metadata from a file or CI, pass JSON through the shell:

```bash
versite props 2.0 --set-all "$(cat properties.json)"
```

### Read command output

Versite's `list` command outputs JSON by default. Use `--json` to encode scalar
property values as JSON. Command results go to standard output; Git status
messages and errors go to standard error.

To save deployed version metadata for use in a script, redirect standard output:

```bash
versite list --json > deployed-versions.json
```

### Review deletion commands

If a script uses `delete --all`, check which files it expects to remove.
Versite deletes registered versions and aliases and saves an empty manifest.
It preserves other
files, including the default redirect, `CNAME`, and `.nojekyll`. Mike's command
removes all files in the selected deployment prefix, or the branch root when
there is no prefix. See [mike's delete implementation](https://github.com/jimporter/mike/blob/master/mike/commands.py#L116-L149).

## Verify and publish

1. Preview the local deployment branch:

   ```bash
   versite serve
   ```

   Check an older version, the new version, aliases, the default redirect, and
   your version selector. Stop the preview server before continuing.

2. Review the deployment changes against your backup:

   ```bash
   git diff --stat backup/mike-deployment gh-pages
   ```

3. Push the deployment branch:

   ```bash
   git push origin gh-pages
   ```

If your host publishes from the branch, retain the existing branch settings.
For GitHub Pages, keep an existing root `.nojekyll` when branch publishing needs
it. If you publish through Actions, package the complete deployment branch,
including all versions, aliases, and `versions.json`. See
[Publish with GitHub Pages](README.md#publish-with-github-pages).
