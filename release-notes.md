# SpaceGL 2026.12.24.05: first official release

SpaceGL is a multi-user, client-server 3D space exploration and combat
simulator written in C, inspired by the command-driven space games of the
1970s. A server holds a persistent galaxy; each captain commands a ship from
a text deck and follows it in an OpenGL or Vulkan tactical viewer.

## Highlights

- **Persistent galaxy**: exploration, navigation, tactical combat, resources,
  starbases, anomalies, derelicts and NPC factions.
- **Living object catalog**: numbered object types from 0 to 177, including
  natural moons, evolved stars, protostellar objects and exotic compact
  objects.
- **Two viewers**: OpenGL/GLFW and Vulkan. The Vulkan viewer renders
  GPU-driven by default and falls back to the CPU-driven renderer when the
  GPU path is not available.
- **Secure sessions**: TLS 1.3 on the game port, a server identity that the
  deck pins on first contact, a shared master key for the handshake and
  selectable radio encryption.
- **Optional systemd service** for the server, never enabled by itself.
- **Manual pages** for the programs and the launcher scripts.

## Requirements

- Linux. Fedora is the reference environment.
- A C compiler with C23 support and CMake 3.10 or newer.
- OpenGL, GLU, GLFW, ncurses, OpenSSL, OpenMP, the Vulkan headers and loader,
  and `glslc`.
- The GPU-driven renderer needs a Vulkan 1.3 driver.

On Fedora:

```bash
sudo dnf install gcc-c++ cmake pkgconf-pkg-config \
  mesa-libGL-devel libGLU-devel glfw-devel \
  ncurses-devel openssl-devel openmp-devel \
  vulkan-loader-devel vulkan-headers glslc
```

## Build

```bash
cmake -B build
cmake --build build -j"$(nproc)"
ctest --test-dir build --output-on-failure
```

Tests that need a GPU are skipped when none is usable.

## Quick start

Server and decks need the same master key. Generate it once and give it to
your captains over a secure channel:

```bash
export SPACEGL_KEY="$(openssl rand -hex 32)"
./spacegl-server
```

In another terminal, with the same `SPACEGL_KEY`:

```bash
./spacegl-client gl    # OpenGL viewer
./spacegl-client vk    # Vulkan viewer
```

The server listens on TCP port 5000.

## Good to know

- On the first connection the deck trusts and pins the identity of the server.
  Compare the fingerprint with the one the server prints at start, or set
  `SPACEGL_SERVER_KEY`.
- Everyone who holds the master key can connect as a deck: the captain's
  password protects each captain.
- Server and decks must be updated together when the wire revision changes.
- Read `SECURITY.md` before exposing a server to an untrusted network.

## Documentation

`README.md` (overview), `HOWTO.txt` (startup), `LORE.md` (commands and
universe), `FAQ.md`, `PROTOCOL.md` (wire protocol), `CHANGELOG` (full
history).

## License

Source code: GPL-3.0-or-later. Character images and interface artwork:
CC BY 4.0, attribution to Nicola Taibi.

## Feedback

Please report problems at https://github.com/nicolataibi/spacegl/issues
(for vulnerabilities, follow `SECURITY.md`).
