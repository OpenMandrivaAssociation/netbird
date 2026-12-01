%global debug_package %{nil}

# Recreate the vendor archive after a version bump:
#   tar xf netbird-VERSION.tar.gz && cd netbird-VERSION
#   GOTOOLCHAIN=local go mod vendor
#   tar -cJf ../netbird-VERSION-vendor.tar.xz vendor
#   abb store netbird-VERSION.tar.gz netbird-VERSION-vendor.tar.xz
#
# The desktop UI is a separate Wails build and needs WebKitGTK 6, which
# cooker does not ship. management/, signal/, relay/ and combined/ are
# AGPL-3.0-only and are not built.

Name:		netbird
Version:	0.84.1
Release:	1
Summary:	WireGuard mesh VPN client
License:	BSD-3-Clause
Group:		Network/Remote access
URL:		https://netbird.io
Source0:	https://github.com/netbirdio/netbird/archive/refs/tags/v%{version}.tar.gz#/netbird-%{version}.tar.gz
Source1:	netbird-%{version}-vendor.tar.xz
Source2:	netbird.service

BuildRequires:	golang >= 1.26
# PIE linking calls /usr/bin/cc even with CGO_ENABLED=0.
BuildRequires:	clang
Requires:	ca-certificates
Recommends:	iptables

%description
NetBird is a WireGuard mesh client. The daemon discovers peers, applies
access control and falls back to a relay when a direct connection is not
possible. Connect with "netbird up" after the service is running.

%prep
%autosetup -p1 -a 1

%build
export GOTOOLCHAIN=local
export GOPROXY=off
export GOSUMDB=off
export GO111MODULE=on
export GOFLAGS=-mod=vendor
export CGO_ENABLED=0

# Same tags as the upstream glibc RPM. pkcs11 dlopens a PKCS#11 module only
# when a certificate check is configured. load_wgnt_from_rsrc selects the
# Windows WireGuardNT resource and is unused on Linux.
cd client
go build -buildvcs=false -trimpath -buildmode=pie \
	-tags 'load_wgnt_from_rsrc,pkcs11' \
	-ldflags "-s -w -X github.com/netbirdio/netbird/version.version=%{version}" \
	-o netbird .

%install
install -D -m 0755 client/netbird %{buildroot}%{_bindir}/netbird
install -D -m 0644 %{SOURCE2} %{buildroot}%{_unitdir}/netbird.service
install -D -m 0600 release_files/netbird.sysconfig %{buildroot}%{_sysconfdir}/sysconfig/netbird

install -d %{buildroot}%{_presetdir}
cat > %{buildroot}%{_presetdir}/86-netbird.preset << 'EOF'
enable netbird.service
EOF

install -d %{buildroot}%{_datadir}/bash-completion/completions
install -d %{buildroot}%{_datadir}/fish/vendor_completions.d
install -d %{buildroot}%{_datadir}/zsh/site-functions
%{buildroot}%{_bindir}/netbird completion bash > %{buildroot}%{_datadir}/bash-completion/completions/netbird
%{buildroot}%{_bindir}/netbird completion fish > %{buildroot}%{_datadir}/fish/vendor_completions.d/netbird.fish
%{buildroot}%{_bindir}/netbird completion zsh > %{buildroot}%{_datadir}/zsh/site-functions/_netbird

%check
./client/netbird version | grep -qx '%{version}'

%post
if [ "$1" -eq 1 ] && [ -d /run/systemd/system ]; then
	systemctl enable --now netbird.service >/dev/null 2>&1 || :
fi

%preun
if [ "$1" -eq 0 ] && [ -d /run/systemd/system ]; then
	systemctl disable --now netbird.service >/dev/null 2>&1 || :
fi

%postun
if [ "$1" -ge 1 ] && [ -d /run/systemd/system ]; then
	systemctl try-restart netbird.service >/dev/null 2>&1 || :
fi

%files
%license LICENSE
%doc README.md
%{_bindir}/netbird
%{_unitdir}/netbird.service
%{_presetdir}/86-netbird.preset
%config(noreplace) %attr(0600,root,root) %{_sysconfdir}/sysconfig/netbird
%{_datadir}/bash-completion/completions/netbird
%{_datadir}/fish/vendor_completions.d/netbird.fish
%{_datadir}/zsh/site-functions/_netbird
