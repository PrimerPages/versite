from __future__ import annotations

import sys

import click

from versite import __version__
from versite.commands import (
    alias_version,
    delete_versions,
    deploy_version,
    list_versions,
    props_version,
    retitle_version,
    serve_site,
    set_default,
)
from versite.config import apply_cli_overrides, load_config
from versite.git_utils import quiet_git_output


def property_options(prefix=""):
    def decorate(func):
        for operation, metavar, help_text in reversed([
            ("set", "PATH=JSON", "Set a property to a JSON value."),
            ("set-string", "PATH=STRING", "Set a property to a literal string."),
            ("set-all", "JSON", "Replace all properties with a JSON value."),
            ("delete", "PATH", "Delete a property."),
            ("delete-all", None, "Clear all properties."),
        ]):
            func = click.option(
                f"--{prefix}{operation}", f"edit_{operation.replace('-', '_')}",
                multiple=True, is_flag=operation == "delete-all",
                metavar=metavar, help=help_text,
            )(func)
        return func
    return decorate


def _property_edits(options):
    return [
        (operation, None if operation == "delete-all" else value)
        for operation in ("set-all", "delete-all", "delete", "set", "set-string")
        for value in options[f"edit_{operation.replace('-', '_')}"]
    ]


def repository_options(func):
    for declarations, options in reversed([
        (("--config-file",), {"type": click.Path(dir_okay=False)}),
        (("-r", "--remote"), {}),
        (("-b", "--branch"), {}),
        (("--fetch/--no-fetch",), {"is_flag": True, "default": None, "help": "Fetch the remote deployment branch before synchronization."}),
        (("--deploy-prefix",), {}),
        (("--ignore-remote-status",), {"is_flag": True}),
    ]):
        func = click.option(*declarations, **options)(func)
    return func


def mutation_options(func):
    for declarations, options in reversed([
        (("-m", "--message"), {}),
        (("--push/--no-push", "-p"), {"is_flag": True, "default": None}),
        (("--allow-empty",), {"is_flag": True}),
    ]):
        func = click.option(*declarations, **options)(func)
    return func


def _load_runtime_config(options):
    config, _ = load_config(options["config_file"])
    return apply_cli_overrides(
        config,
        **{key: options.get(key) for key in (
            "remote", "branch", "message", "push", "fetch", "deploy_prefix",
            "alias_type", "redirect_template", "ignore_remote_status",
        )},
    )


def _commit_options(options, config):
    return {
        "message": options["message"],
        "push": config.get("push", False),
        "allow_empty": options["allow_empty"],
    }


@click.group()
@click.version_option(__version__, prog_name="versite")
@click.option("-q", "--quiet", is_flag=True, help="Suppress routine Git output; keep results and errors.")
@click.pass_context
def cli(ctx, quiet):
    """Manage versioned deployments of a prebuilt static site."""
    ctx.with_resource(quiet_git_output(quiet))


@cli.command("deploy")
@click.argument("version")
@click.argument("aliases", nargs=-1)
@click.option("--site-dir", type=click.Path(file_okay=False))
@click.option("--alias-type", type=click.Choice(["redirect", "copy", "symlink"]))
@click.option("-t", "--title", help="Display title for the deployed version.")
@property_options("prop-")
@click.option("-T", "--template", "redirect_template", type=click.Path(dir_okay=False))
@repository_options
@mutation_options
def deploy(version, aliases, site_dir, title, **options):
    """Deploy a built site as VERSION and update its ALIASES."""
    config = _load_runtime_config(options)
    return deploy_version(
        config, version, list(aliases), site_dir=site_dir, title=title,
        edits=_property_edits(options), **_commit_options(options, config),
    )


@cli.command("list")
@click.argument("identifier", required=False)
@click.option("--json", "as_json", is_flag=True)
@repository_options
def list_command(identifier, as_json, **options):
    """List deployed versions, or inspect a version or alias."""
    return list_versions(_load_runtime_config(options), identifier, as_json=as_json)


@cli.command("delete")
@click.argument("identifiers", nargs=-1)
@click.option("--all", "delete_all", is_flag=True)
@repository_options
@mutation_options
def delete(identifiers, delete_all, **options):
    """Delete versions or aliases from the deployment branch."""
    config = _load_runtime_config(options)
    return delete_versions(config, list(identifiers), delete_all=delete_all, **_commit_options(options, config))


@cli.command("alias")
@click.argument("identifier")
@click.argument("aliases", nargs=-1)
@click.option("--alias-type", type=click.Choice(["redirect", "copy", "symlink"]))
@click.option("-T", "--template", "redirect_template", type=click.Path(dir_okay=False))
@repository_options
@mutation_options
def alias(identifier, aliases, **options):
    """Assign ALIASES to an existing version."""
    config = _load_runtime_config(options)
    return alias_version(
        config, identifier, list(aliases), alias_type=config["alias_type"],
        **_commit_options(options, config),
    )


@cli.command("retitle")
@click.argument("identifier")
@click.argument("title")
@repository_options
@mutation_options
def retitle(identifier, title, **options):
    """Change a deployed version's display title."""
    config = _load_runtime_config(options)
    return retitle_version(config, identifier, title, **_commit_options(options, config))


@cli.command("props")
@click.argument("identifier")
@click.argument("prop", required=False)
@click.option("--json", "as_json", is_flag=True)
@property_options()
@repository_options
@mutation_options
def props(identifier, prop, as_json, **options):
    """Read or edit a deployed version's properties."""
    config = _load_runtime_config(options)
    return props_version(
        config, identifier, prop, edits=_property_edits(options), as_json=as_json,
        **_commit_options(options, config),
    )


@cli.command("set-default")
@click.argument("identifier")
@click.option("--allow-undefined", is_flag=True, help="Allow a target that doesn't exist yet.")
@click.option("-T", "--template", "redirect_template", type=click.Path(dir_okay=False))
@repository_options
@mutation_options
def default(identifier, allow_undefined, **options):
    """Redirect the site root to a version or alias."""
    config = _load_runtime_config(options)
    return set_default(config, identifier, allow_undefined=allow_undefined, **_commit_options(options, config))


@cli.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", type=int, default=8000, show_default=True)
@repository_options
def serve(host, port, **options):
    """Preview all deployed versions locally."""
    return serve_site(_load_runtime_config(options), host=host, port=port)


def main(argv: list[str] | None = None) -> int:
    try:
        return cli.main(args=argv, prog_name="versite", standalone_mode=False) or 0
    except click.ClickException as exc:
        exc.show()
        return exc.exit_code
    except click.Abort:
        click.echo("Aborted!", err=True)
        return 1
    except Exception as exc:
        print(f"versite: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
