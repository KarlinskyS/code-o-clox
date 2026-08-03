<table>
  <tr>
    <td width="60%" valign="middle">
      <h3>Your Codex weekly usage, quietly visible.</h3>
      <p>Code o'clox is a tiny macOS menu-bar companion for OpenAI Codex: your weekly limit, reset time, and a few extras — without another dashboard or login.</p>
    </td>
    <td align="right" valign="middle">
      <img src="assets/menubar-glyph.png" alt="Code o'clox" width="64">
    </td>
  </tr>
</table>

### Install

**From a checkout**<br>
```bash
git clone https://github.com/KarlinskyS/code-o-clox.git
cd code-o-clox
./code-oclox start
```

To stop it later:

```bash
./code-oclox stop
```

### Prerequisites

- macOS
- Signed in with Codex CLI: run `codex login` once (writes `~/.codex/auth.json`)

### Use the menu-bar UI

Once started, Code o'clox appears in the macOS menu bar (a **C** glyph).
Click its icon to open the popover and view weekly usage or open ChatGPT.
Use the power icon in the popover to quit the current app session. Use
`./code-oclox stop` when you also want to disable its background launch.

### What it shows

- Primary rate-limit window (usually weekly) with percent + reset time
- Secondary window when the API returns one
- Plan badge (Plus / Pro / …)
- Optional details: credits balance, available limit resets, limit / spend-control warnings

Auth is read-only from the Codex CLI credentials file. This app never stores
your token separately and does not refresh it — run Codex (or `codex login`)
when the session expires.

### Found a bug?

Please open an issue on GitHub — that's the best way to report bugs or
request a feature. No GitHub account? Email 4923920@gmail.com instead.

### License

Released under the [MIT License](LICENSE).

<details>
<summary><strong>If the icon doesn't appear in the menu bar</strong></summary>

Rare, but seen: macOS's menu bar rendering can get into a bad state after
a Mac has been running a long time (weeks of uptime, many menu-bar apps
installed) and silently refuses to register a new icon — with no error
shown anywhere. This isn't specific to Code o'clox; any menu-bar app can
hit it. If `./code-oclox start` reports success but no icon shows up, try
these in order (each is more disruptive than the last, so try them top-down):

1. **Run `./code-oclox start` again.** This alone often clears it.
2. **Log out and log back in** — resets macOS's window/menu-bar system
   without a full restart.
3. **Restart your Mac.**

</details>

<details>
<summary><strong>For contributors</strong></summary>

Want to contribute a change? Fork the repo, push your changes to a branch
there, and open a pull request against `main` — no direct write access is
needed. Nothing lands until it's reviewed and merged.

Release notes live in [docs/RELEASING.md](docs/RELEASING.md).

To inspect error states from a cloned checkout without reading credentials
or calling the API:

```bash
./code-oclox --run-error-429      # API rate-limit error
./code-oclox --run-error-no-auth  # not signed in error
```

Return to normal operation with `./code-oclox stop` followed by
`./code-oclox start`.

</details>
