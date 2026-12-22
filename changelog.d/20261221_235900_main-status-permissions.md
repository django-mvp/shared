### Fixed

- The documented `main-status.yml` caller now grants `contents: read` as well as `issues: write`.
  With only `issues: write`, GitHub fails the caller's whole workflow at startup.
