# Seth

**Seth main — v0.91 coding agent source baseline**

Seth is an experimental local AI and project-assistance system. Its native models, Waypoint knowledge tools, static code analysis and diagnostic readers run on the owner's computer.

## Downloads

See [Releases](https://github.com/Reblebro/Seth/releases) for published packages. The packaged release and current main source may differ. A commit is not a GitHub Release. The update announcement is in [update-channel.json](collaboration/update-channel.json).

## Seth Code: local coding agent\n\nThe v0.91 agent uses a separately labeled local Ollama model to explore a Git repository, edit several files in a scratch clone, run owner-approved tests in bubblewrap, and produce a reviewable patch. See [Seth Code usage](collaboration/coding-agent-v91.md). The original native neural development continues independently.\n\n## What Seth can do

- Preserve selected project knowledge and source-revision references locally.
- Inspect selected Python source and Android/C++ diagnostic logs.
- Share selected report summaries through a private Dropbox sync folder.
- Receive structured GitHub requests and return report fingerprints or summaries.
- Acknowledge informational notes without executing them.

The v0.51 mailbox is deterministic, not a free-form conversational model. It does not automatically change source, install updates or execute incoming messages.

## Quick start (Pop!_OS / Ubuntu)

For an existing Git checkout:

```bash
git pull --ff-only origin main
python3 -m unittest test_collaboration_mailbox test_collaboration_v51
```

For a new checkout, authenticate GitHub CLI first, then:

```bash
gh repo clone Reblebro/Seth
cd Seth
```

The full native runtime retains the v0.49 installer and its `seth-native49` command; v0.51 is an additive collaboration update. Run `bash install.sh` if you need the native runtime. Standalone mailbox and diagnostics tools need no neural installation.

## Collaboration

GitHub stores reviewed code and the structured inbox at `collaboration/inbox-v51.json`. Dropbox desktop synchronization transfers selected reports and the mailbox receipt. With Dropbox signed in and GitHub CLI authenticated, run:

```bash
mkdir -p "$HOME/Dropbox/Seth-Bridge"
python3 collaboration_mailbox.py --destination "$HOME/Dropbox/Seth-Bridge"
```

Existing user-level systemd mailbox timers can continue polling the updated worker. A downloaded ZIP does not configure systemd or authenticate accounts automatically. Scheduled ChatGPT reviews are separate from Seth.

## Automatic verification

The [brain regression workflow](.github/workflows/seth-regression.yml) runs on main pushes and pull requests. The local verification timer is separately installed using `setup_verification.sh`; it checks a fixed brain regression bundle and loopback website pages. Results are written to `~/.local/share/seth-updates/verification.json`. This is not a live inference test.

`setup_updates.sh` installs the download-only update timer. Source snapshots are fetched at the announced Git commit; a local commit, size and SHA-256 receipt detects accidental cache corruption before reuse. This receipt is not an independent publisher signature. Updates are staged, not automatically executed or activated.

## Development

- [Full changelog](CHANGELOG.md)
- [Mailbox worker](collaboration_mailbox.py)
- [Mailbox tests](test_collaboration_v51.py)
- [Compiler diagnostics](build_report.py)
- [Report bridge](report_bridge.py)

Overall intelligence improvement has not been measured on a broad held-out benchmark. Private local runtime data, credentials and raw diagnostic logs should not be committed.
