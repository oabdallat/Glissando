# Built by COPR from .copr/Makefile, which fills in the version.
%global app_id io.github.oabdallat.glissando

Name:           glissando
Version:        @VERSION@
Release:        1%{?dist}
Summary:        Touchpad gestures and settings for KDE Plasma
License:        MIT
URL:            https://github.com/oabdallat/glissando
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  appstream
BuildRequires:  desktop-file-utils
BuildRequires:  make
BuildRequires:  python3-devel >= 3.11
BuildRequires:  python3-gobject-base
BuildRequires:  systemd-rpm-macros
Requires:       python3 >= 3.11
Requires:       python3-gobject-base
Requires:       python3-pyside6
Requires:       python3-pyyaml
Requires:       hicolor-icon-theme
Requires:       kde-cli-tools
Requires:       kf6-kirigami
Requires:       kf6-kirigami-addons
Requires:       kf6-qqc2-desktop-style
Requires:       libinput
Requires:       systemd-udev
Requires:       wireplumber
Recommends:     plasma-workspace

%description
Gives every swipe, pinch, rotation, tap and hold on the touchpad a job: volume, brightness, media,
windows, key presses, apps or commands. Edges work as sliders, and single apps can have their own
gestures. KDE's own touchpad settings are in the same window. Needs KDE Plasma 6 on Wayland.

%prep
%autosetup

%build

%install
%make_install PREFIX=%{_prefix} UNITDIR=%{_userunitdir} UDEVDIR=%{_udevrulesdir}
%py_byte_compile %{python3} %{buildroot}%{_datadir}/%{name}
install -Dpm644 -t %{buildroot}%{_datadir}/swcatalog/yaml packaging/%{name}.yml

%check
make check-core
appstreamcli validate --no-net %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop

%post
%systemd_user_post %{name}.service

%preun
%systemd_user_preun %{name}.service

%postun
%systemd_user_postun_with_restart %{name}.service

%posttrans
# Apply the new rule to the touchpad that is already there, so nobody has to log out.
udevadm control --reload &>/dev/null || :
udevadm trigger --subsystem-match=input --property-match=ID_INPUT_TOUCHPAD=1 --action=change &>/dev/null || :

%files
%license LICENSE
%doc README.md CHANGELOG.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/%{app_id}.desktop
%{_datadir}/icons/hicolor/*/apps/%{app_id}*
%{_datadir}/swcatalog/yaml/%{name}.yml
%{_metainfodir}/%{app_id}.metainfo.xml
%{_udevrulesdir}/71-glissando-touchpad.rules
%{_userunitdir}/%{name}.service
