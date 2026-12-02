%global debug_package %{nil}

# Recreate the vendor archive after a version bump:
#   tar xf netbird-VERSION.tar.gz && cd netbird-VERSION
#   GOTOOLCHAIN=local go mod vendor
#   tar -cJf ../netbird-VERSION-vendor.tar.xz vendor
#   abb store netbird-VERSION.tar.gz netbird-VERSION-vendor.tar.xz
#
# The desktop UI is a separate Wails build and needs WebKitGTK 6, which
# cooker does not ship. The management web dashboard is a separate
# frontend and is not built. management/, signal/, relay/ and combined/
# are AGPL-3.0-only and ship in the netbird-server subpackage.

Name:		netbird
Version:	0.84.1
Release:	2
Summary:	WireGuard mesh VPN client
License:	BSD-3-Clause
Group:		Network/Remote access
URL:		https://netbird.io
Source0:	https://github.com/netbirdio/netbird/archive/refs/tags/v%{version}.tar.gz#/netbird-%{version}.tar.gz
Source1:	netbird-%{version}-vendor.tar.xz
Source2:	netbird.service
Source3:	netbird-server.service
Source4:	netbird-server.sysconfig
Source5:	netbird-server.yaml
Source6:	netbird-server-setup

BuildRequires:	golang >= 1.26
BuildRequires:	pkgconfig(sqlite3)
# PIE linking calls /usr/bin/cc even with CGO_ENABLED=0.
# The server links libsqlite3, so the C compiler is required there too.
BuildRequires:	clang
Requires:	ca-certificates
Recommends:	iptables

%description
NetBird is a WireGuard mesh client. The daemon discovers peers, applies
access control and falls back to a relay when a direct connection is not
possible. Connect with "netbird up" after the service is running.

%package server
Summary:	NetBird coordination server
License:	AGPL-3.0-only
Group:		System/Servers
Requires:	ca-certificates
Requires:	openssl

%description server
NetBird server is the self-hosted control plane for the netbird client.
One process serves management, signal, relay and STUN, and an embedded
identity provider. It is installed stopped and accepts connections on 127.0.0.1
until the files under /etc/netbird-server name the public URL.

The relay secret and the database encryption key are created in
/etc/sysconfig/netbird-server. Peer location data stays off unless
NB_DISABLE_GEOLOCATION is set to false, which downloads GeoLite
databases on startup. The management web dashboard is not in this
package.

%prep
%autosetup -p1 -a 1

%build
export GOTOOLCHAIN=local
export GOPROXY=off
export GOSUMDB=off
export GO111MODULE=on
export GOFLAGS=-mod=vendor

# Same tags as the upstream glibc RPM. pkcs11 dlopens a PKCS#11 module only
# when a certificate check is configured. load_wgnt_from_rsrc selects the
# Windows WireGuardNT resource and is unused on Linux.
export CGO_ENABLED=0
cd client
go build -buildvcs=false -trimpath -buildmode=pie \
	-tags 'load_wgnt_from_rsrc,pkcs11' \
	-ldflags "-s -w -X github.com/netbirdio/netbird/version.version=%{version}" \
	-o netbird .

# libsqlite3 uses the system library instead of the bundled amalgamation.
# sqlite_omit_load_extension closes the load_extension SQL function.
export CGO_ENABLED=1
cd ../combined
go build -buildvcs=false -trimpath -buildmode=pie \
	-tags 'libsqlite3,sqlite_omit_load_extension' \
	-ldflags "-s -w -X github.com/netbirdio/netbird/version.version=%{version}" \
	-o netbird-server .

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

install -D -m 0755 combined/netbird-server %{buildroot}%{_bindir}/netbird-server
install -D -m 0755 %{SOURCE6} %{buildroot}%{_libexecdir}/netbird-server-setup
install -D -m 0644 %{SOURCE3} %{buildroot}%{_unitdir}/netbird-server.service
install -D -m 0600 %{SOURCE4} %{buildroot}%{_sysconfdir}/sysconfig/netbird-server
install -D -m 0644 %{SOURCE5} %{buildroot}%{_sysconfdir}/netbird-server/config.yaml

mkdir -p %{buildroot}%{_sysusersdir}
cat > %{buildroot}%{_sysusersdir}/netbird-server.conf << 'EOF'
u netbird-server - "NetBird server" /var/lib/netbird-server /usr/sbin/nologin
EOF

mkdir -p %{buildroot}%{_tmpfilesdir}
cat > %{buildroot}%{_tmpfilesdir}/netbird-server.conf << 'EOF'
d /var/lib/netbird-server 0700 netbird-server netbird-server -
EOF
mkdir -p %{buildroot}/var/lib/netbird-server

# cobra registers the completion under the command name "combined".
for shell in bash fish zsh; do
	%{buildroot}%{_bindir}/netbird-server completion $shell --config /dev/null \
		> %{buildroot}%{_datadir}/netbird-server.$shell
done
sed -i \
	-e 's/__start_combined combined/__start_combined netbird-server/g' \
	-e 's/-c combined/-c netbird-server/g' \
	-e 's/#compdef combined/#compdef netbird-server/' \
	-e 's/compdef _combined combined/compdef _combined netbird-server/' \
	%{buildroot}%{_datadir}/netbird-server.bash \
	%{buildroot}%{_datadir}/netbird-server.fish \
	%{buildroot}%{_datadir}/netbird-server.zsh
mv %{buildroot}%{_datadir}/netbird-server.bash %{buildroot}%{_datadir}/bash-completion/completions/netbird-server
mv %{buildroot}%{_datadir}/netbird-server.fish %{buildroot}%{_datadir}/fish/vendor_completions.d/netbird-server.fish
mv %{buildroot}%{_datadir}/netbird-server.zsh %{buildroot}%{_datadir}/zsh/site-functions/_netbird-server

%check
./client/netbird version | grep -qx '%{version}'
grep -a -q '%{version}' ./combined/netbird-server

# Prove the system SQLite build can open a store without contacting
# pkgs.netbird.io. The chroot has no network.
datadir=$(mktemp -d)
pid=
cleanup() {
	if [ -n "$pid" ]; then
		kill "$pid" 2>/dev/null || :
		wait "$pid" 2>/dev/null || :
	fi
	rm -rf "$datadir"
}
trap cleanup EXIT
export NB_DISABLE_GEOLOCATION=true
mkdir -p "$datadir/data"
cat > "$datadir/config.yaml" << EOF
server:
  listenAddress: "127.0.0.1:18081"
  exposedAddress: "http://127.0.0.1:18081"
  metricsPort: 19090
  healthcheckAddress: "127.0.0.1:19000"
  logFile: "console"
  authSecret: "rpm-check-secret"
  dataDir: "$datadir/data"
  disableAnonymousMetrics: true
  disableGeoliteUpdate: true
  stunPorts:
    - 34789
  store:
    engine: sqlite
  auth:
    issuer: "http://127.0.0.1:18081/oauth2"
    dashboardRedirectURIs:
      - "http://127.0.0.1:18081/nb-auth"
    cliRedirectURIs:
      - "http://localhost:53000/"
EOF
./combined/netbird-server --config "$datadir/config.yaml" >"$datadir/log" 2>&1 &
pid=$!
ok=0
i=0
while [ "$i" -lt 60 ]; do
	if grep -q 'embedded Dex IDP initialized' "$datadir/log"; then
		ok=1
		break
	fi
	if ! kill -0 "$pid" 2>/dev/null; then
		break
	fi
	i=$((i + 1))
	sleep 1
done
if [ "$ok" != 1 ]; then
	cat "$datadir/log" >&2
	exit 1
fi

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

%post server
if [ -x /usr/bin/systemd-sysusers ]; then
	systemd-sysusers %{_sysusersdir}/netbird-server.conf >/dev/null 2>&1 || :
fi
if [ -x /usr/bin/systemd-tmpfiles ]; then
	systemd-tmpfiles --create %{_tmpfilesdir}/netbird-server.conf >/dev/null 2>&1 || :
fi
if [ -x %{_libexecdir}/netbird-server-setup ]; then
	%{_libexecdir}/netbird-server-setup || :
fi

%preun server
if [ "$1" -eq 0 ] && [ -d /run/systemd/system ]; then
	systemctl disable --now netbird-server.service >/dev/null 2>&1 || :
fi

%postun server
if [ "$1" -ge 1 ] && [ -d /run/systemd/system ]; then
	systemctl try-restart netbird-server.service >/dev/null 2>&1 || :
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

%files server
%license combined/LICENSE
%doc combined/config.yaml.example
%{_bindir}/netbird-server
%{_libexecdir}/netbird-server-setup
%{_unitdir}/netbird-server.service
%{_sysusersdir}/netbird-server.conf
%{_tmpfilesdir}/netbird-server.conf
%dir %attr(0755,root,root) %{_sysconfdir}/netbird-server
%config(noreplace) %{_sysconfdir}/netbird-server/config.yaml
%config(noreplace) %attr(0600,root,root) %verify(not size md5 mtime) %{_sysconfdir}/sysconfig/netbird-server
%dir %attr(0700,root,root) %verify(not user group mode) /var/lib/netbird-server
%{_datadir}/bash-completion/completions/netbird-server
%{_datadir}/fish/vendor_completions.d/netbird-server.fish
%{_datadir}/zsh/site-functions/_netbird-server
