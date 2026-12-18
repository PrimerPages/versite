# Contribute to versite

## Set up a development environment

You need Python 3.10 or later and Git.

1. Clone the repository:

   ```bash
   git clone https://github.com/PrimerPages/versite.git
   cd versite
   ```

2. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

3. Install versite in editable mode and install the test dependencies:

   ```bash
   python -m pip install -e . pytest
   ```

## Run tests

From the repository root, run:

```bash
python -m pytest -q
```

The tests use temporary Git repositories to check branch updates, aliases,
redirects, metadata, and version ordering. Add regression coverage when you
change those behaviors.

Organize tests by source module. For example, put tests for `versions.py` in
`tests/test_versions.py`. Group command behaviors in classes in
`tests/test_commands.py`. The composite action has its own `tests/test_action.py`.
Keep shared fixtures in `tests/conftest.py` and Git, manifest, and CLI helpers in
`tests/helpers.py`.

CI runs the Python tests on Python 3.10, 3.11, and 3.12. It also exercises the
GitHub action against a local deployment branch without pushing.

## Update documentation

Keep [README.md](README.md) focused on installing and using versite. Document
theme integrations in [THEMING.md](THEMING.md). Put implementation details and
contributor instructions in this file. Use the
[Google developer documentation style guide](https://developers.google.com/style),
including sentence-case headings, active voice, and task-oriented instructions.

## Maintain the GitHub action

The composite action in [action.yml](./action.yml) installs versite from
`github.action_path`, configures a Git author, and calls the versite commands.
Consumers need to check out their site repository before using the action;
they don't need to check out the versite repository separately.
