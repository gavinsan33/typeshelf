Name:           typeshelf
Version:        1.0.0
Release:        1%{?dist}
Summary:        Practice typing on great literature
# The app code has no license yet. Books are public domain; fr-gender.json is CC-BY-SA-4.0.
License:        LicenseRef-Unlicensed AND LicenseRef-Fedora-Public-Domain AND CC-BY-SA-4.0
URL:            https://github.com/gavinsan33/typeshelf
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita >= 1.6
Requires:       hicolor-icon-theme

%global app_id io.github.gavinsan33.Typeshelf

%description
A small GNOME app for typing through public-domain books page by page, with
live speed and accuracy. Comes with a shelf of classics and imports EPUBs.

%prep
%autosetup

%build

%install
install -d %{buildroot}%{_datadir}/%{name} %{buildroot}%{_bindir}
cp -r books covers fr-gender.json %{buildroot}%{_datadir}/%{name}/
install -pm644 gnome/core.py %{buildroot}%{_datadir}/%{name}/
install -pm755 gnome/typeshelf.py %{buildroot}%{_datadir}/%{name}/
ln -s ../share/%{name}/typeshelf.py %{buildroot}%{_bindir}/typeshelf
install -Dpm644 gnome/%{app_id}.desktop -t %{buildroot}%{_datadir}/applications/
install -Dpm644 gnome/%{app_id}.metainfo.xml -t %{buildroot}%{_metainfodir}/
install -Dpm644 gnome/%{app_id}.svg -t %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/
%py_byte_compile %{python3} %{buildroot}%{_datadir}/%{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop
appstreamcli validate --no-net %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
%{python3} gnome/test_core.py

%files
%{_bindir}/typeshelf
%{_datadir}/%{name}/
%{_datadir}/applications/%{app_id}.desktop
%{_metainfodir}/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{app_id}.svg

%changelog
* Sat Dec 26 2026 Gavin Sanders <gavinsan33@users.noreply.github.com> - 1.0.0-1
- First release
