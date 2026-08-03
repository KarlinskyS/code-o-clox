# Releasing Code o'clox

## Prerequisites

- macOS and Python 3.
- A clean `main` branch.

## Verify locally

```bash
./code-oclox start
```

Confirm the **C** icon appears in the menu bar and the weekly usage card
opens before tagging a release.

## Publish a release

1. Commit and push the intended source revision to `main`.
2. Create and push a source tag:

   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

There is no compiled binary or `.pkg` step: the app is a pure-Python
PyObjC/AppKit script, installed into a virtualenv by `./code-oclox start`.
