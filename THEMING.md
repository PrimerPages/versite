# Theme integration

## Integrate a version selector

Themes can read `versions.json` from the root of the published version set to
build a version selector. For a deployment using `deploy_prefix: docs`, the
manifest lives at `docs/versions.json` in the deployment branch. The version
directories and alias URLs are relative to the manifest's directory.

Each entry includes a version identifier, display title, aliases, and properties:

```json
[
  {
    "version": "1.0",
    "title": "Version 1.0",
    "aliases": ["latest"],
    "properties": {}
  }
]
```

The `properties` field can contain any JSON value. Check its type before
reading named properties; the field can also be missing in an imported manifest.

Preserve the array order when you display versions. Versite sorts development
names above numbered releases and uses `inversion.loose.Version` within each
group. A title or alias can change independently of the version identifier.
