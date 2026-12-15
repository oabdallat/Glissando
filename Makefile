# make install                      everything, system-wide (needs root)
# make install PREFIX=~/.local      for you alone, then "sudo make install-udev" once
# make uninstall [PREFIX=...]
ID      := io.github.oabdallat.glissando
VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' glissando/__init__.py)
PREFIX  ?= /usr/local
BINDIR  ?= $(PREFIX)/bin
DATADIR ?= $(PREFIX)/share
UNITDIR ?= $(if $(filter $(HOME)/%,$(PREFIX)),$(DATADIR)/systemd/user,$(PREFIX)/lib/systemd/user)
UDEVDIR ?= /etc/udev/rules.d
HICOLOR  = $(DESTDIR)$(DATADIR)/icons/hicolor
PYTHON  ?= python3

all:
	@echo "Nothing to build. Run 'make install' or 'make test'."

install:
	install -d $(DESTDIR)$(BINDIR) $(DESTDIR)$(UNITDIR) $(DESTDIR)$(DATADIR)/glissando/glissando/ui/qml
	install -pm644 glissando/*.py $(DESTDIR)$(DATADIR)/glissando/glissando/
	install -pm644 glissando/ui/*.py $(DESTDIR)$(DATADIR)/glissando/glissando/ui/
	install -pm644 glissando/ui/qml/* $(DESTDIR)$(DATADIR)/glissando/glissando/ui/qml/
	sed 's,@DATADIR@,$(DATADIR),' packaging/glissando.in > $(DESTDIR)$(BINDIR)/glissando
	chmod 755 $(DESTDIR)$(BINDIR)/glissando
	sed 's,@BINDIR@,$(BINDIR),' packaging/glissando.service > $(DESTDIR)$(UNITDIR)/glissando.service
	chmod 644 $(DESTDIR)$(UNITDIR)/glissando.service
	install -Dpm644 -t $(DESTDIR)$(DATADIR)/applications packaging/$(ID).desktop
	install -Dpm644 -t $(DESTDIR)$(DATADIR)/metainfo packaging/$(ID).metainfo.xml
	install -Dpm644 assets/glissando.svg $(HICOLOR)/scalable/apps/$(ID).svg
	install -Dpm644 assets/glissando-symbolic.svg $(HICOLOR)/symbolic/apps/$(ID)-symbolic.svg
ifneq ($(filter $(HOME)/%,$(PREFIX)),)
	sed -i 's,^Exec=glissando,Exec=$(BINDIR)/glissando,' $(DESTDIR)$(DATADIR)/applications/$(ID).desktop
	@echo "Now run once: sudo make install-udev"
else
	install -Dpm644 -t $(DESTDIR)$(UDEVDIR) packaging/71-glissando-touchpad.rules
endif

# Lets the person at the screen read the touchpad, without the "input" group.
install-udev:
	install -Dpm644 -t $(UDEVDIR) packaging/71-glissando-touchpad.rules
	udevadm control --reload
	udevadm trigger --subsystem-match=input --property-match=ID_INPUT_TOUCHPAD=1 --action=change

uninstall:
	-systemctl --user disable --now glissando.service
	rm -rf $(DESTDIR)$(DATADIR)/glissando
	rm -f $(DESTDIR)$(BINDIR)/glissando $(DESTDIR)$(UNITDIR)/glissando.service \
	  $(DESTDIR)$(DATADIR)/applications/$(ID).desktop $(DESTDIR)$(DATADIR)/metainfo/$(ID).metainfo.xml \
	  $(HICOLOR)/scalable/apps/$(ID).svg $(HICOLOR)/symbolic/apps/$(ID)-symbolic.svg
	-rm -f $(DESTDIR)$(UDEVDIR)/71-glissando-touchpad.rules

# Pure logic, needs no desktop.
check-core:
	$(PYTHON) -W ignore -m unittest tests/test_core.py

# Everything. The device tests need a touchpad-free moment and write access to /dev/uinput, or they are skipped.
test:
	$(PYTHON) -W ignore -m unittest discover -s tests

deb:
	rm -rf build/deb && mkdir -p build/deb/DEBIAN dist
	$(MAKE) install DESTDIR=$(CURDIR)/build/deb PREFIX=/usr UDEVDIR=/usr/lib/udev/rules.d
	install -Dpm644 packaging/glissando.yml build/deb/var/lib/swcatalog/yaml/glissando.yml
	install -Dpm644 LICENSE build/deb/usr/share/doc/glissando/copyright
	sed 's/@VERSION@/$(VERSION)/' packaging/debian/control > build/deb/DEBIAN/control
	install -m755 packaging/debian/postinst packaging/debian/prerm build/deb/DEBIAN/
	dpkg-deb --root-owner-group --build build/deb dist/glissando_$(VERSION)_all.deb

.PHONY: all install install-udev uninstall check-core test deb
