# License: GPL-3.0-or-later
%global rpkg_srpm_build_method rpmautospec
%global _docdir_fmt %{name}

Name:           spacegl
Version:        2026.12.24.05
Release:        %autorelease
Summary:        Space exploration and combat game engine (client/server)

License:        GPL-3.0-or-later
URL:            https://github.com/nicolataibi/spacegl
Source0:        %{url}/archive/refs/tags/%{version}.tar.gz#/%{name}-%{version}.tar.gz

BuildRequires:  cmake
BuildRequires:  gcc
BuildRequires:  libasan
BuildRequires:  libubsan
BuildRequires:  pkgconfig(gl)
BuildRequires:  pkgconfig(glu)
BuildRequires:  pkgconfig(openssl)
BuildRequires:  pkgconfig(ncurses)
BuildRequires:  pkgconfig(glfw3)
BuildRequires:  pkgconfig(vulkan)
BuildRequires:  glslc
BuildRequires:  systemd-rpm-macros

# Automatic dependency generation handles libraries
Requires:       %{name}-data = %{version}-%{release}

%description
Space GL is a high-performance 3D multi-user client-server space flight and
combat simulator. The engine features real-time galaxy state synchronization
using shared memory (SHM), securely signed data integrity
(HMAC-SHA256), a dual-socket advanced telemetry subsystem for tactical
oversight, and versatile visualization front-ends built on OpenGL and Vulkan.


%package data
Summary:        Game assets for %{name}
BuildArch:      noarch
Requires:       %{name} = %{version}-%{release}

%description data
This package contains graphical assets, shaders, textures,
and other runtime data required by SpaceGL.


%package doc
Summary:        Documentation and user manuals for %{name}
BuildArch:      noarch

%description doc
This package contains user manuals, READMEs, HOWTOs,
and additional assets explaining the SpaceGL engine and game play.


%prep
%autosetup -n %{name}-%{version} -p1


%conf
# The server_tick_bench wall-clock gate is meaningless on shared builders
# (COPR/Koji): keep the report in the log, never fail the build on it.
# The optional server unit goes to the system unit directory; the package
# never enables it (systemctl enable --now spacegl-server).
%cmake -DSPACEGL_TICK_BENCH_GATE=OFF -DSPACEGL_SYSTEMD_UNITDIR=%{_unitdir}


%build
%cmake_build


%install
%cmake_install


%check
# Run the unit-test suite (tests/): since 2026.10.08.01 it is part of the
# main CMake build (SPACEGL_BUILD_TESTS, ON by default), so the 57 tests
# (test programs and scripts; 56 when no Python 3 interpreter is found, as
# object_types_lint is then not registered) were already built by
# cmake_build - just run them on that tree (no second standalone
# configure). gdd_mesh compares the gdd_*.spv freshly compiled in the
# build tree (default GDD_SPV_DIR) against the CPU reference and skips
# itself (exit 77) when no Vulkan ICD is available, so the section is
# safe in bare build chroots; on a local machine
# (local_check.sh rpmbuilds on the host, not in a chroot) it really
# exercises the GPU, so a shader change that breaks the contract fails
# here instead of shipping.
%ctest


# The optional unit: registered with systemd, enabled only by the
# administrator (or a preset); restarted on upgrade when it runs.
%post
%systemd_post spacegl-server.service

%preun
%systemd_preun spacegl-server.service

%postun
%systemd_postun_with_restart spacegl-server.service


%files
%license LICENSE
%{_bindir}/spacegl_server
%{_bindir}/spacegl_client
%{_bindir}/spacegl_3dview
%{_bindir}/spacegl_viewer
%{_bindir}/spacegl_vulkan
%{_bindir}/spacegl_hud
%{_bindir}/spacegl_diag
%{_bindir}/spacegl_telemetry

%{_bindir}/spacegl-server
%{_bindir}/spacegl-client
%{_bindir}/spacegl-diag
%{_unitdir}/spacegl-server.service

%{_mandir}/man1/spacegl_3dview.1*
%{_mandir}/man1/spacegl_client.1*
%{_mandir}/man1/spacegl-client.1*
%{_mandir}/man1/spacegl_diag.1*
%{_mandir}/man1/spacegl-diag.1*
%{_mandir}/man1/spacegl_hud.1*
%{_mandir}/man1/spacegl_server.1*
%{_mandir}/man1/spacegl-server.1*
%{_mandir}/man1/spacegl_telemetry.1*
%{_mandir}/man1/spacegl_viewer.1*
%{_mandir}/man1/spacegl_vulkan.1*


%files data
%doc HOWTO.txt
%dir %{_datadir}/%{name}
%{_datadir}/%{name}/shaders/


%files doc
%license LICENSE
%doc README.md HOWTO.txt PROTOCOL.md release-notes.md
%doc readme_assets/


%changelog
%autochangelog
