# Release trigger

This branch only drives scheduled polling for the fork release workflow.
A server-side timer pushes an empty commit here every 15 minutes; the push
event runs `.github/workflows/fork-release.yml` from `main`.
