# Packaging and releases

| File | Used by |
|---|---|
| `io.github.oabdallat.glissando.desktop` | every package |
| `io.github.oabdallat.glissando.metainfo.xml` | every package: the app's standard AppStream description |
| `glissando.yml` | the RPM and `.deb`: the AppStream catalog that Discover reads; keep its texts in sync with the metainfo |
| `glissando.service` | the systemd user service; `@BINDIR@` is filled in by `make install` |
| `71-glissando-touchpad.rules` | lets the person at the screen read touchpads |
| `glissando.in` | the `glissando` command |
| `glissando.spec`, `../.copr/Makefile` | the Fedora RPM (COPR) |
| `debian/` | the `.deb` (`make deb`) |
| `../.github/workflows/` | `test.yml` installs both packages and runs the tests, `release.yml` publishes a GitHub release |

## Making a release
1. Set the version in `glissando/__init__.py`, add a `<release>` to the metainfo and an entry to `CHANGELOG.md`.
2. Merge to `main` and wait for the tests.
3. `git tag v1.0.0 && git push origin v1.0.0`. The workflow creates the release, so don't create it by hand.

Don't move or rename `assets/glissando-512.png` and the pictures in `docs/`: app stores load them from `main`.

## One-time COPR setup
1. At <https://copr.fedorainfracloud.org>, make a project named `glissando` with the current Fedora releases.
2. **Packages → New package → SCM**: name `glissando`, clone URL `https://github.com/oabdallat/glissando`, committish
   `main`, build the SRPM with **make srpm**, tick **Auto-rebuild**.
3. **Settings → Integrations** shows a GitHub webhook URL. Add it to the GitHub repository (push events, JSON).
4. Start the first build with **Rebuild**.

## Test locally
```bash
make -f .copr/Makefile srpm && rpmbuild --rebuild dist/*.src.rpm
make deb        # needs dpkg-deb
```
