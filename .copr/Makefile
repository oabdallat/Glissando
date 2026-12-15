# COPR "make srpm" source method. COPR runs `make srpm outdir=... spec=...` in a Fedora chroot.
top     := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
outdir  ?= $(top)/dist
version := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' $(top)/glissando/__init__.py)
tmp     := $(top)/build/copr

srpm:
	command -v rpmbuild >/dev/null || dnf -y install rpm-build
	rm -rf $(tmp) && mkdir -p $(tmp) $(outdir)
	tar -C $(top)/.. --exclude-vcs --exclude=__pycache__ --exclude=$(notdir $(top))/build --exclude=$(notdir $(top))/dist \
	    --transform 's,^[^/]*,glissando-$(version),' -czf $(tmp)/glissando-$(version).tar.gz $(notdir $(top))
	sed 's/@VERSION@/$(version)/' $(top)/packaging/glissando.spec > $(tmp)/glissando.spec
	rpmbuild -bs --define '_sourcedir $(tmp)' --define '_srcrpmdir $(outdir)' $(tmp)/glissando.spec

.PHONY: srpm
